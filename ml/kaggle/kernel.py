"""Kaggle kernel for one premove-ml job. `premove_ml.kaggle_run push` uploads and starts it.

It runs on Kaggle only. The code dataset holds the workspace wheels and `job.json`. `job.json`
names the module, the input files to find under /kaggle/input, the output folder and the
arguments. Output goes to /kaggle/working/<out>/.
"""

import json
import subprocess
import sys
from pathlib import Path

INPUT = Path("/kaggle/input")
WORKING = Path("/kaggle/working")


def find(name: str) -> Path:
    """Return the first file called `name` under the attached datasets."""
    found = sorted(INPUT.rglob(name))
    if not found:
        sys.exit(f"error: {name} not found under {INPUT}")
    return found[0]


job = json.loads(find("job.json").read_text("utf-8"))
print(f"Python {sys.version.split()[0]}, {job['module']}, code commit {job['commit']}", flush=True)
pip = [sys.executable, "-m", "pip", "install", "--quiet"]
# --no-deps skips mlflow. The job runs with --no-mlflow, and MLflow logs on the laptop.
wheels = [str(find(name)) for name in job["wheels"]]
subprocess.run([*pip, "--no-deps", "--ignore-requires-python", *wheels], check=True)
subprocess.run([*pip, *job["requirements"]], check=True)
if job.get("no_deps"):
    subprocess.run([*pip, "--no-deps", "--ignore-requires-python", *job["no_deps"]], check=True)
if job.get("apt"):
    subprocess.run(["apt-get", "update", "-qq"], check=True)
    subprocess.run(["apt-get", "install", "-y", "-qq", *job["apt"]], check=True)
command = [
    sys.executable,
    "-m",
    job["module"],
    "--out-dir",
    str(WORKING / job["out"]),
    "--workers",
    str(job["workers"]),
    "--commit",
    job["commit"],
    "--no-mlflow",
]
for flag, name in job["inputs"].items():
    command += [flag, str(find(name))]
if "sha256" in job:
    command += ["--expect-sha256", job["sha256"]]
command += job["args"]
sys.exit(subprocess.run(command, check=False).returncode)
