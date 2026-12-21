"""Run a long ML job on Kaggle CPU through the kaggle CLI.

Run from the repo root. `--job theme` (the default) runs the theme feature job. `--job dump`
runs the dump extraction. `--job human` runs the H4 human-optimal study. `--job traces` runs
the H5 eval term traces. `--job maia` runs the H3 Maia-2 ONNX export and parity. `--job siblings`
runs the H6 sibling keys against embeddings. `--job concept` labels the c11 concept EBM rows.
`--job playout` plays the c9 shape E starts against Maia-2. `--job players` builds the
per-game style table from the output of the two dump kernels. `--job types` runs the player
types study on that table. `--job placing` scores the type classifier on it.

    uv run --package premove-ml python -m premove_ml.kaggle_run data --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run status --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run fetch --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --job dump --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run data --job human --user <name>

The kaggle CLI 1.8.0 or later reads its token from `~/.kaggle/access_token.txt`. This module
never reads the token. Every Kaggle call goes through the CLI.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from premove_ml import (
    concept_ebm,
    concept_rows,
    dump_extract,
    eval_traces,
    human_optimal,
    maia_onnx,
    plan_views,
    player_classifier,
    player_games,
    player_types,
    playout_audit,
    sibling_embeddings,
    slide_names,
    theme_features,
)
from premove_ml.features import FEATURES_VERSION
from premove_ml.paths import DATA_DIR, ML_ROOT, MLRUNS_DIR
from premove_ml.theme_features import _code_state

CODE_DATASET = "premove-ml-code"
"""Private dataset with the code wheels and `job.json`. Each push adds a version."""

WHEEL_PACKAGES = ("premove-chess", "premove-ml")
"""Workspace packages the kernel installs. premove-ml imports premove-chess."""

PUZZLE_DATASET = "premove-puzzles-v1"
"""Private dataset with the laptop's `puzzles.parquet` and its manifest. Uploaded once."""

HUMAN_DATASET = "premove-human-optimal-v1"
"""Private dataset with the three H4 input files from `human_optimal --build`."""

TRACES_DATASET = "premove-eval-traces-v1"
"""Private dataset with the H5 input file from `eval_traces --build`."""

SIBLINGS_DATASET = "premove-sibling-embeddings-v2"
"""Private dataset with the c9 round 2 input file from `sibling_embeddings --build`."""

CONCEPT_DATASET = "premove-concept-rows-v1"
"""Private dataset with the c11 candidates from `concept_rows --build`."""

EBM_DATASET = "premove-concept-ebm-v1"
"""Private dataset with the c11 rows that the `concept` job wrote."""

SLIDES_DATASET = "premove-slide-windows-v2"
"""Private dataset with the c11 quiet windows from `slide_model`."""

PLAYOUT_DATASET = "premove-play-it-out-v1"
"""Private dataset with the c9 shape E slide starts from `playout_audit --build`."""

PLANS_DATASET = "premove-plan-views-v1"
"""Private dataset with the c20 pool rows from `plan_views --build`."""

KERNEL = "premove-theme-features"
DUMP_KERNEL = "premove-dump-extract"
DUMP_MONTH = "2026-10"
PLAYERS_KERNEL = "premove-player-games"
DUMP_STOP_AFTER_S = 39_600
"""11 hours. The job stops cleanly before Kaggle's 12 hour limit, so Kaggle keeps the output."""

MIN_CLI = (1, 8, 0)
KAGGLE_WORKERS = 4
"""Kaggle CPU kernels have 4 cores."""


@dataclass(frozen=True)
class Job:
    """One Kaggle job: its kernel, module, inputs and output folder."""

    kernel: str
    module: str
    out: str
    """Folder under `ml/data/` on the laptop and under `/kaggle/working/` on Kaggle."""
    fetch_glob: str
    """Folders under `out` that `fetch` places on the laptop."""
    workers: int
    limit_flag: str
    log_manifest: Callable[[Mapping[str, Any], Path], None]
    datasets: tuple[str, ...] = ()
    """Datasets attached besides the code dataset."""
    inputs: dict[str, str] = field(default_factory=dict)
    """Job flag to file name. The kernel finds each file under /kaggle/input."""
    args: tuple[str, ...] = ()
    requirements: tuple[str, ...] = ()
    """Packages besides the ml dependencies."""
    no_deps: tuple[str, ...] = ()
    """Packages pip installs with --no-deps and --ignore-requires-python."""
    apt: tuple[str, ...] = ()
    """Debian packages the kernel installs."""
    kernels: tuple[str, ...] = ()
    """Kernels whose output is attached under /kaggle/input."""


JOBS = {
    "theme": Job(
        kernel=KERNEL,
        module="premove_ml.theme_features",
        out="features",
        fetch_glob=f"theme-{FEATURES_VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=theme_features.log_manifest,
        datasets=(PUZZLE_DATASET,),
        inputs={"--puzzles": "puzzles.parquet"},
    ),
    "dump": Job(
        kernel=DUMP_KERNEL,
        module="premove_ml.dump_extract",
        out="dumps",
        fetch_glob=f"positions-{dump_extract.POSITIONS_VERSION}",
        workers=3,  # The reader process needs the fourth core.
        limit_flag="--limit-games",
        log_manifest=dump_extract.log_manifest,
        args=("--month", DUMP_MONTH, "--stop-after-s", str(DUMP_STOP_AFTER_S)),
    ),
    "human": Job(
        kernel="premove-human-optimal",
        module="premove_ml.human_optimal",
        out="human",
        fetch_glob=f"human-optimal-{human_optimal.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=human_optimal.log_manifest,
        datasets=(HUMAN_DATASET,),
        inputs={"--mistakes": human_optimal.MISTAKES_FILE},
        args=("--engine", "/usr/games/stockfish"),
        # maia2 0.11.0 declares Python below 3.13 and torch below 2.9. Kaggle has torch.
        no_deps=("maia2==0.11.0",),
        requirements=("einops", "gdown", "pyyaml", "pyzstd", "pandas", "tqdm"),
        apt=("stockfish",),
    ),
    "traces": Job(
        kernel="premove-eval-traces",
        module="premove_ml.eval_traces",
        out="traces",
        fetch_glob=f"eval-traces-{eval_traces.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=eval_traces.log_manifest,
        datasets=(TRACES_DATASET,),
        inputs={"--positions": eval_traces.POSITIONS_FILE},
        # Stockfish 11 and 15 build under /tmp, so no binary reaches the kernel output.
        args=("--engine", "/usr/games/stockfish", "--build-dir", "/tmp/sf"),
        apt=("stockfish",),
    ),
    "maia": Job(
        kernel="premove-maia-onnx",
        module="premove_ml.maia_onnx",
        out="maia",
        fetch_glob=f"maia-onnx-{maia_onnx.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=maia_onnx.log_manifest,
        datasets=(HUMAN_DATASET,),  # reuses the H4 positions
        inputs={"--mistakes": human_optimal.MISTAKES_FILE},
        no_deps=("maia2==0.11.0",),
        # onnxscript serves the dynamo exporter if the TorchScript one fails.
        requirements=("einops", "gdown", "pyyaml", "pyzstd", "pandas", "tqdm", "onnxscript"),
    ),
    "siblings": Job(
        kernel="premove-sibling-embeddings",
        module="premove_ml.sibling_embeddings",
        out="siblings",
        fetch_glob=f"sibling-embeddings-{sibling_embeddings.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=sibling_embeddings.log_manifest,
        datasets=(SIBLINGS_DATASET,),
        inputs={"--puzzles": sibling_embeddings.PUZZLES_FILE},
        no_deps=("maia2==0.11.0",),
        # huggingface_hub and safetensors fetch and load the ChessLM weights.
        requirements=("einops", "gdown", "pyyaml", "pyzstd", "pandas", "tqdm")
        + ("huggingface_hub", "safetensors"),
    ),
    "concept": Job(
        kernel="premove-concept-rows",
        module="premove_ml.concept_rows",
        out="concept",
        fetch_glob=f"concept-rows-{concept_rows.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=concept_rows.log_manifest,
        datasets=(CONCEPT_DATASET,),
        inputs={"--positions": concept_rows.POSITIONS_FILE},
        args=("--engine", "/usr/games/stockfish"),
        apt=("stockfish",),
    ),
    "ebm": Job(
        kernel="premove-concept-ebm",
        module="premove_ml.concept_ebm",
        out="concept",
        fetch_glob=f"concept-ebm-{concept_ebm.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=concept_ebm.log_manifest,
        datasets=(EBM_DATASET,),
        inputs={"--rows": concept_ebm.ROWS_FILE},
        requirements=("interpret-core==0.7.8",),
    ),
    "slides": Job(
        kernel="premove-slide-ebm",
        module="premove_ml.slide_names",
        out="concept",
        fetch_glob=f"slide-ebm-{slide_names.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=slide_names.log_manifest,
        datasets=(SLIDES_DATASET,),
        inputs={"--train": slide_names.TRAIN_FILE, "--test": slide_names.TEST_FILE},
        args=("--fit",),
        requirements=("interpret-core==0.7.8",),
    ),
    "playout": Job(
        kernel="premove-play-it-out",
        module="premove_ml.playout_audit",
        out="playout",
        fetch_glob=f"playout-{playout_audit.VERSION}*",
        workers=1,  # The run is serial, under 15 minutes.
        limit_flag="--limit",
        log_manifest=playout_audit.log_manifest,
        datasets=(PLAYOUT_DATASET,),
        inputs={"--starts": playout_audit.STARTS_FILE},
        args=("--engine", "/usr/games/stockfish"),
        no_deps=("maia2==0.11.0",),
        requirements=("einops", "gdown", "pyyaml", "pyzstd", "pandas", "tqdm"),
        apt=("stockfish",),
    ),
    "plans": Job(
        kernel="premove-plan-views",
        module="premove_ml.plan_views",
        out="plan-views",
        fetch_glob=f"views-{plan_views.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=plan_views.log_manifest,
        datasets=(PLANS_DATASET,),
        inputs={"--rows": plan_views.ROWS_FILE},
        args=("--engine", "/usr/games/stockfish"),
        apt=("stockfish",),
    ),
    "players": Job(
        kernel=PLAYERS_KERNEL,
        module="premove_ml.player_games",
        out="players",
        fetch_glob=f"player-games-{player_games.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=player_games.log_manifest,
        args=("--dumps", "/kaggle/input", "--memory", "5GB"),
        kernels=(DUMP_KERNEL, f"{DUMP_KERNEL}-2026-11"),
    ),
    "types": Job(
        kernel="premove-player-types",
        module="premove_ml.player_types",
        out="player-types",
        fetch_glob=f"discover-{player_types.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=player_types.log_manifest,
        inputs={"--games": player_types.GAMES_FILE},
        kernels=(PLAYERS_KERNEL,),
    ),
    "placing": Job(
        kernel="premove-player-placing",
        module="premove_ml.player_classifier",
        out="player-types",
        fetch_glob=f"placing-{player_classifier.VERSION}*",
        workers=KAGGLE_WORKERS,
        limit_flag="--limit",
        log_manifest=player_classifier.log_manifest,
        args=("--method", "archetypes", "--types", "5"),
        inputs={"--games": player_types.GAMES_FILE},
        kernels=(PLAYERS_KERNEL,),
    ),
}


def job_spec(job: str, month: str | None = None) -> Job:
    """The job, with the dump month applied. Each month other than `DUMP_MONTH` has its own kernel.

    A push to a kernel starts a new version and replaces its output. So a second month in its own
    kernel runs next to the first one, and `fetch` of the first month still finds its shards.
    """
    spec = JOBS[job]
    if month is None or month == DUMP_MONTH and job == "dump":
        return spec
    if job != "dump":
        raise KaggleError("--month works with --job dump only.")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise KaggleError("--month takes a month like 2026-11.")
    args = ("--month", month, "--stop-after-s", str(DUMP_STOP_AFTER_S))
    return replace(spec, kernel=f"{DUMP_KERNEL}-{month}", args=args)


_shell = subprocess.run
"""Runs one command. Tests replace it, so no test touches the network."""


class KaggleError(Exception):
    """A kaggle or uv command failed, or a check before it did."""


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        done = _shell(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise KaggleError(f"{cmd[0]} not found. Install it: uv tool install 'kaggle>=1.8.0'")
    if done.returncode and cmd[:3] != ["kaggle", "datasets", "status"]:
        raise KaggleError(f"{' '.join(cmd[:3])} failed: {(done.stderr or done.stdout).strip()}")
    return done


def _check_cli() -> None:
    out = _run(["kaggle", "--version"]).stdout
    parts = out.strip().split()[-1].split(".") if out.strip() else []
    version = tuple(int(p) for p in parts if p.isdigit())
    if version < MIN_CLI:
        raise KaggleError(f"kaggle CLI 1.8.0 or later needed, found {out.strip() or 'none'}.")


def kernel_metadata(user: str, job: str = "theme", month: str | None = None) -> dict[str, Any]:
    """Return `kernel-metadata.json` for a job's kernel: private CPU script, internet on."""
    spec = job_spec(job, month)
    return {
        "id": f"{user}/{spec.kernel}",
        "title": spec.kernel,
        "code_file": "kernel.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [f"{user}/{d}" for d in (CODE_DATASET, *spec.datasets)],
        "competition_sources": [],
        "kernel_sources": [f"{user}/{k}" for k in spec.kernels],
        "model_sources": [],
    }


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", "utf-8")


def _fresh(folder: Path) -> Path:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def _upload(user: str, slug: str, folder: Path, message: str) -> None:
    """Create the private dataset, or add a version. Then wait until Kaggle has processed it."""
    _write_json(
        folder / "dataset-metadata.json",
        {"title": slug, "id": f"{user}/{slug}", "licenses": [{"name": "CC0-1.0"}]},
    )
    if _run(["kaggle", "datasets", "status", f"{user}/{slug}"]).returncode == 0:
        _run(["kaggle", "datasets", "version", "-p", str(folder), "-m", message, "-r", "skip"])
    else:
        _run(["kaggle", "datasets", "create", "-p", str(folder), "-r", "skip"])
    for _ in range(60):
        if "ready" in _run(["kaggle", "datasets", "status", f"{user}/{slug}"]).stdout:
            return
        time.sleep(10)
    raise KaggleError(f"{slug} is not ready after 10 minutes. Check it on kaggle.com.")


def data(user: str, job: str = "theme") -> None:
    """Upload a job's input files once, as a private dataset.

    The theme job uploads the laptop's puzzle Parquet and manifest. The human job uploads the
    three files from `human_optimal --build`. The traces job uploads `eval_traces --build`. The
    siblings job uploads `sibling_embeddings --build`. The concept job uploads
    `concept_rows --build`. The ebm job uploads the fetched `concept` rows. The slides job
    uploads the `slide_model` windows. The playout job uploads `playout_audit --build`. The
    plans job uploads `plan_views --build`.
    """
    jobs = ("theme", "human", "traces", "siblings", "concept", "ebm", "slides", "playout", "plans")
    if job not in jobs:
        raise KaggleError(f"data works with --job {', '.join(jobs)}.")
    _check_cli()
    names: tuple[str, ...]
    if job == "theme":
        slug, source, names = (
            PUZZLE_DATASET,
            DATA_DIR / "puzzles",
            ("puzzles.parquet", "manifest.json"),
        )
    elif job == "traces":
        slug, source = TRACES_DATASET, DATA_DIR / "traces" / "inputs-v1"
        names = (eval_traces.POSITIONS_FILE,)
    elif job == "concept":
        slug, source = CONCEPT_DATASET, DATA_DIR / "concept" / "inputs-v1"
        names = (concept_rows.POSITIONS_FILE,)
    elif job == "ebm":
        slug, source = EBM_DATASET, DATA_DIR / "concept" / f"concept-rows-{concept_rows.VERSION}"
        names = (concept_ebm.ROWS_FILE,)
    elif job == "slides":
        slug, source = SLIDES_DATASET, DATA_DIR / "concept" / "slide-windows-v2"
        names = (slide_names.TRAIN_FILE, slide_names.TEST_FILE)
    elif job == "playout":
        slug, source = PLAYOUT_DATASET, DATA_DIR / "playout" / "inputs-v1"
        names = (playout_audit.STARTS_FILE,)
    elif job == "plans":
        slug, source = PLANS_DATASET, DATA_DIR / "plan-views" / "inputs-v1"
        names = (plan_views.ROWS_FILE,)
    elif job == "siblings":
        slug, source = SIBLINGS_DATASET, DATA_DIR / "siblings" / "inputs-v2"
        names = (sibling_embeddings.PUZZLES_FILE,)
    else:
        hm = human_optimal
        slug, source = HUMAN_DATASET, DATA_DIR / "human" / "inputs-v1"
        names = (hm.MISTAKES_FILE, hm.PUZZLES_FILE, hm.ATTEMPTS_FILE)
    folder = _fresh(DATA_DIR / "kaggle" / slug)
    for name in names:
        if not (source / name).exists():
            raise KaggleError(f"{source / name} is missing. Build it first.")
        try:
            os.link(source / name, folder / name)  # no 300 MB copy on the same drive
        except OSError:
            shutil.copy2(source / name, folder / name)
    _upload(user, slug, folder, f"{job} inputs")
    print(f"Uploaded {slug}.")


def push(
    user: str,
    job: str,
    workers: int | None,
    limit: int | None,
    shard_games: int | None,
    month: str | None = None,
) -> None:
    """Upload the code as a wheel with `job.json`, then start the job's kernel."""
    spec = job_spec(job, month)
    if shard_games is not None and job != "dump":
        raise KaggleError("--shard-games works with --job dump only.")
    _check_cli()
    commit, dirty = _code_state()
    if dirty or commit == "unknown":
        raise KaggleError("commit ml/src first. The wheel must match the commit in the manifest.")
    stage = DATA_DIR / "kaggle"
    code = _fresh(stage / "code")
    wheels = []
    for package in WHEEL_PACKAGES:
        _run(["uv", "build", "--package", package, "--wheel", "--out-dir", str(code)])
        wheels.append(next(code.glob(f"{package.replace('-', '_')}-*.whl")).name)
    deps = tomllib.loads((ML_ROOT / "pyproject.toml").read_text("utf-8"))["project"]["dependencies"]
    args = list(spec.args)
    args += [] if limit is None else [spec.limit_flag, str(limit)]
    args += [] if shard_games is None else ["--shard-games", str(shard_games)]
    job_json: dict[str, Any] = {
        "wheels": wheels,
        "commit": commit,
        "module": spec.module,
        "inputs": spec.inputs,
        "out": spec.out,
        "workers": workers or spec.workers,
        "requirements": [d for d in deps if not d.startswith(("mlflow", "premove"))]
        + list(spec.requirements),
        "args": args,
    }
    if spec.no_deps:
        job_json["no_deps"] = list(spec.no_deps)
    if spec.apt:
        job_json["apt"] = list(spec.apt)
    if job == "theme":
        manifest = json.loads((DATA_DIR / "puzzles" / "manifest.json").read_text("utf-8"))
        job_json["sha256"] = manifest["sha256"]
    _write_json(code / "job.json", job_json)
    _upload(user, CODE_DATASET, code, f"commit {commit}")
    kernel = _fresh(stage / "kernel")
    shutil.copy2(ML_ROOT / "kaggle" / "kernel.py", kernel / "kernel.py")
    _write_json(kernel / "kernel-metadata.json", kernel_metadata(user, job, month))
    print(_run(["kaggle", "kernels", "push", "-p", str(kernel)]).stdout.strip())


def _early_stops(paths: list[Path]) -> None:
    """Print "stopped early, N of about M shards" for each progress file that says so."""
    for path in paths:
        note = dump_extract.early_stop_note(json.loads(path.read_text("utf-8")))
        if note:
            print(f"{path.parent.name}: {note}. The run is not complete.")


def status(user: str, job: str, month: str | None = None) -> None:
    """Print the kernel status. For a finished kernel, also report an early stop."""
    spec = job_spec(job, month)
    _check_cli()
    slug = f"{user}/{spec.kernel}"
    out = _run(["kaggle", "kernels", "status", slug]).stdout.strip()
    print(out)
    if "COMPLETE" in out.upper():
        folder = _fresh(DATA_DIR / "kaggle" / "status")
        pattern = ["--file-pattern", r"progress\.json$"]
        _run(["kaggle", "kernels", "output", slug, "-p", str(folder), *pattern])
        _early_stops(sorted(folder.rglob("progress.json")))


def fetch(user: str, job: str, mlruns_dir: Path, month: str | None = None) -> None:
    """Download the kernel output and place new shards under `ml/data/<out>/`.

    Shards that exist on the laptop stay. Each manifest that arrived logs one MLflow run.
    """
    spec = job_spec(job, month)
    _check_cli()
    download = _fresh(DATA_DIR / "kaggle" / "output")
    _run(["kaggle", "kernels", "output", f"{user}/{spec.kernel}", "-p", str(download)])
    placed = 0
    manifests: list[Path] = []
    progress: list[Path] = []
    for got in sorted((download / spec.out).glob(f"{spec.fetch_glob}/**/*")):
        if got.is_dir() or got.suffix in (".part", ".lock"):
            continue
        target = DATA_DIR / spec.out / got.relative_to(download / spec.out)
        if target.suffix == ".parquet" and target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(got, target)
        placed += target.suffix == ".parquet"
        if target.name == "manifest.json":
            manifests.append(target)
        if target.name == "progress.json":
            progress.append(target)
    print(f"Placed {placed} new shards under {DATA_DIR / spec.out}.")
    _early_stops(progress)
    for manifest in manifests:
        spec.log_manifest(json.loads(manifest.read_text("utf-8")), mlruns_dir)
        print(f"Logged {manifest.parent.name} to MLflow.")


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand: data, push, status or fetch.

    Returns:
        0 on success, 1 when a check or a command fails.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["data", "push", "status", "fetch"])
    parser.add_argument("--job", choices=sorted(JOBS), default="theme", help="default: theme")
    parser.add_argument("--user", default=os.environ.get("KAGGLE_USERNAME"), help="Kaggle user")
    parser.add_argument("--workers", type=int, help="default: 4, or 3 for dump")
    parser.add_argument("--limit", type=int, help="run a sample on Kaggle")
    parser.add_argument("--shard-games", type=int, help="raw games per shard (dump job)")
    parser.add_argument("--month", help=f"dump month (dump job, default {DUMP_MONTH})")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    args = parser.parse_args(argv)
    if not args.user:
        print("error: pass --user or set KAGGLE_USERNAME.", file=sys.stderr)
        return 1
    try:
        if args.command == "data":
            data(args.user, args.job)
        elif args.command == "push":
            push(args.user, args.job, args.workers, args.limit, args.shard_games, args.month)
        elif args.command == "status":
            status(args.user, args.job, args.month)
        else:
            fetch(args.user, args.job, args.mlruns_dir, args.month)
    except KaggleError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
