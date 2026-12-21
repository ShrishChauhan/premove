import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from premove_ml import dump_extract, kaggle_run
from premove_ml.kaggle_run import CODE_DATASET, KERNEL, PUZZLE_DATASET, kernel_metadata, main

POSITIONS = f"positions-{dump_extract.POSITIONS_VERSION}"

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
            package = cmd[cmd.index("--package") + 1].replace("-", "_")
            (folder / f"{package}-0.0.0-py3-none-any.whl").write_bytes(b"wheel")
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
    assert job["wheels"] == [
        "premove_chess-0.0.0-py3-none-any.whl",
        "premove_ml-0.0.0-py3-none-any.whl",
    ]
    assert job["workers"] == 4
    assert job["args"] == []
    assert not any("mlflow" in r for r in job["requirements"])
    assert any(r.startswith("chess") for r in job["requirements"])
    assert not any(r.startswith("premove") for r in job["requirements"])
    meta = json.loads((stage / "kernel" / "kernel-metadata.json").read_text("utf-8"))
    assert meta == kernel_metadata(USER)
    assert (stage / "kernel" / "kernel.py").exists()


def test_push_creates_the_code_dataset_the_first_time(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    shell = setup(dataset_exists=False)
    main(["push", "--user", USER, "--limit", "200"])
    assert ["kaggle", "datasets", "create"] in [c[:3] for c in shell.calls]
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


# The dump job


def test_dump_kernel_metadata_attaches_only_the_code_dataset() -> None:
    meta = kernel_metadata(USER, "dump")
    assert meta["id"] == f"{USER}/premove-dump-extract"
    assert meta["is_private"] is True
    assert meta["enable_gpu"] is False
    assert meta["enable_internet"] is True
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}"]


def test_theme_job_json_names_its_module_and_input(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--user", USER]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.theme_features"
    assert job["inputs"] == {"--puzzles": "puzzles.parquet"}
    assert job["out"] == "features"


def test_push_dump_writes_its_job_json(data: Path, setup: Callable[..., FakeShell]) -> None:
    shell = setup()
    argv = ["push", "--job", "dump", "--user", USER, "--limit", "200000", "--shard-games", "50000"]
    assert main(argv) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.dump_extract"
    assert job["inputs"] == {}
    assert job["out"] == "dumps"
    assert job["workers"] == 3
    assert "sha256" not in job
    assert job["args"] == [
        "--month",
        "2026-10",
        "--stop-after-s",
        "39600",
        "--limit-games",
        "200000",
        "--shard-games",
        "50000",
    ]
    meta = json.loads((data / "kaggle" / "kernel" / "kernel-metadata.json").read_text("utf-8"))
    assert meta == kernel_metadata(USER, "dump")
    assert shell.calls[-1][:3] == ["kaggle", "kernels", "push"]


def test_shard_games_is_for_the_dump_job_only(setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--user", USER, "--shard-games", "5"]) == 1


EARLY = {"stopped_early": True, "shards_done": 1, "shards_estimate": 31}


def test_fetch_dump_places_shards_and_reports_an_early_stop(
    data: Path,
    setup: Callable[..., FakeShell],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    shell = setup()
    target = data / "dumps" / POSITIONS / "2026-10"
    target.mkdir(parents=True)
    (target / "shard-0000.parquet").write_bytes(b"local")

    def output(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["kaggle", "kernels", "output"]:
            got = Path(cmd[cmd.index("-p") + 1]) / "dumps" / POSITIONS / "2026-10"
            got.mkdir(parents=True)
            (got / "shard-0000.parquet").write_bytes(b"remote")
            (got / "shard-0001.parquet").write_bytes(b"remote")
            (got / "progress.json").write_text(json.dumps(EARLY), "utf-8")
        return shell(cmd, **kw)

    monkeypatch.setattr(kaggle_run, "_shell", output)
    assert main(["fetch", "--job", "dump", "--user", USER]) == 0
    assert (target / "shard-0000.parquet").read_bytes() == b"local"
    assert (target / "shard-0001.parquet").read_bytes() == b"remote"
    assert "stopped early, 1 of about 31 shards" in capsys.readouterr().out
    assert any(
        c[:3] == ["kaggle", "kernels", "output"] and c[3].endswith("dump-extract")
        for c in shell.calls
    )


def test_status_of_a_finished_dump_reports_an_early_stop(
    setup: Callable[..., FakeShell],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    shell = setup()

    def answer(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        if cmd[:3] == ["kaggle", "kernels", "status"]:
            shell.calls.append(cmd)
            out = f'{USER}/premove-dump-extract has status "KernelWorkerStatus.COMPLETE"'
            return subprocess.CompletedProcess(cmd, 0, out, "")
        if cmd[:3] == ["kaggle", "kernels", "output"]:
            assert "--file-pattern" in cmd
            got = Path(cmd[cmd.index("-p") + 1]) / "dumps" / POSITIONS / "2026-10"
            got.mkdir(parents=True)
            (got / "progress.json").write_text(json.dumps(EARLY), "utf-8")
        return shell(cmd, **kw)

    monkeypatch.setattr(kaggle_run, "_shell", answer)
    assert main(["status", "--job", "dump", "--user", USER]) == 0
    assert "stopped early, 1 of about 31 shards" in capsys.readouterr().out


def test_status_of_a_running_job_downloads_nothing(
    setup: Callable[..., FakeShell], monkeypatch: pytest.MonkeyPatch
) -> None:
    shell = setup()
    assert main(["status", "--job", "dump", "--user", USER]) == 0
    assert not any(c[:3] == ["kaggle", "kernels", "output"] for c in shell.calls)


def test_push_dump_for_another_month_uses_its_own_kernel(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "dump", "--month", "2026-11", "--user", USER]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["args"][:2] == ["--month", "2026-11"]
    meta = json.loads((data / "kaggle" / "kernel" / "kernel-metadata.json").read_text("utf-8"))
    assert meta["id"] == f"{USER}/premove-dump-extract-2026-11"
    assert meta["title"] == "premove-dump-extract-2026-11"


def test_the_default_month_keeps_the_first_kernel(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "dump", "--user", USER]) == 0
    meta = json.loads((data / "kaggle" / "kernel" / "kernel-metadata.json").read_text("utf-8"))
    assert meta["id"] == f"{USER}/premove-dump-extract"


@pytest.mark.parametrize("command", ["status", "fetch"])
def test_status_and_fetch_follow_the_month(setup: Callable[..., FakeShell], command: str) -> None:
    shell = setup()
    assert main([command, "--job", "dump", "--month", "2026-11", "--user", USER]) == 0
    kaggle = [c for c in shell.calls if c[:2] == ["kaggle", "kernels"]]
    assert kaggle and all(f"{USER}/premove-dump-extract-2026-11" in c for c in kaggle)


def test_month_is_for_the_dump_job_only(setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--user", USER, "--month", "2026-11"]) == 1


# The human-optimal job (H4)


def test_push_human_writes_maia_and_stockfish_installs(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "human", "--user", USER, "--limit", "5"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.human_optimal"
    assert job["inputs"] == {"--mistakes": "h4-mistakes.parquet"}
    assert job["no_deps"] == ["maia2==0.11.0"]
    assert job["apt"] == ["stockfish"]
    assert "einops" in job["requirements"]
    assert job["args"] == ["--engine", "/usr/games/stockfish", "--limit", "5"]
    meta = kernel_metadata(USER, "human")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-human-optimal-v1"]


def test_theme_job_json_has_no_extra_installs(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--user", USER]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert "no_deps" not in job and "apt" not in job


def test_data_human_stages_the_three_input_files(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["data", "--job", "human", "--user", USER]) == 1
    inputs = data / "human" / "inputs-v1"
    inputs.mkdir(parents=True)
    for name in ("h4-mistakes.parquet", "h4-puzzles.parquet", "h4-attempts.parquet"):
        (inputs / name).write_bytes(b"parquet")
    assert main(["data", "--job", "human", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-human-optimal-v1"
    assert sorted(p.name for p in folder.iterdir()) == [
        "dataset-metadata.json",
        "h4-attempts.parquet",
        "h4-mistakes.parquet",
        "h4-puzzles.parquet",
    ]


# The eval traces job (H5)


def test_push_traces_builds_stockfish_under_tmp(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "traces", "--user", USER, "--limit", "20"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.eval_traces"
    assert job["inputs"] == {"--positions": "h5-positions.parquet"}
    assert job["apt"] == ["stockfish"]
    assert job["args"] == [
        "--engine", "/usr/games/stockfish", "--build-dir", "/tmp/sf", "--limit", "20"
    ]  # fmt: skip
    meta = kernel_metadata(USER, "traces")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-eval-traces-v1"]


def test_data_traces_stages_the_input_file(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["data", "--job", "traces", "--user", USER]) == 1
    inputs = data / "traces" / "inputs-v1"
    inputs.mkdir(parents=True)
    (inputs / "h5-positions.parquet").write_bytes(b"parquet")
    assert main(["data", "--job", "traces", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-eval-traces-v1"
    assert sorted(p.name for p in folder.iterdir()) == [
        "dataset-metadata.json",
        "h5-positions.parquet",
    ]


def test_data_refuses_the_dump_job(setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["data", "--job", "dump", "--user", USER]) == 1


# The Maia-2 ONNX job (H3)


def test_push_maia_reuses_the_h4_dataset(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--job", "maia", "--user", USER, "--limit", "200"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.maia_onnx"
    assert job["inputs"] == {"--mistakes": "h4-mistakes.parquet"}
    assert job["no_deps"] == ["maia2==0.11.0"]
    assert "apt" not in job
    assert "onnxscript" in job["requirements"]
    assert job["args"] == ["--limit", "200"]
    meta = kernel_metadata(USER, "maia")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-human-optimal-v1"]


# The sibling embeddings job (H6)


def test_push_siblings_installs_maia_and_the_chesslm_loader(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "siblings", "--user", USER, "--limit", "500"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.sibling_embeddings"
    assert job["inputs"] == {"--puzzles": "h6-puzzles.parquet"}
    assert job["no_deps"] == ["maia2==0.11.0"]
    assert {"huggingface_hub", "safetensors"} <= set(job["requirements"])
    assert job["args"] == ["--limit", "500"]
    meta = kernel_metadata(USER, "siblings")
    assert meta["dataset_sources"] == [
        f"{USER}/{CODE_DATASET}",
        f"{USER}/premove-sibling-embeddings-v2",
    ]


def test_data_siblings_stages_the_input_file(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["data", "--job", "siblings", "--user", USER]) == 1
    inputs = data / "siblings" / "inputs-v2"
    inputs.mkdir(parents=True)
    (inputs / "h6-puzzles.parquet").write_bytes(b"parquet")
    assert main(["data", "--job", "siblings", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-sibling-embeddings-v2"
    assert sorted(p.name for p in folder.iterdir()) == [
        "dataset-metadata.json",
        "h6-puzzles.parquet",
    ]


# The concept rows job (c11)


def test_push_concept_installs_stockfish(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--job", "concept", "--user", USER, "--limit", "50"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.concept_rows"
    assert job["inputs"] == {"--positions": "c11-positions.parquet"}
    assert job["apt"] == ["stockfish"]
    assert job["args"] == ["--engine", "/usr/games/stockfish", "--limit", "50"]
    meta = kernel_metadata(USER, "concept")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-concept-rows-v1"]


def test_data_concept_stages_the_input_file(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    inputs = data / "concept" / "inputs-v1"
    inputs.mkdir(parents=True)
    (inputs / "c11-positions.parquet").write_bytes(b"parquet")
    assert main(["data", "--job", "concept", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-concept-rows-v1"
    assert sorted(p.name for p in folder.iterdir()) == [
        "c11-positions.parquet",
        "dataset-metadata.json",
    ]


# The concept EBM job (c11)


def test_push_ebm_installs_interpret(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--job", "ebm", "--user", USER, "--limit", "500"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.concept_ebm"
    assert job["inputs"] == {"--rows": "rows.parquet"}
    assert "interpret-core==0.7.8" in job["requirements"]
    meta = kernel_metadata(USER, "ebm")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-concept-ebm-v1"]


def test_data_ebm_stages_the_fetched_rows(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    rows = data / "concept" / "concept-rows-v1"
    rows.mkdir(parents=True)
    (rows / "rows.parquet").write_bytes(b"parquet")
    assert main(["data", "--job", "ebm", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-concept-ebm-v1"
    assert sorted(p.name for p in folder.iterdir()) == ["dataset-metadata.json", "rows.parquet"]


# The slide EBM job (c11 round 2)


def test_push_slides_fits_on_both_window_files(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    assert main(["push", "--job", "slides", "--user", USER]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.slide_names"
    assert job["inputs"] == {"--train": "train-200000.parquet", "--test": "test-40000.parquet"}
    assert job["args"] == ["--fit"]
    assert "interpret-core==0.7.8" in job["requirements"]


# The play-it-out job (c9 shape E)


def test_push_playout_installs_maia_and_stockfish(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "playout", "--user", USER, "--limit", "2"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.playout_audit"
    assert job["inputs"] == {"--starts": "c9e-starts.json"}
    assert job["no_deps"] == ["maia2==0.11.0"]
    assert job["apt"] == ["stockfish"]
    assert job["args"] == ["--engine", "/usr/games/stockfish", "--limit", "2"]
    meta = kernel_metadata(USER, "playout")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-play-it-out-v1"]


def test_data_playout_stages_the_starts(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    inputs = data / "playout" / "inputs-v1"
    inputs.mkdir(parents=True)
    (inputs / "c9e-starts.json").write_text("[]")
    assert main(["data", "--job", "playout", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-play-it-out-v1"
    assert sorted(p.name for p in folder.iterdir()) == ["c9e-starts.json", "dataset-metadata.json"]


# The plan views job (c20)


def test_push_plans_runs_stockfish_on_four_cores(
    data: Path, setup: Callable[..., FakeShell]
) -> None:
    setup()
    assert main(["push", "--job", "plans", "--user", USER, "--limit", "20"]) == 0
    job = json.loads((data / "kaggle" / "code" / "job.json").read_text("utf-8"))
    assert job["module"] == "premove_ml.plan_views"
    assert job["inputs"] == {"--rows": "c20-pool-steps.jsonl"}
    assert job["workers"] == 4
    assert job["apt"] == ["stockfish"]
    assert job["args"] == ["--engine", "/usr/games/stockfish", "--limit", "20"]
    meta = kernel_metadata(USER, "plans")
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}", f"{USER}/premove-plan-views-v1"]


def test_data_plans_stages_the_pool_rows(data: Path, setup: Callable[..., FakeShell]) -> None:
    setup()
    inputs = data / "plan-views" / "inputs-v1"
    inputs.mkdir(parents=True)
    (inputs / "c20-pool-steps.jsonl").write_text("")
    assert main(["data", "--job", "plans", "--user", USER]) == 0
    folder = data / "kaggle" / "premove-plan-views-v1"
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["c20-pool-steps.jsonl", "dataset-metadata.json"]


def test_push_players_attaches_both_dump_kernels() -> None:
    meta = kernel_metadata(USER, "players")
    assert meta["kernel_sources"] == [
        f"{USER}/premove-dump-extract",
        f"{USER}/premove-dump-extract-2026-11",
    ]
    assert meta["dataset_sources"] == [f"{USER}/{CODE_DATASET}"]
    assert kernel_metadata(USER)["kernel_sources"] == []


def test_player_types_jobs_read_the_player_games_kernel() -> None:
    for job in ("types", "placing"):
        assert kernel_metadata(USER, job)["kernel_sources"] == [f"{USER}/premove-player-games"]
        assert kaggle_run.JOBS[job].inputs == {"--games": "player-games.parquet"}
