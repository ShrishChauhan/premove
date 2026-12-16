"""Maia-2 rapid to ONNX: export, fp16 and int8 parity against fp32, CPU timing (H3). Runs on Kaggle.

The job exports Maia-2 rapid to ONNX in fp32, converts it to fp16 and int8, and compares each
with fp32 on 10,000 positions from the H4 dataset. Each precision is timed in its own process.

    uv run --package premove-ml python -m premove_ml.kaggle_run push --job maia --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run fetch --job maia --user <name>
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pyarrow.parquet as pq

from premove_ml.human_optimal import MISTAKES_FILE, PUZZLES_FILE, wilson
from premove_ml.paths import DATA_DIR, MLRUNS_DIR
from premove_ml.theme_features import _write_json

VERSION = "v1"
OPSET = 17
POSITIONS = 10_000
MISTAKES = 4_000
"""Mistakes with the players' own ratings. Puzzles fill the rest."""
BATCH = 256
TIMED = 1_000
"""Positions timed at batch 1 for each precision."""
FIXTURES = 200
BIN_ELOS = tuple(1050 + 100 * i for i in range(11))
"""One rating in each Maia-2 bin: under 1100, 1100 to 1999 in steps of 100, 2000 and over."""
EXPORT_MIN = 0.999
PARITY_MIN = 0.99
PRECISIONS = ("fp32", "fp16", "int8", "int8-matmul", "int8-weight")
"""int8 quantizes all weights and activations. int8-matmul leaves the convolutions in fp32.
int8-weight stores MatMul weights in 8 bits and computes in fp32. The last two came after
the 200-position sample, where int8 kept only 81.5% of top-1 moves."""
INPUTS = ("boards", "elo_self", "elo_oppo")

type Floats = npt.NDArray[np.floating[Any]]
type Bools = npt.NDArray[np.bool_]


def elo_bin(elo: int) -> int:
    """Maia-2's rating bin: 0 under 1100, 1 to 9 per 100 points, 10 from 2000."""
    return 0 if elo < 1100 else 10 if elo >= 2000 else (elo - 1100) // 100 + 1


def elo_pairs(n: int) -> list[tuple[int, int]]:
    """Ratings for positions without players: all 121 bin pairs in a fixed cycle."""
    bins = len(BIN_ELOS)
    return [(BIN_ELOS[i % bins], BIN_ELOS[(i // bins) % bins]) for i in range(n)]


def masked_softmax(logits: Floats, legal: Bools) -> npt.NDArray[np.float64]:
    """Move odds over legal moves only. Illegal moves get 0."""
    masked = np.where(legal, logits.astype(np.float64), -np.inf)
    exp = np.exp(masked - masked.max(axis=1, keepdims=True))
    return np.asarray(exp / exp.sum(axis=1, keepdims=True), dtype=np.float64)


def _top(probs: npt.NDArray[np.float64], k: int) -> npt.NDArray[np.intp]:
    return np.argsort(-probs, axis=1, kind="stable")[:, :k]


def compare(
    ref: Floats, other: Floats, legal: Bools, ref_value: Floats, value: Floats
) -> dict[str, Any]:
    """Agreement of `other` with `ref` on the legal moves of each position.

    Returns:
        n, top-1 agreement with its 95% Wilson interval, top-3 set agreement, the mean total
        variation of the move odds and the largest value gap.
    """
    p, q = masked_softmax(ref, legal), masked_softmax(other, legal)
    top1 = int((_top(p, 1) == _top(q, 1)).sum())
    top3 = np.sort(_top(p, 3), axis=1) == np.sort(_top(q, 3), axis=1)
    low, high = wilson(top1, len(p))
    return {
        "n": len(p),
        "top1": top1 / len(p),
        "top1_low": low,
        "top1_high": high,
        "top3": float(top3.all(axis=1).mean()),
        "mean_tv": float((np.abs(p - q).sum(axis=1) / 2).mean()),
        "max_value_diff": float(np.abs(np.asarray(ref_value) - np.asarray(value)).max()),
    }


def latency_summary(ms: Sequence[float]) -> dict[str, Any]:
    """n, p50, p95 and mean of latencies in milliseconds, rounded to 0.01."""
    a = np.asarray(ms, dtype=np.float64)
    return {
        "n": len(a),
        "p50": round(float(np.percentile(a, 50)), 2),
        "p95": round(float(np.percentile(a, 95)), 2),
        "mean": round(float(a.mean()), 2),
    }


def gates(
    export: Mapping[str, Any], parity: Mapping[str, Mapping[str, Any]], sizes: Mapping[str, int]
) -> dict[str, Any]:
    """The part 1 gates. `smallest` is the smallest file that passes parity, else fp32."""
    got: dict[str, Any] = {"export": export["top1"] >= EXPORT_MIN}
    for name, cell in parity.items():
        got[name] = cell["top1"] >= PARITY_MIN
    passing = [name for name in parity if got[name]]
    got["smallest"] = min(passing, key=lambda name: sizes[name], default="fp32")
    return got


def fixture_rows(
    fens: Sequence[str],
    elos: Sequence[tuple[int, int]],
    boards: Floats,
    legal: Bools,
    logits: Floats,
    vocab: Sequence[str],
) -> list[dict[str, Any]]:
    """Encoded positions for the WASM check and the part 2 encoder tests.

    `on` lists the flat indices (plane * 64 + rank * 8 + file) of the 1s in the board planes.
    Moves are vocabulary indices in Maia's frame, where the side to move is always white.
    """
    top = _top(masked_softmax(logits, legal), 1)[:, 0]
    return [
        {
            "fen": fen,
            "elo_self": elo[0],
            "elo_oppo": elo[1],
            "on": np.flatnonzero(boards[i].ravel()).tolist(),
            "legal": np.flatnonzero(legal[i]).tolist(),
            "top": int(top[i]),
            "top_uci": vocab[int(top[i])],
        }
        for i, (fen, elo) in enumerate(zip(fens, elos, strict=True))
    ]


# Kaggle only: maia2 and torch


def load_positions(mistakes: Path, limit: int | None) -> tuple[list[str], list[tuple[int, int]]]:
    """4,000 mistakes with their ratings, then puzzles with cycled ratings. First `limit` kept."""
    rows = pq.read_table(mistakes, columns=["fen", "mover_elo", "opp_elo"]).to_pylist()[:MISTAKES]
    puzzles = pq.read_table(mistakes.parent / PUZZLES_FILE, columns=["fen"]).to_pylist()
    puzzles = puzzles[: POSITIONS - len(rows)]
    fens = [r["fen"] for r in rows] + [r["fen"] for r in puzzles]
    elos = [(r["mover_elo"], r["opp_elo"]) for r in rows] + elo_pairs(len(puzzles))
    n = len(fens) if limit is None else limit
    return fens[:n], elos[:n]


def encode(fens: Sequence[str], elos: Sequence[tuple[int, int]]) -> tuple[dict[str, Any], Bools]:
    """Model inputs and legal masks from maia2's own preprocessing."""
    from maia2 import inference  # type: ignore[import-not-found]

    moves_dict, elo_dict, _ = inference.prepare()
    parts = [
        inference.preprocessing(f, s, o, elo_dict, moves_dict) for f, (s, o) in zip(fens, elos)
    ]
    feeds = {
        "boards": np.stack([p[0].numpy() for p in parts]).astype(np.float32),
        "elo_self": np.array([p[1] for p in parts], dtype=np.int64),
        "elo_oppo": np.array([p[2] for p in parts], dtype=np.int64),
    }
    return feeds, np.stack([p[3].numpy() > 0 for p in parts])


def export(net: Any, path: Path) -> str:
    """Write the fp32 ONNX file. Returns the exporter used."""
    import torch  # type: ignore[import-not-found]

    class Heads(torch.nn.Module):  # type: ignore[misc]
        def __init__(self) -> None:
            super().__init__()
            self.net = net

        def forward(self, boards: Any, elo_self: Any, elo_oppo: Any) -> tuple[Any, Any]:
            logits, _, value = self.net(boards, elo_self, elo_oppo)
            return logits, value

    long = torch.zeros(2, dtype=torch.long)
    sample = (torch.zeros(2, 18, 8, 8), long, long)
    names = {"input_names": list(INPUTS), "output_names": ["logits", "value"]}
    axes = {n: {0: "batch"} for n in [*INPUTS, "logits", "value"]}
    model = Heads().eval()
    try:
        torch.onnx.export(
            model, sample, str(path), opset_version=OPSET, dynamic_axes=axes, dynamo=False, **names
        )
        return "torchscript"
    except Exception as err:  # noqa: BLE001 (new torch releases may drop the TorchScript exporter)
        print(f"TorchScript export failed ({err}). Trying dynamo.", flush=True)
        torch.onnx.export(
            model,
            sample,
            str(path),
            opset_version=OPSET,
            dynamic_axes=axes,
            dynamo=True,
            external_data=False,
            **names,
        )
        return "dynamo"


def convert(fp32: Path) -> dict[str, Path]:
    """fp16 with float32 inputs and outputs, and the three int8 files (see `PRECISIONS`)."""
    import onnx
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from onnxruntime.quantization.matmul_nbits_quantizer import MatMulNBitsQuantizer
    from onnxruntime.transformers.float16 import convert_float_to_float16

    paths = {p: fp32.with_name(f"maia2-rapid-{p}.onnx") for p in PRECISIONS}
    half = convert_float_to_float16(onnx.load(str(fp32)), keep_io_types=True)
    onnx.save(half, str(paths["fp16"]))
    for name, ops in (("int8", None), ("int8-matmul", ["MatMul"])):
        quantize_dynamic(
            str(fp32),
            str(paths[name]),
            weight_type=QuantType.QInt8,
            per_channel=True,
            reduce_range=ops is not None,
            op_types_to_quantize=ops,
        )
    weight = MatMulNBitsQuantizer(onnx.load(str(fp32)), bits=8, block_size=32, is_symmetric=True)
    weight.process()
    weight.model.save_model_to_file(str(paths["int8-weight"]), use_external_data_format=False)
    return paths


def _session(path: Path, threads: int) -> Any:
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.log_severity_level = 3
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def predict(run: Any, feeds: Mapping[str, Any]) -> tuple[Floats, Floats]:
    """Logits and values in batches. `run` is `InferenceSession.run` or acts like it."""
    logits, values = [], []
    for start in range(0, len(feeds["boards"]), BATCH):
        out = run(None, {k: v[start : start + BATCH] for k, v in feeds.items()})
        logits.append(np.asarray(out[0], dtype=np.float32))
        values.append(np.asarray(out[1], dtype=np.float32))
    return np.concatenate(logits), np.concatenate(values)


def _memory_mb() -> dict[str, float | None]:
    """Current and peak resident memory from /proc (Linux). None elsewhere."""
    status = Path("/proc/self/status")
    got: dict[str, float | None] = {"rss_mb": None, "peak_mb": None}
    if status.exists():
        for line in status.read_text().splitlines():
            key = {"VmRSS:": "rss_mb", "VmHWM:": "peak_mb"}.get(line.split()[0])
            if key:
                got[key] = round(int(line.split()[1]) / 1024, 1)
    return got


def time_model(path: Path, inputs: Path, n: int) -> dict[str, Any]:
    """Load time, first call, p50 and p95 at batch 1 on 1 thread, and memory. Own process."""
    feeds = dict(np.load(inputs))
    before = _memory_mb()["rss_mb"]
    started = time.perf_counter()
    session = _session(path, 1)
    load_s = time.perf_counter() - started
    ms = []
    for i in range(min(n, len(feeds["boards"]))):
        started = time.perf_counter()
        session.run(None, {k: v[i : i + 1] for k, v in feeds.items()})
        ms.append((time.perf_counter() - started) * 1000)
    return {
        "load_s": round(load_s, 3),
        "first_ms": round(ms[0], 2),
        **latency_summary(ms[1:]),
        "rss_before_mb": before,
        **_memory_mb(),
    }


def folder_name(limit: int | None) -> str:
    """`maia-onnx-v1`, or `maia-onnx-v1-sample` for a limit run."""
    return f"maia-onnx-{VERSION}" + ("" if limit is None else "-sample")


def run(
    mistakes: Path, out_dir: Path, limit: int | None, commit: str, threads: int
) -> dict[str, Any]:
    """Export, convert, compare and time. Writes the ONNX files, report, manifest and fixtures."""
    import onnxruntime as ort
    import torch
    from maia2 import model as maia_model
    from maia2.utils import create_elo_dict, get_all_possible_moves  # type: ignore[import-not-found]

    started = time.monotonic()
    folder = out_dir / folder_name(limit)
    folder.mkdir(parents=True, exist_ok=True)
    fens, elos = load_positions(mistakes, limit)
    feeds, legal = encode(fens, elos)
    print(f"Encoded {len(fens)} positions", flush=True)
    net = maia_model.from_pretrained(
        type="rapid", device="cpu", save_root=str(Path(tempfile.gettempdir()) / "maia2_models")
    )
    net.eval()
    exporter = export(net, folder / "maia2-rapid-fp32.onnx")
    paths = convert(folder / "maia2-rapid-fp32.onnx")
    with torch.no_grad():
        ref = predict(lambda _, b: net(*(torch.from_numpy(b[k]) for k in INPUTS))[::2], feeds)
    out = {}
    for p, path in paths.items():
        out[p] = predict(_session(path, threads).run, feeds)
    vocab = get_all_possible_moves()
    report: dict[str, Any] = {
        "version": VERSION,
        "counts": {"positions": len(fens), "timed": min(TIMED, len(fens))},
        "versions": {"torch": torch.__version__, "onnxruntime": ort.__version__, "opset": OPSET},
        "exporter": exporter,
        "sizes_bytes": {p: path.stat().st_size for p, path in paths.items()},
        "export": compare(ref[0], out["fp32"][0], legal, ref[1], out["fp32"][1]),
        "parity": {
            p: compare(out["fp32"][0], out[p][0], legal, out["fp32"][1], out[p][1])
            for p in PRECISIONS[1:]
        },
    }
    report["gates"] = gates(report["export"], report["parity"], report["sizes_bytes"])
    timing_inputs = Path(tempfile.gettempdir()) / "maia-timing.npz"
    np.savez(timing_inputs, **{k: v[:TIMED] for k, v in feeds.items()})
    report["timing"] = {}
    for p, path in paths.items():
        child = [
            sys.executable,
            "-m",
            "premove_ml.maia_onnx",
            "--time-model",
            str(path),
            "--time-inputs",
            str(timing_inputs),
            "--time-n",
            str(TIMED),
        ]
        done = subprocess.run(child, capture_output=True, text=True, check=True)
        report["timing"][p] = json.loads(done.stdout.strip().splitlines()[-1])
        print(f"{p}: {report['timing'][p]}", flush=True)
    _write_json(folder / "report.json", report)
    _write_json(folder / "vocab.json", {"moves": vocab, "elo_bins": create_elo_dict()})
    n = min(FIXTURES, len(fens))
    sub = {k: v[:n] for k, v in feeds.items()}
    rows = fixture_rows(fens[:n], elos[:n], sub["boards"], legal[:n], out["fp32"][0][:n], vocab)
    (folder / "fixtures.json").write_text(json.dumps(rows) + "\n", "utf-8")
    manifest = {
        "version": VERSION,
        "commit": commit,
        "limit": limit,
        "counts": report["counts"],
        "sizes_bytes": report["sizes_bytes"],
        "top1": {"export": report["export"]["top1"]}
        | {p: c["top1"] for p, c in report["parity"].items()},
        "gates": report["gates"],
        "wall_s": round(time.monotonic() - started, 1),
    }
    _write_json(folder / "manifest.json", manifest)
    return report


def log_manifest(manifest: Mapping[str, Any], mlruns_dir: Path) -> None:
    """Log one MLflow run in the `maia-onnx` experiment from a finished manifest."""
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("maia-onnx", mlruns_dir):
        mlflow.log_params(
            {
                "version": manifest["version"],
                "commit": manifest["commit"],
                "smallest": manifest["gates"]["smallest"],
            }
        )
        metrics = {f"bytes_{k}": v for k, v in manifest["sizes_bytes"].items()}
        mlflow.log_metrics(metrics | {f"top1_{k}": v for k, v in manifest["top1"].items()})


def main(argv: Sequence[str] | None = None) -> int:
    """Run the study, or time one model in this process (`--time-model`)."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--mistakes", type=Path, help="the H4 mistakes file, puzzles beside it")
    parser.add_argument("--out-dir", type=Path, default=DATA_DIR / "maia")
    parser.add_argument("--workers", type=int, default=2, help="onnxruntime threads for parity")
    parser.add_argument("--limit", type=int, help="first N positions")
    parser.add_argument("--commit", default="unknown", help="code commit (the kernel passes it)")
    parser.add_argument("--no-mlflow", action="store_true", help="skip the MLflow run")
    parser.add_argument("--time-model", type=Path, help="time this ONNX file and print JSON")
    parser.add_argument("--time-inputs", type=Path, help="npz with the timing inputs")
    parser.add_argument("--time-n", type=int, default=TIMED)
    args = parser.parse_args(argv)
    if args.time_model:
        print(json.dumps(time_model(args.time_model, args.time_inputs, args.time_n)))
        return 0
    if args.mistakes is None:
        print(f"error: pass --mistakes ({MISTAKES_FILE}).", file=sys.stderr)
        return 1
    report = run(args.mistakes, args.out_dir, args.limit, args.commit, args.workers)
    folder = args.out_dir / folder_name(args.limit)
    if not args.no_mlflow:
        log_manifest(json.loads((folder / "manifest.json").read_text("utf-8")), MLRUNS_DIR)
    print(f"Gates {report['gates']}. Report in {folder / 'report.json'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
