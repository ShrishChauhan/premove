import json
from pathlib import Path

from premove.openapi_export import main


def test_export_writes_schema_with_healthz(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"

    main([str(out)])

    schema = json.loads(out.read_text(encoding="utf-8"))
    assert "/healthz" in schema["paths"]


def test_export_uses_lf_and_one_trailing_newline(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"

    main([str(out)])

    raw = out.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"}\n")
