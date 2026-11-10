"""Kaggle kernel for the theme feature job. `premove_ml.kaggle_run push` uploads and starts it.

It runs on Kaggle only. The code dataset holds the premove-ml wheel and `job.json`. The puzzle
dataset holds `puzzles.parquet` and its manifest. Shards go to /kaggle/working/features/.
"""

import json
import subprocess
import sys
from pathlib import Path

INPUT = Path("/kaggle/input")
OUTPUT = Path("/kaggle/working/features")


def find(name: str) -> Path:
    """Return the first file called `name` under the attached datasets."""
    found = sorted(INPUT.rglob(name))
    if not found:
        sys.exit(f"error: {name} not found under {INPUT}")
    return found[0]


job = json.loads(find("job.json").read_text("utf-8"))
print(f"Python {sys.version.split()[0]}, code commit {job['commit']}", flush=True)
pip = [sys.executable, "-m", "pip", "install", "--quiet"]
# --no-deps skips mlflow. The job runs with --no-mlflow, and MLflow logs on the laptop.
subprocess.run([*pip, "--no-deps", "--ignore-requires-python", str(find(job["wheel"]))], check=True)
subprocess.run([*pip, *job["requirements"]], check=True)
command = [
    sys.executable,
    "-m",
    "premove_ml.theme_features",
    "--puzzles",
    str(find("puzzles.parquet")),
    "--out-dir",
    str(OUTPUT),
    "--workers",
    str(job["workers"]),
    "--commit",
    job["commit"],
    "--expect-sha256",
    job["sha256"],
    "--no-mlflow",
    *job["args"],
]
sys.exit(subprocess.run(command, check=False).returncode)
