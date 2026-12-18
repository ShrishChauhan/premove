"""Sibling puzzles: G7 keys against ChessLM and Maia-2 embeddings, precision at 10 (H6).

The laptop builds the 20,000-puzzle input with `--build`. Kaggle keys and embeds every puzzle,
ranks siblings per method and scores them against Lichess motif labels. The laptop then scores
Claude's board read with `--score` and applies the decision rule (plans/h6-sibling-embeddings.md).

    uv run --package premove-ml python -m premove_ml.sibling_embeddings --build --table <parquet>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job siblings --user <name>
    uv run --package premove-ml python -m premove_ml.sibling_embeddings --score <folder>
"""

import argparse
import hashlib
import json
import sys
import tempfile
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import duckdb
import numpy as np
import numpy.typing as npt
import pyarrow.parquet as pq

from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v3"
"""v2 added the motif fallback for seeds with no detector theme (c9). v3 scores the hidden motif
fairly, on the next 20,000 puzzles."""
PUZZLES_FILE = "h6-puzzles.parquet"
SAMPLE = 20_000
SKIP = 20_000
"""Puzzles passed over: H6 and c9 round 1 used the first 20,000."""
K = 10
WINDOW = 200
"""The G7 rating window. Every method keeps it as a filter."""
MAIA_ELO = 1500
BATCH = 256
BOOTSTRAP = 2_000
BOARD_SEEDS = 20
GAIN = 0.05
"""A challenger must beat the keys by this much P@10 on a label."""
SLACK = 0.02
"""How far motif P@10 may fall when the gain is on the outside label."""
EPS = 1e-9
CHESSLM_REPO = "odestorm1/chesslm"

DETECTOR_THEMES = frozenset(
    {"mateIn1", "mateIn2", "backRankMate", "doubleCheck", "discoveredAttack"}
    | {"fork", "pin", "skewer", "hangingPiece", "trappedPiece"}
)
"""Lichess names the G7 detectors share. mateIn1 and mateIn2 are not motifs anyway."""
MATE_PATTERNS = (
    "anastasiaMate", "arabianMate", "backRankMate", "balestraMate", "blindSwineMate",
    "bodenMate", "cornerMate", "doubleBishopMate", "dovetailMate", "epauletteMate",
    "hookMate", "killBoxMate", "morphysMate", "operaMate", "pillsburysMate",
    "smotheredMate", "swallowstailMate", "triangleMate", "vukovicMate",
)  # fmt: skip
MOTIFS = frozenset(
    {"advancedPawn", "attackingF2F7", "attraction", "capturingDefender", "castling"}
    | {"clearance", "defensiveMove", "deflection", "discoveredAttack", "discoveredCheck"}
    | {"doubleCheck", "enPassant", "exposedKing", "fork", "hangingPiece", "interference"}
    | {"intermezzo", "kingsideAttack", "pin", "promotion", "queensideAttack", "quietMove"}
    | {"sacrifice", "skewer", "trappedPiece", "underPromotion", "xRayAttack", "zugzwang"}
    | set(MATE_PATTERNS)
)
"""Lichess themes that name an idea. Length, result, phase, endgame type and source tags are out."""
ARMS = ("keys", "chesslm", "maia", "keys+chesslm", "keys+maia", "random")
CHALLENGERS = ("chesslm", "maia", "keys+chesslm", "keys+maia")
PIECE_CODES = {chess.PAWN: 1, chess.KNIGHT: 2, chess.BISHOP: 3, chess.ROOK: 4}
PIECE_CODES |= {chess.QUEEN: 5, chess.KING: 6}

type Floats = npt.NDArray[np.floating[Any]]
type Ints = npt.NDArray[np.int64]
type Masks = npt.NDArray[np.uint64]


def motif_set(themes: Iterable[str]) -> frozenset[str]:
    """The Lichess themes of a puzzle that name an idea."""
    return frozenset(themes) & MOTIFS


def outside_set(themes: Iterable[str]) -> frozenset[str]:
    """Motifs the G7 detectors never tag. This label owes nothing to the keys."""
    return motif_set(themes) - DETECTOR_THEMES


def chesslm_planes(board: chess.Board) -> tuple[npt.NDArray[np.float32], int]:
    """ChessLM input: a signed piece code per square (a1 first), and 0 for White to move."""
    planes = np.zeros(64, dtype=np.float32)
    for square, piece in board.piece_map().items():
        planes[square] = PIECE_CODES[piece.piece_type] * (1 if piece.color else -1)
    return planes, 0 if board.turn == chess.WHITE else 1


def _codes(values: Sequence[str]) -> Ints:
    vocab = {v: i for i, v in enumerate(sorted(set(values)))}
    return np.array([vocab[v] for v in values], dtype=np.int64)


def _masks(sets: Sequence[Iterable[str]]) -> Masks:
    """One bit per distinct name. Fewer than 64 names, else ValueError."""
    sets = [frozenset(s) for s in sets]
    vocab = {name: i for i, name in enumerate(sorted(set().union(*sets)))}
    if len(vocab) > 64:
        raise ValueError(f"{len(vocab)} names do not fit in 64 bits.")
    return np.array([sum(1 << vocab[n] for n in s) for s in sets], dtype=np.uint64)


@dataclass(frozen=True)
class Pool:
    """Keys and labels of the sample, one array entry per puzzle, in puzzle id order."""

    rating: Ints
    phase: Ints
    material: Ints
    themes: Masks
    structures: Masks
    motifs: Masks
    outside: Masks

    @classmethod
    def from_rows(cls, rows: Sequence[Mapping[str, Any]]) -> "Pool":
        """Rows carry rating, phase, material, themes, structures and `lichess` themes."""
        return cls(
            rating=np.array([r["rating"] for r in rows], dtype=np.int64),
            phase=_codes([r["phase"] for r in rows]),
            material=_codes([r["material"] for r in rows]),
            themes=_masks([r["themes"] for r in rows]),
            structures=_masks([r["structures"] for r in rows]),
            motifs=_masks([motif_set(r["lichess"]) for r in rows]),
            outside=_masks([outside_set(r["lichess"]) for r in rows]),
        )

    def window(self, seed: int) -> npt.NDArray[np.bool_]:
        """Puzzles within `WINDOW` rating points of the seed, the seed left out."""
        near: npt.NDArray[np.bool_] = np.abs(self.rating - self.rating[seed]) <= WINDOW
        near[seed] = False
        return near


def rank_keys(pool: Pool, seed: int, k: int, sim: Floats | None = None) -> Ints:
    """The G7 rule. With `sim`, cosine replaces rating distance as the tie-break."""
    t = pool.themes[seed]
    idx = np.flatnonzero(
        pool.window(seed) & ((pool.themes & t) != 0) & (pool.phase == pool.phase[seed])
    )
    score = (
        2 * (pool.themes[idx] == t)
        + (pool.material[idx] == pool.material[seed])
        + ((pool.structures[idx] & pool.structures[seed]) != 0)
    )
    tie = -sim[idx] if sim is not None else np.abs(pool.rating[idx] - pool.rating[seed])
    return idx[np.lexsort((idx, tie, -score))][:k]


def fallback_pool(pool: Pool, seed: int, motifs: int) -> Ints:
    """Same phase, inside the window, and sharing one of the `motifs` bits."""
    shared = (pool.motifs & np.uint64(motifs)) != 0
    return np.flatnonzero(pool.window(seed) & shared & (pool.phase == pool.phase[seed]))


def rank_fallback(pool: Pool, seed: int, k: int, sim: Floats, hidden: int = 0) -> Ints:
    """The c9 backoff key: Lichess motifs stand in for the missing detector themes.

    The order is the G7 one, with cosine as the tie-break. The key ignores the `hidden` motif
    bit on both sides, so carrying it neither helps nor hurts a puzzle.
    """
    seen = ~np.uint64(hidden)
    key = pool.motifs[seed] & seen
    idx = fallback_pool(pool, seed, int(key))
    score = (
        2 * ((pool.motifs[idx] & seen) == key)
        + (pool.material[idx] == pool.material[seed])
        + ((pool.structures[idx] & pool.structures[seed]) != 0)
    )
    return idx[np.lexsort((idx, -sim[idx], -score))][:k]


def held_out_bit(puzzle_id: str, motifs: int) -> int | None:
    """The motif bit the key must not see, by SHA-256 of `c9/<id>`. None with one motif or none.

    The key reads Lichess motifs, so a motif label is circular for it. A hidden motif is not.
    """
    bits = [1 << i for i in range(64) if motifs >> i & 1]
    if len(bits) < 2:
        return None
    return bits[int(hashlib.sha256(f"c9/{puzzle_id}".encode()).hexdigest(), 16) % len(bits)]


def fallback_stats(
    pool: Pool, ids: Sequence[str], seeds: Sequence[int], maia: Floats
) -> tuple[dict[str, Any], dict[str, list[Ints]]]:
    """The fallback against Maia-2 cosine alone and random, on seeds with no detector theme.

    Returns the hidden-motif report and the full-key lists per arm, for the board read.
    """
    lists: dict[str, list[Ints]] = {"fallback": [], "maia": []}
    hits: dict[str, list[float]] = {"fallback": [], "maia": [], "random": []}
    sizes = []
    for s in seeds:
        sim = maia @ maia[s]
        own = int(pool.motifs[s])
        sizes.append(len(fallback_pool(pool, s, own)))
        lists["fallback"].append(rank_fallback(pool, s, K, sim))
        lists["maia"].append(rank_cosine(pool, s, K, sim))
        hidden = held_out_bit(ids[s], own)
        if hidden is None:
            continue
        window = np.flatnonzero(pool.window(s))
        tops = {
            "fallback": rank_fallback(pool, s, K, sim, hidden),
            "maia": lists["maia"][-1],
            "random": np.random.default_rng(s).permutation(window)[:K],
        }
        for arm, top in tops.items():
            hits[arm].append(float(((pool.motifs[top] & np.uint64(hidden)) != 0).sum() / K))
    n = len(hits["fallback"])
    report: dict[str, Any] = {
        "seeds": len(seeds),
        "pool_median": float(np.median(sizes)) if sizes else 0.0,
        "pool_under_k": sum(size < K for size in sizes),
        "hidden_seeds": n,
        "hidden_p10": {a: round(float(np.mean(h)), 4) if n else 0.0 for a, h in hits.items()},
    }
    if n:
        diff = paired_bootstrap(np.array(hits["fallback"]), np.array(hits["maia"]))
        report["hidden_diff_to_maia"] = list(diff)
    return report, lists


def rank_cosine(pool: Pool, seed: int, k: int, sim: Floats) -> Ints:
    """The `k` most similar puzzles in the window. Ties by index."""
    idx = np.flatnonzero(pool.window(seed))
    return idx[np.lexsort((idx, -sim[idx]))][:k]


def precision_at_k(lists: Sequence[Ints], seeds: Sequence[int], masks: Masks, k: int) -> Floats:
    """Per seed: listed puzzles sharing a label bit with the seed, over `k`."""
    return np.array(
        [((masks[lst] & masks[s]) != 0).sum() / k for lst, s in zip(lists, seeds, strict=True)],
        dtype=np.float64,
    )


def paired_bootstrap(a: Floats, b: Floats, n: int = BOOTSTRAP) -> tuple[float, float, float]:
    """Mean of a - b over seeds, with a 95% percentile interval from resampled seeds."""
    d = np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)
    rng = np.random.default_rng(0)
    means = d[rng.integers(0, len(d), size=(n, len(d)))].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return round(float(d.mean()), 4), round(float(low), 4), round(float(high), 4)


def verdict(arms: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Apply the plan's decision rule. `winner` is None while a needed board read is missing.

    Each arm has `motif`, `outside` and `board` P@10, and `motif_diff_low` and
    `outside_diff_low`, the lower interval bounds of its difference to the keys.
    """
    keys = arms["keys"]
    labels: dict[str, bool] = {}
    for name in (a for a in CHALLENGERS if a in arms):
        arm = arms[name]
        motif = arm["motif"] - keys["motif"]
        outside = arm["outside"] - keys["outside"]
        by_motif = motif >= GAIN - EPS and arm["motif_diff_low"] > 0
        by_outside = outside >= GAIN - EPS and arm["outside_diff_low"] > 0 and motif >= -SLACK - EPS
        labels[name] = (by_motif or by_outside) and outside >= -EPS
    contenders = [name for name, ok in labels.items() if ok]
    if any(arms[n]["board"] is None for n in contenders) or contenders and keys["board"] is None:
        return {"winner": None, "labels": labels, "passes": {}}
    passes = {n: ok and arms[n]["board"] >= keys["board"] - EPS for n, ok in labels.items()}
    best = sorted(
        (n for n, ok in passes.items() if ok),
        key=lambda n: (-arms[n]["board"], -arms[n]["motif"], n),
    )
    return {"winner": best[0] if best else "keys", "labels": labels, "passes": passes}


def build_inputs(table: Path, out: Path, n: int = SAMPLE, skip: int = SKIP) -> int:
    """Write `n` catalog puzzles in md5 order of the id, after `skip`. Returns the row count.

    The filter is the `puzzle_catalog` one: deviation 80 or less, popularity 90 or more and 500
    plays or more.
    """
    out.mkdir(parents=True, exist_ok=True)
    source = "read_parquet('" + table.as_posix().replace("'", "''") + "')"
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    rows = con.sql(
        f"SELECT puzzle_id, fen, moves, rating, themes FROM {source}"
        " WHERE rating_deviation <= 80 AND popularity >= 90 AND nb_plays >= 500"
        f" ORDER BY md5(puzzle_id) LIMIT {int(n)} OFFSET {int(skip)}"
    ).to_arrow_table()
    pq.write_table(rows, out / PUZZLES_FILE)
    return int(rows.num_rows)


def board_seeds(ids: Sequence[str], seeds: Sequence[int], n: int = BOARD_SEEDS) -> list[int]:
    """The board-read seeds: the first `n` by SHA-256 of `h6/<id>`."""
    return sorted(seeds, key=lambda s: hashlib.sha256(f"h6/{ids[s]}".encode()).hexdigest())[:n]


# Kaggle only: torch, maia2, huggingface_hub and safetensors


def _key_rows(rows: Sequence[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Keys per puzzle, and the FEN after `Moves[0]`. Illegal lines are dropped."""
    from premove_chess.similarity import similarity_keys
    from premove_chess.themes import puzzle_start

    keyed, fens = [], []
    for row in rows:
        try:
            board, line = puzzle_start(row["fen"], row["moves"])
            keys = similarity_keys(board, line)
        except ValueError:
            continue
        keyed.append(
            {
                "puzzle_id": row["puzzle_id"],
                "rating": row["rating"],
                "lichess": list(row["themes"]),
                "themes": keys.themes,
                "structures": keys.structures,
                "material": keys.material,
                "phase": keys.phase,
            }
        )
        fens.append(board.fen())
    return keyed, fens


def _unit(v: Floats) -> npt.NDArray[np.float32]:
    a = np.asarray(v, dtype=np.float32)
    norms = np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
    return np.asarray(a / norms, dtype=np.float32)


def embed_chesslm(fens: Sequence[str]) -> npt.NDArray[np.float32]:
    """Mean-pooled ChessLM vectors (256). The layer names follow the Apache-2.0 repo."""
    import torch  # type: ignore[import-not-found]
    from huggingface_hub import hf_hub_download  # type: ignore[import-not-found]
    from safetensors.torch import load_file  # type: ignore[import-not-found]

    class Encoder(torch.nn.Module):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.patch_embed = torch.nn.Linear(1, 256)
            self.turn_embed = torch.nn.Embedding(2, 256)
            self.pos_embed = torch.nn.Parameter(torch.zeros(1, 64, 256))
            layer = torch.nn.TransformerEncoderLayer(
                256, 8, 1024, dropout=0.1, batch_first=True, norm_first=True
            )
            norm = torch.nn.LayerNorm(256)
            self.transformer = torch.nn.TransformerEncoder(layer, 6, norm=norm)
            self.layer_norm = torch.nn.LayerNorm(256)

        def forward(self, planes: Any, turn: Any) -> Any:
            x = self.patch_embed(planes.view(-1, 64, 1)) + self.pos_embed
            x = x + self.turn_embed(turn).unsqueeze(1)
            return self.layer_norm(self.transformer(x)).mean(dim=1)

    net = Encoder()
    net.load_state_dict(load_file(hf_hub_download(CHESSLM_REPO, "model.safetensors")))
    net.eval()
    inputs = [chesslm_planes(chess.Board(f)) for f in fens]
    planes = torch.from_numpy(np.stack([p for p, _ in inputs]))
    turns = torch.tensor([t for _, t in inputs], dtype=torch.long)
    with torch.no_grad():
        out = [net(planes[i : i + BATCH], turns[i : i + BATCH]) for i in range(0, len(fens), BATCH)]
    return _unit(torch.cat(out).numpy())


def embed_maia(fens: Sequence[str]) -> npt.NDArray[np.float32]:
    """Maia-2 rapid penultimate vectors: the `last_ln` output, both ratings at `MAIA_ELO`."""
    import torch
    from maia2 import model as maia_model  # type: ignore[import-not-found]

    from premove_ml.maia_onnx import encode

    feeds, _ = encode(fens, [(MAIA_ELO, MAIA_ELO)] * len(fens))
    net = maia_model.from_pretrained(
        type="rapid", device="cpu", save_root=str(Path(tempfile.gettempdir()) / "maia2_models")
    )
    net.eval()
    got: list[Any] = []
    hook = net.last_ln.register_forward_hook(lambda _m, _i, out: got.append(out.detach()))
    with torch.no_grad():
        for i in range(0, len(fens), BATCH):
            net(*(torch.from_numpy(feeds[k][i : i + BATCH]) for k in feeds))
    hook.remove()
    return _unit(torch.cat(got).numpy())


def rank_all(pool: Pool, vectors: Mapping[str, Floats], seed: int) -> dict[str, Ints]:
    """Every arm's top `K` for one seed. `random` is seeded by the seed index."""
    sims = {name: v @ v[seed] for name, v in vectors.items()}
    window = np.flatnonzero(pool.window(seed))
    lists = {"keys": rank_keys(pool, seed, K)}
    for name, sim in sims.items():
        lists[name] = rank_cosine(pool, seed, K, sim)
        lists[f"keys+{name}"] = rank_keys(pool, seed, K, sim)
    lists["random"] = np.random.default_rng(seed).permutation(window)[:K]
    return lists


def _label_stats(
    lists: Mapping[str, Sequence[Ints]], seeds: Sequence[int], masks: Masks
) -> dict[str, Any]:
    """P@10 per arm on the seeds with a label, and each arm's difference to the keys."""
    keep = [i for i, s in enumerate(seeds) if masks[s]]
    use = [seeds[i] for i in keep]
    p = {a: precision_at_k([lists[a][i] for i in keep], use, masks, K) for a in lists}
    out: dict[str, Any] = {"seeds": len(use)}
    for arm, got in p.items():
        diff, low, high = paired_bootstrap(got, p["keys"]) if use else (0.0, 0.0, 0.0)
        mean = round(float(got.mean()), 4) if use else 0.0
        out[arm] = {"p10": mean, "diff": diff, "diff_low": low, "diff_high": high}
    return out


def run(puzzles: Path, out_dir: Path, limit: int | None, commit: str) -> dict[str, Any]:
    """Key, embed, rank and score. Writes the report, the manifest and the board-read lists."""
    started = time.monotonic()
    folder = out_dir / (f"sibling-embeddings-{VERSION}" + ("" if limit is None else "-sample"))
    folder.mkdir(parents=True, exist_ok=True)
    rows = sorted(pq.read_table(puzzles).to_pylist()[:limit], key=lambda r: r["puzzle_id"])
    keyed, fens = _key_rows(rows)
    pool = Pool.from_rows(keyed)
    ids = [r["puzzle_id"] for r in keyed]
    print(f"Keyed {len(keyed)} of {len(rows)} puzzles", flush=True)
    timing: dict[str, float] = {}
    vectors: dict[str, Floats] = {}
    for name, embed in (("chesslm", embed_chesslm), ("maia", embed_maia)):
        t0 = time.monotonic()
        vectors[name] = embed(fens)
        timing[f"{name}_s"] = round(time.monotonic() - t0, 1)
        print(f"{name}: {vectors[name].shape} in {timing[f'{name}_s']} s", flush=True)
    themed = [s for s in range(len(ids)) if pool.themes[s] and pool.motifs[s]]
    seeds: list[int] = []
    uncovered: list[int] = []
    lists: dict[str, list[Ints]] = {a: [] for a in ARMS}
    spare: dict[str, list[Ints]] = {"chesslm": [], "maia": []}
    for s in range(len(ids)):
        if not pool.motifs[s]:
            continue
        got = rank_all(pool, vectors, s)
        if pool.themes[s] and len(got["keys"]) == K:
            seeds.append(s)
            for arm in ARMS:
                lists[arm].append(got[arm])
        elif not pool.themes[s]:
            uncovered.append(s)
            for name, kept in spare.items():
                kept.append(got[name])
    motif_seeds = sum(1 for s in range(len(ids)) if pool.motifs[s])
    report: dict[str, Any] = {
        "version": VERSION,
        "counts": {
            "puzzles": len(rows),
            "keyed": len(keyed),
            "motif_seeds": motif_seeds,
            "themed_motif_seeds": len(themed),
            "queries": len(seeds),
            "uncovered": len(uncovered),
        },
        "motif": _label_stats(lists, seeds, pool.motifs),
        "outside": _label_stats(lists, seeds, pool.outside),
        "uncovered_motif": {
            n: round(float(precision_at_k(spare[n], uncovered, pool.motifs, K).mean()), 4)
            for n in spare
            if uncovered
        },
        "timing": timing,
    }
    report["fallback"], spare_lists = fallback_stats(pool, ids, uncovered, vectors["maia"])
    read = [
        {"seed": ids[s]}
        | {a: [ids[i] for i in got[uncovered.index(s)]] for a, got in spare_lists.items()}
        for s in board_seeds(ids, uncovered)
    ]
    shown = {i for row in read for a in spare_lists for i in (row["seed"], *row[a])}
    boards = {
        r["puzzle_id"]: {"fen": r["fen"], "moves": r["moves"], "rating": r["rating"]}
        for r in rows
        if r["puzzle_id"] in shown
    }
    _write_json(folder / "fallback-lists.json", {"seeds": read, "boards": boards})
    picked = board_seeds(ids, seeds)
    board = [
        {"seed": ids[s]}
        | {a: [ids[i] for i in lists[a][seeds.index(s)]] for a in ARMS if a != "random"}
        for s in picked
    ]
    _write_json(folder / "lists.json", {"seeds": board})
    _write_json(folder / "report.json", report)
    manifest = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "counts": report["counts"],
        "motif_p10": {a: report["motif"][a]["p10"] for a in ARMS},
        "outside_p10": {a: report["outside"][a]["p10"] for a in ARMS},
        "wall_s": round(time.monotonic() - started, 1),
    }
    _write_json(folder / "manifest.json", manifest)
    return report


def score(folder: Path, reads: Path) -> dict[str, Any]:
    """Board-read P@10 per arm and the verdict. `reads` maps seed id to the same-idea ids."""
    report: dict[str, Any] = json.loads((folder / "report.json").read_text("utf-8"))
    seeds = json.loads((folder / "lists.json").read_text("utf-8"))["seeds"]
    same = {k: set(v) for k, v in json.loads(reads.read_text("utf-8")).items()}
    board: dict[str, float | None] = {}
    for arm in ARMS:
        if arm == "random":
            board[arm] = None
            continue
        hits = [len(set(row[arm]) & same[row["seed"]]) / K for row in seeds if row["seed"] in same]
        board[arm] = round(sum(hits) / len(hits), 4) if len(hits) == len(seeds) else None
    arms = {
        a: {
            "motif": report["motif"][a]["p10"],
            "motif_diff_low": report["motif"][a]["diff_low"],
            "outside": report["outside"][a]["p10"],
            "outside_diff_low": report["outside"][a]["diff_low"],
            "board": board[a],
        }
        for a in ("keys", *CHALLENGERS)
    }
    report["board"] = board
    report["verdict"] = verdict(arms)
    _write_json(folder / "report.json", report)
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `sibling-embeddings` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("sibling-embeddings", mlruns_dir):
        mlflow.log_params({"version": manifest["version"], "commit": manifest["commit"]})
        metrics = {f"motif_p10_{k.replace('+', '_')}": v for k, v in manifest["motif_p10"].items()}
        metrics |= {
            f"outside_p10_{k.replace('+', '_')}": v for k, v in manifest["outside_p10"].items()
        }
        mlflow.log_metrics(metrics)


def main(argv: Sequence[str] | None = None) -> int:
    """Build the inputs, run the study, or score the board read."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--build", action="store_true", help="write the input from --table")
    parser.add_argument("--table", type=Path, default=DATA_DIR / "puzzles" / "puzzle_table.parquet")
    parser.add_argument("--inputs", type=Path, default=DATA_DIR / "siblings" / "inputs-v2")
    parser.add_argument("--puzzles", type=Path, help=f"the {PUZZLES_FILE} file (Kaggle run)")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "siblings")
    parser.add_argument("--workers", type=int, default=1, help="unused, the kernel passes it")
    parser.add_argument("--limit", type=int, help="first N puzzles")
    parser.add_argument("--commit", default="unknown", help="code commit (the kernel passes it)")
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    parser.add_argument("--score", type=Path, help="a fetched output folder to score")
    parser.add_argument("--reads", type=Path, help="board read JSON: seed id to same-idea ids")
    args = parser.parse_args(argv)
    if args.build:
        print(f"Wrote {build_inputs(args.table, args.inputs)} puzzles to {args.inputs}.")
        return 0
    if args.score:
        if args.reads is None:
            print("error: pass --reads with --score.", file=sys.stderr)
            return 1
        print(json.dumps(score(args.score, args.reads)["verdict"]))
        return 0
    if args.puzzles is None:
        print(f"error: pass --puzzles ({PUZZLES_FILE}).", file=sys.stderr)
        return 1
    run(args.puzzles, args.out_dir, args.limit, args.commit)
    folder = args.out_dir / (
        f"sibling-embeddings-{VERSION}" + ("" if args.limit is None else "-sample")
    )
    if not args.no_mlflow:
        log_manifest(json.loads((folder / "manifest.json").read_text("utf-8")), MLRUNS_DIR)
    print(f"Report in {folder / 'report.json'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
