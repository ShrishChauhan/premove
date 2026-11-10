import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from premove_ml import kaggle_run
from premove_ml.kaggle_run import CODE_DATASET, KERNEL, PUZZLE_DATASET, kernel_metadata, main

USER = "someone"


class FakeShell:
    """Records commands. Answers like the kaggle and uv CLIs, with no network."""

    def __init__(self, version: str = "Kaggle API 1.8.2", dataset_exists: bool = True) -> None:
        self.calls: list[list[str]] = []
        self.version = version
        self.dataset_exists = dataset_exists

    def __call__(self, cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(cmd)
        out, code = "", 0
        if cmd[:2] == ["kaggle", "--version"]:
            out = self.version
        elif cmd[:3] == ["kaggle", "datasets", "status"]:
            out, code = ("ready", 0) if self.dataset_exists else ("", 1)
        elif cmd[:3] == ["kaggle", "datasets", "create"]:
            self.dataset_exists = True
        elif cmd[:2] == ["uv", "build"]:
            folder = Path(cmd[cmd.index("--out-dir") + 1])
            (folder / "premove_ml-0.0.0-py3-none-any.whl").write_bytes(b"wheel")
        return subprocess.CompletedProcess(cmd, code, out, "")


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def setup(data: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeShell]:
    (data / "puzzles").mkdir(parents=True)
    (data / "puzzles" / "puzzles.parquet").write_bytes(b"parquet")
    (data / "puzzles" / "manifest.json").write_text(json.dumps({"sha256": "abc123"}), "utf-8")
    monkeypatch.setattr(kaggle_run, "DATA_DIR", data)
    monkeypatch.setattr(kaggle_run, "_code_state", lambda: ("c0ffee", False))
    monkeypatch.setattr("time.sleep", lambda _: None)

    def make(**kw: Any) -> FakeShell:
        shell = FakeShell(**kw)
        monkeypatch.setattr(kaggle_run, "_shell", shell)
        return shell

    return make


def test_kernel_metadata_is_a_private_cpu_script_with_both_datasets() -> None:
    meta = kernel_metadata(USER)
    assert meta["id"] == f"{USER}/{KERNEL}"
    assert meta["kernel_type"] == "script"
    assert meta["code_file"] == "kernel.py"
    assert meta["is_private"] is True
    assert meta["enable_gpu"] is False
    assert meta["enable_internet"] is True
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/{PUZZLE_DATASET}"]


def test_push_builds_the_wheel_uploads_it_and_pushes_the_kernel(
    data: Path,
    setup: Callable[..., FakeShell],
) -> None:
    shell = setup()
    assert main(["push", "--user", USER]) == 0
    names = [" ".join(c[:3]) for c in shell.calls]
    assert names.index("uv build --package") < names.index("kaggle datasets version")
    assert names[-1] == "kaggle kernels push"
    stage = data / "kaggle"
    job = json.loads((stage / "code" / "job.json").read_text("utf-8"))
    assert job["commit"] == "c0ffee"
    assert job["sha256"] == "abc123"
    assert job["wheel"] == "premove_ml-0.0.0-py3-none-any.whl"
    assert job["workers"] == 4
    assert job["args"] == []
    assert not any("mlflow" in r for r in job["requirements"])
    assert any(r.startswith("chess") for r in job["requirements"])
    meta = json.loads((stage / "kernel" / "kernel-metadata.json").read_text("utf-8"))
    assert meta == kernel_metadata(USER)
    assert (stage / "kernel" / "kernel.py").exists()


def test_push_creates_the_code_dataset_the_first_time(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    shell = setup(dataset_exists=False)
    main(["push", "--user", USER, "--limit", "200"])
    assert ["kaggle", "datasets", "create"] == shell.calls[3][:3]
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["args"] == ["--limit", "200"]


def test_push_refuses_uncommitted_code(
    setup: Callable[..., FakeShell], monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = setup()
    monkeypatch.setattr(kaggle_run, "_code_state", lambda: ("c0ffee", True))
    assert main(["push", "--user", USER]) == 1
    assert not any(c[0] == "uv" for c in shell.calls)


def test_old_kaggle_cli_stops_before_any_upload(setup: Callable[..., FakeShell]) -> None:
    shell = setup(version="Kaggle API 1.7.4")
    assert main(["push", "--user", USER]) == 1
    assert shell.calls == [["kaggle", "--version"]]


def test_missing_kaggle_cli_stops(
    setup: Callable[..., FakeShell], monkeypatch: pytest.MonkeyPatch
) -> None:
    setup()

    def missing(cmd: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(kaggle_run, "_shell", missing)
    assert main(["status", "--user", USER]) == 1


def test_data_stages_the_puzzle_file_and_creates_the_dataset(
    data: Path,
    setup: Callable[..., FakeShell],
) -> None:
    shell = setup(dataset_exists=False)
    assert main(["data", "--user", USER]) == 0
    folder = data / "kaggle" / PUZZLE_DATASET
    assert sorted(p.name for p in folder.iterdir()) == [
        "dataset-metadata.json",
        "manifest.json",
        "puzzles.parquet",
    ]
    meta = json.loads((folder / "dataset-metadata.json").read_text("utf-8"))
    assert meta["id"] == f"{USER}/{PUZZLE_DATASET}"
    assert ["kaggle", "datasets", "create"] in [c[:3] for c in shell.calls]


def test_fetch_places_new_shards_and_keeps_existing_ones(
    data: Path, setup: Callable[..., FakeShell], monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = setup()
    target = data / "features" / "theme-v1" / "train"
    target.mkdir(parents=True)
    (target / "shard-0000.parquet").write_bytes(b"local")

    def output(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["kaggle", "kernels", "output"]:
            got = Path(cmd[cmd.index("-p") + 1]) / "features" / "theme-v1" / "train"
            got.mkdir(parents=True)
            (got / "shard-0000.parquet").write_bytes(b"remote")
            (got / "shard-0001.parquet").write_bytes(b"remote")
        return shell(cmd, **kw)

    monkeypatch.setattr(kaggle_run, "_shell", output)
    assert main(["fetch", "--user", USER]) == 0
    assert (target / "shard-0000.parquet").read_bytes() == b"local"
    assert (target / "shard-0001.parquet").read_bytes() == b"remote"
