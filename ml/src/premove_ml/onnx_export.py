"""Export the served LightGBM models to ONNX and measure them (E8, ADR 0014).

Served models: 6 theme boosters (`THEME_SOURCES`), the blunder model without the clock, and the
think-time model. Parity and timing use 10,000 validation rows per model, never the test split.

    uv run --package premove-ml python -m premove_ml.onnx_export export
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import numpy.typing as npt
import onnxruntime as ort
from onnxmltools import convert_lightgbm
from onnxmltools.convert.common.data_types import FloatTensorType

from premove_ml import blunder_risk, theme_lgbm, think_time
from premove_ml.paths import DATA_DIR, MLRUNS_DIR

EXPORT_VERSION = "v1"
OPSET = 15
"""The highest ONNX opset onnxmltools 1.16 converts LightGBM to."""
OUT_DIR = DATA_DIR / "models" / f"onnx-{EXPORT_VERSION}"
ROWS = 10_000
MEASURE_KEYS = ("bytes", "cold_load_s", "warm_load_s", "latency_1_ms", "batch_s", "batch_rows")


def export_booster(booster: lgb.Booster, path: Path) -> Path:
    """Convert one booster to an ONNX file with one float input `x` and no ZipMap.

    The booster goes through its model text first. A booster loaded from text names its
    objective in full (`regression_l1`), the form the converter knows.
    """
    loaded = lgb.Booster(model_str=booster.model_to_string())
    n = loaded.num_feature()
    model = convert_lightgbm(
        loaded, initial_types=[("x", FloatTensorType([None, n]))], target_opset=OPSET, zipmap=False
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(model.SerializeToString())
    return path


def _session(path: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.log_severity_level = 3  # the label output warns about its shape on every run
    options.intra_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def _run(session: ort.InferenceSession, x: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
    names = [o.name for o in session.get_outputs()]
    if "probabilities" in names:
        (probs,) = session.run(["probabilities"], {"x": x.astype(np.float32)})
        return np.asarray(probs, dtype=np.float64)[:, 1]
    (values,) = session.run([names[0]], {"x": x.astype(np.float32)})
    return np.asarray(values, dtype=np.float64).ravel()


def onnx_predict(path: Path, x: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
    """The positive-class probability of a binary model, or the value of a regression model."""
    return _run(_session(path), x)


def parity(
    booster: lgb.Booster, path: Path, x: npt.NDArray[Any], cut: float | None = None
) -> dict[str, Any]:
    """Compare ONNX with LightGBM on the same rows.

    Args:
        booster: The LightGBM model.
        path: Its ONNX file.
        x: Rows in the booster's column order.
        cut: For a binary model, also count the rows whose yes or no call differs at this cut.
    """
    want = np.asarray(booster.predict(x), dtype=np.float64)
    got = onnx_predict(path, x)
    out: dict[str, Any] = {"rows": len(x), "max_abs_diff": float(np.abs(got - want).max())}
    if cut is not None:
        out["flips"] = int(((got >= cut) != (want >= cut)).sum())
    return out


def measure(
    path: Path,
    x: npt.NDArray[Any],
    warm_runs: int = 5,
    latency_runs: int = 100,
    batch_rows: int = ROWS,
) -> dict[str, Any]:
    """Size, load time and inference time of one ONNX file, one thread.

    `cold_load_s` is the first load of this file in the process. The OS may cache the file.
    """
    start = time.perf_counter()
    session = _session(path)
    cold = time.perf_counter() - start
    warm = []
    for _ in range(warm_runs):
        start = time.perf_counter()
        _session(path)
        warm.append(time.perf_counter() - start)
    one = x[:1]
    _run(session, one)
    latency = []
    for _ in range(latency_runs):
        start = time.perf_counter()
        _run(session, one)
        latency.append(time.perf_counter() - start)
    batch = x[:batch_rows]
    start = time.perf_counter()
    _run(session, batch)
    return {
        "bytes": path.stat().st_size,
        "cold_load_s": cold,
        "warm_load_s": statistics.median(warm),
        "latency_1_ms": statistics.median(latency) * 1000,
        "batch_s": time.perf_counter() - start,
        "batch_rows": len(batch),
    }


def rss_bytes() -> int:
    """Resident memory of this process. Windows and Linux."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        info = kernel32.K32GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        info.restype = wintypes.BOOL
        if not info(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return int(counters.WorkingSetSize)
    pages = int(Path("/proc/self/statm").read_text().split()[1])
    import os

    return pages * os.sysconf("SC_PAGE_SIZE")


def write_manifest(
    out_dir: Path, models: Mapping[str, Mapping[str, Any]], extra: Mapping[str, Any]
) -> Path:
    """Write `manifest.json`.

    It holds each model with the sha256 of its file, the served method per theme and `extra`.
    """
    entries = {}
    for name, entry in models.items():
        digest = hashlib.sha256((out_dir / entry["file"]).read_bytes()).hexdigest()
        entries[name] = {**entry, "sha256": digest}
    manifest = {**extra, "theme_sources": theme_lgbm.THEME_SOURCES, "models": entries}
    path = out_dir / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    return path


def _served() -> list[tuple[str, Path, str, float | None]]:
    """(name, booster file, data source, cut) for every served booster."""
    info = json.loads((theme_lgbm.MODEL_DIR / "model.json").read_text("utf-8"))
    themes = [t for t in theme_lgbm.PATTERN_THEMES if theme_lgbm.THEME_SOURCES[t] == "lightgbm"]
    out: list[tuple[str, Path, str, float | None]] = [
        (f"theme-{t}", theme_lgbm.MODEL_DIR / f"{t}.txt", "theme", info["thresholds"][t])
        for t in themes
    ]
    out.append(("blunder-noclock", blunder_risk.MODEL_DIR / "model-noclock.txt", "blunder", None))
    out.append(("think-time", think_time.MODEL_DIR / "model.txt", "think", None))
    return out


def _rows() -> dict[str, npt.NDArray[np.float32]]:
    theme = theme_lgbm.load_split(theme_lgbm.FEATURES_DIR, "validation", limit=ROWS).x
    think = think_time.load_split(think_time.LINES_DIR, "validation").x[:ROWS]
    cols = [think_time.FEATURE_COLUMNS.index(c) for c in blunder_risk.NOCLOCK_COLUMNS]
    return {"theme": theme, "think": think, "blunder": think[:, cols]}


def export(out_dir: Path) -> dict[str, Any]:
    """Export, check and time every served booster. Returns the manifest fields."""
    rows = _rows()
    models: dict[str, dict[str, Any]] = {}
    for name, source, data, cut in _served():
        booster = lgb.Booster(model_file=str(source))
        path = export_booster(booster, out_dir / f"{name}.onnx")
        x = rows[data]
        models[name] = {
            "file": path.name,
            "source": source.relative_to(DATA_DIR).as_posix(),
            "cut": cut,
            "parity": parity(booster, path, x, cut),
            "measure": measure(path, x),
            "lightgbm_text_bytes": source.stat().st_size,
        }
        print(f"{name}: {models[name]['parity']} {models[name]['measure']}", flush=True)
    before = rss_bytes()
    sessions = [_session(out_dir / m["file"]) for m in models.values()]
    loaded = rss_bytes() - before
    del sessions
    extra = {
        "export_version": EXPORT_VERSION,
        "opset": OPSET,
        "rows_split": "validation",
        "all_sessions_rss_bytes": loaded,
        "versions": {p: version(p) for p in ("lightgbm", "onnx", "onnxmltools", "onnxruntime")},
    }
    write_manifest(out_dir, models, extra)
    return {**extra, "models": models}


def _log_mlflow(mlruns_dir: Path, result: Mapping[str, Any]) -> str:
    import mlflow

    from premove_ml.tracking import start_run

    with start_run("ml-serving", mlruns_dir) as run:
        mlflow.log_params({"export_version": EXPORT_VERSION, "opset": OPSET, **result["versions"]})
        mlflow.log_metric("all_sessions_rss_bytes", result["all_sessions_rss_bytes"])
        for name, m in result["models"].items():
            mlflow.log_metric(f"{name}_max_abs_diff", m["parity"]["max_abs_diff"])
            for key in ("bytes", "cold_load_s", "warm_load_s", "latency_1_ms", "batch_s"):
                mlflow.log_metric(f"{name}_{key}", m["measure"][key])
        return str(run.info.run_id)


def main(argv: Sequence[str] | None = None) -> int:
    """Run `export`. Returns 0, or 1 when a source model is missing."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("export")
    cmd.add_argument("--out-dir", type=Path, default=OUT_DIR)
    cmd.add_argument("--mlruns-dir", type=Path, default=MLRUNS_DIR)
    cmd.add_argument("--no-mlflow", action="store_true")
    args = parser.parse_args(argv)
    missing = [str(source) for _, source, _, _ in _served() if not source.exists()]
    if missing:
        print(f"error: missing models: {', '.join(missing)}. Train them first.", file=sys.stderr)
        return 1
    result = export(args.out_dir)
    print(f"Wrote {args.out_dir / 'manifest.json'}.")
    if not args.no_mlflow:
        print(f"MLflow run {_log_mlflow(args.mlruns_dir, result)} (experiment ml-serving).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
