"""MLflow helpers. Every run logs to one local SQLite store and tags the git commit."""

import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import mlflow
from mlflow.entities import Run

from premove_ml.paths import MLRUNS_DIR


def tracking_uri(mlruns_dir: Path = MLRUNS_DIR) -> str:
    """Return the SQLite tracking URI for a store folder. Works on Windows and Linux."""
    return "sqlite:///" + (mlruns_dir / "mlflow.db").resolve().as_posix()


def git_commit() -> str:
    """Return the current git commit, or "unknown" outside a git checkout."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return out.stdout.strip()


@contextmanager
def start_run(experiment: str, mlruns_dir: Path = MLRUNS_DIR) -> Iterator[Run]:
    """Open an MLflow run in the local store, creating the experiment on first use.

    Args:
        experiment: Experiment name, for example "data-puzzles".
        mlruns_dir: Store folder. Tests pass a temporary one.

    Yields:
        The active run. Log parameters and metrics with `mlflow.log_*`.
    """
    mlruns_dir.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(tracking_uri(mlruns_dir))
    found = mlflow.get_experiment_by_name(experiment)
    if found is None:
        artifacts = (mlruns_dir / "artifacts").resolve().as_uri()
        experiment_id = mlflow.create_experiment(experiment, artifact_location=artifacts)
    else:
        experiment_id = found.experiment_id
    with mlflow.start_run(experiment_id=experiment_id, tags={"git_commit": git_commit()}) as run:
        yield run
