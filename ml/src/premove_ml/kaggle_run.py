"""Run the theme feature job on Kaggle CPU through the kaggle CLI.

Run from the repo root:

    uv run --package premove-ml python -m premove_ml.kaggle_run data --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run push --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run status --user <name>
    uv run --package premove-ml python -m premove_ml.kaggle_run fetch --user <name>

The kaggle CLI 1.8.0 or later reads its token from `~/.kaggle/access_token.txt`. This module
never reads the token. Every Kaggle call goes through the CLI.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

from premove_ml.features import FEATURES_VERSION
from premove_ml.paths import DATA_DIR, ML_ROOT, MLRUNS_DIR
from premove_ml.theme_features import _code_state, log_manifest

CODE_DATASET = "premove-ml-code"
"""Private dataset with the premove-ml wheel and `job.json`. Each push adds a version."""

PUZZLE_DATASET = "premove-puzzles-v1"
"""Private dataset with the laptop's `puzzles.parquet` and its manifest. Uploaded once."""

KERNEL = "premove-theme-features"
MIN_CLI = (1, 8, 0)
KAGGLE_WORKERS = 4
"""Kaggle CPU kernels have 4 cores."""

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


def kernel_metadata(user: str) -> dict[str, Any]:
    """Return `kernel-metadata.json` for the feature kernel: private CPU script, internet on."""
    return {
        "id": f"{user}/{KERNEL}",
        "title": KERNEL,
        "code_file": "kernel.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": True,
        "dataset_sources": [f"{user}/{CODE_DATASET}", f"{user}/{PUZZLE_DATASET}"],
        "competition_sources": [],
        "kernel_sources": [],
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


def data(user: str) -> None:
    """Upload the laptop's puzzle Parquet and manifest once, as a private dataset."""
    _check_cli()
    source = DATA_DIR / "puzzles"
    folder = _fresh(DATA_DIR / "kaggle" / PUZZLE_DATASET)
    for name in ("puzzles.parquet", "manifest.json"):
        try:
            os.link(source / name, folder / name)  # no 300 MB copy on the same drive
        except OSError:
            shutil.copy2(source / name, folder / name)
    _upload(user, PUZZLE_DATASET, folder, "puzzles v1")
    print(f"Uploaded {PUZZLE_DATASET}.")


def push(user: str, workers: int, limit: int | None) -> None:
    """Upload the code as a wheel with `job.json`, then start the kernel."""
    _check_cli()
    commit, dirty = _code_state()
    if dirty or commit == "unknown":
        raise KaggleError("commit ml/src first. The wheel must match the commit in the manifest.")
    stage = DATA_DIR / "kaggle"
    code = _fresh(stage / "code")
    _run(["uv", "build", "--package", "premove-ml", "--wheel", "--out-dir", str(code)])
    wheel = next(code.glob("premove_ml-*.whl")).name
    manifest = json.loads((DATA_DIR / "puzzles" / "manifest.json").read_text("utf-8"))
    deps = tomllib.loads((ML_ROOT / "pyproject.toml").read_text("utf-8"))["project"]["dependencies"]
    _write_json(
        code / "job.json",
        {
            "wheel": wheel,
            "commit": commit,
            "sha256": manifest["sha256"],
            "workers": workers,
            "requirements": [d for d in deps if not d.startswith("mlflow")],
            "args": [] if limit is None else ["--limit", str(limit)],
        },
    )
    _upload(user, CODE_DATASET, code, f"commit {commit}")
    kernel = _fresh(stage / "kernel")
    shutil.copy2(ML_ROOT / "kaggle" / "kernel.py", kernel / "kernel.py")
    _write_json(kernel / "kernel-metadata.json", kernel_metadata(user))
    print(_run(["kaggle", "kernels", "push", "-p", str(kernel)]).stdout.strip())


def status(user: str) -> None:
    """Print the kernel status from the kaggle CLI."""
    _check_cli()
    print(_run(["kaggle", "kernels", "status", f"{user}/{KERNEL}"]).stdout.strip())


def fetch(user: str, mlruns_dir: Path) -> None:
    """Download the kernel output and place new shards under `ml/data/features/`.

    Shards that exist on the laptop stay. When the manifest arrived, log one MLflow run.
    """
    _check_cli()
    download = _fresh(DATA_DIR / "kaggle" / "output")
    _run(["kaggle", "kernels", "output", f"{user}/{KERNEL}", "-p", str(download)])
    placed = 0
    for got in sorted((download / "features").glob(f"theme-{FEATURES_VERSION}*/**/*")):
        if got.is_dir() or got.suffix in (".part", ".lock"):
            continue
        target = DATA_DIR / "features" / got.relative_to(download / "features")
        if target.suffix == ".parquet" and target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(got, target)
        placed += target.suffix == ".parquet"
    print(f"Placed {placed} new shards under {DATA_DIR / 'features'}.")
    manifest = DATA_DIR / "features" / f"theme-{FEATURES_VERSION}" / "manifest.json"
    if manifest.exists():
        log_manifest(json.loads(manifest.read_text("utf-8")), mlruns_dir)
        print("Logged the manifest to MLflow.")


def main(argv: list[str] | None = None) -> int:
    """Run one subcommand: data, push, status or fetch.

    Returns:
        0 on success, 1 when a check or a command fails.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["data", "push", "status", "fetch"])
    parser.add_argument("--user", default=os.environ.get("KAGGLE_USERNAME"), help="Kaggle user")
    parser.add_argument("--workers", type=int, default=KAGGLE_WORKERS)
    parser.add_argument("--limit", type=int, help="run a sample on Kaggle")
    parser.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR, help="MLflow store")
    args = parser.parse_args(argv)
    if not args.user:
        print("error: pass --user or set KAGGLE_USERNAME.", file=sys.stderr)
        return 1
    try:
        if args.command == "data":
            data(args.user)
        elif args.command == "push":
            push(args.user, args.workers, args.limit)
        elif args.command == "status":
            status(args.user)
        else:
            fetch(args.user, args.mlruns_dir)
    except KaggleError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
