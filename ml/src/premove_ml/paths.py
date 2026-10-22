"""Fixed folders of the ML workspace, resolved from this file, not the working directory."""

from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[2]
"""The `ml/` folder."""

DATA_DIR = ML_ROOT / "data"
"""Downloaded and built data. Gitignored."""

MLRUNS_DIR = ML_ROOT / "mlruns"
"""MLflow store: `mlflow.db` and `artifacts/`. Gitignored."""
