import csv
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from premove_ml.audit_ui import Audit, AuditError, board_svg, fen_of, serve
from premove_ml.coach_eval import read_audit

URL = "https://lichess.org/analysis/6rk/6p1/p6p/P1Q2p2/8/2B1P2P/2q3PK/8_w_-_-_1_45"
CLAIM_FIELDS = ["audit_id", "position", "analysis_url", "move", "sentence", "claim", "your_verdict"]
ANSWER_FIELDS = ["answer_id", "arm", "analysis_url", "move", "sentences", "claims", "missed_claims"]


def write(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    claim = {"position": "5", "analysis_url": URL, "move": "Bxg7+", "claim": "{}"}
    write(
        tmp_path / "audit-claims.csv",
        CLAIM_FIELDS,
        [
            claim | {"audit_id": "1", "sentence": "Bxg7+ takes a pawn.", "your_verdict": ""},
            claim | {"audit_id": "2", "sentence": "It wins.", "your_verdict": ""},
        ],
    )
    write(
        tmp_path / "audit-completeness.csv",
        ANSWER_FIELDS,
        [
            {
                "answer_id": "1",
                "arm": "raw",
                "analysis_url": URL,
                "move": "Bxg7+",
                "sentences": "1: It wins.",
                "claims": "{}",
                "missed_claims": "",
            }
        ],
    )
    key = [{"audit_id": 1, "verdict": "correct"}, {"audit_id": 2, "verdict": "incorrect"}]
    (tmp_path / "audit-key.json").write_text(json.dumps(key), "utf-8")
    return tmp_path


def test_fen_of_reads_the_analysis_url() -> None:
    assert fen_of(URL) == "6rk/6p1/p6p/P1Q2p2/8/2B1P2P/2q3PK/8 w - - 1 45"


def test_board_draws_the_move_and_survives_a_bad_one() -> None:
    assert "arrow" in board_svg(URL, "Bxg7+")
    assert "arrow" not in board_svg(URL, "Nf3")


def test_items_list_claims_then_answers(folder: Path) -> None:
    items = Audit(folder).items()
    assert [i["key"] for i in items] == ["claim-1", "claim-2", "answer-1"]
    assert items[0]["sentence"] == "Bxg7+ takes a pawn." and items[0]["value"] == ""
    assert items[2]["kind"] == "answer" and "<svg" in items[2]["board"]


def test_answers_go_to_the_csv_files_that_audit_score_reads(folder: Path) -> None:
    audit = Audit(folder)
    audit.save("claim-1", "Correct")
    audit.save("claim-2", "correct", note="It loses the queen.")
    audit.save("answer-1", "2")
    claims = rows(folder / "audit-claims.csv")
    assert [r["your_verdict"] for r in claims] == ["correct", "correct"]
    assert claims[0]["sentence"] == "Bxg7+ takes a pawn."
    assert list(claims[0]) == CLAIM_FIELDS
    assert read_audit(folder) == {
        "claims_marked": 2,
        "agreement": 0.5,
        "answers_checked": 1,
        "missed": {"raw": 2},
    }
    assert Audit(folder).items()[1]["note"] == "It loses the queen."


def test_an_empty_note_removes_the_old_one(folder: Path) -> None:
    audit = Audit(folder)
    audit.save("claim-1", "correct", note="first")
    audit.save("claim-1", "incorrect", note="")
    assert json.loads((folder / "audit-notes.json").read_text("utf-8")) == {}


@pytest.mark.parametrize(
    ("key", "value"),
    [("claim-1", "maybe"), ("answer-1", "-1"), ("answer-1", "two"), ("claim-9", "correct")],
)
def test_bad_answers_are_refused(folder: Path, key: str, value: str) -> None:
    with pytest.raises(AuditError):
        Audit(folder).save(key, value)


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(AuditError, match="coach_eval audit"):
        Audit(tmp_path)


@pytest.fixture
def base(folder: Path) -> Iterator[str]:
    server = serve(folder, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def post(url: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read())


def test_the_server_shows_the_page_and_saves_answers(base: str, folder: Path) -> None:
    with urllib.request.urlopen(base + "/") as res:
        assert "Coach eval audit" in res.read().decode()
    with urllib.request.urlopen(base + "/api/items") as res:
        assert len(json.loads(res.read())) == 3
    assert post(base + "/api/answer", {"key": "claim-2", "value": "incorrect"}) == (
        200,
        {"ok": True},
    )
    assert rows(folder / "audit-claims.csv")[1]["your_verdict"] == "incorrect"
    code, body = post(base + "/api/answer", {"key": "claim-2", "value": "unsure"})
    assert code == 400 and "correct or incorrect" in body["error"]


def test_items_carry_optional_wording(folder: Path) -> None:
    assert Audit(folder).items()[0]["labels"] == {}
    (folder / "audit-labels.json").write_text(json.dumps({"claim": "Finding"}), "utf-8")
    assert Audit(folder).items()[0]["labels"] == {"claim": "Finding"}


def test_a_hidden_label_shows_only_after_the_answer(folder: Path) -> None:
    (folder / "audit-hidden.json").write_text(json.dumps({"claim-1": "Claude: correct"}), "utf-8")
    audit = Audit(folder)
    assert audit.items()[0]["reveal"] == ""
    assert audit.save("claim-1", "incorrect") == "Claude: correct"
    assert audit.items()[0]["reveal"] == "Claude: correct"
    assert audit.save("claim-2", "correct") == ""


def test_a_pair_row_shows_a_second_board_and_its_own_answers(tmp_path: Path) -> None:
    fields = ["audit_id", "kind", "move", "analysis_url", "analysis_url_b", "sentence", "claim"]
    row = {"audit_id": "1", "kind": "hole", "move": "", "analysis_url": URL, "sentence": "s"}
    write(
        tmp_path / "audit-claims.csv",
        [*fields, "your_verdict"],
        [row | {"analysis_url_b": URL, "claim": "c", "your_verdict": ""}],
    )
    write(tmp_path / "audit-completeness.csv", ["answer_id"], [])
    labels = {"verdicts": ["1", "2", "unclear"]}
    (tmp_path / "audit-labels.json").write_text(json.dumps(labels), "utf-8")
    audit = Audit(tmp_path)
    item = audit.items()[0]
    assert "<svg" in item["board_b"] and item["url_b"] == URL
    with pytest.raises(AuditError, match="1 or 2 or unclear"):
        audit.save("claim-1", "correct")
    audit.save("claim-1", "Unclear")
    assert rows(tmp_path / "audit-claims.csv")[0]["your_verdict"] == "unclear"


def test_a_plain_row_has_no_second_board(folder: Path) -> None:
    assert "board_b" not in Audit(folder).items()[0]


@pytest.fixture
def locked(folder: Path) -> Iterator[str]:
    server = serve(folder, 0, token="s3cret")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def status(url: str, cookie: str = "") -> int:
    request = urllib.request.Request(url, headers={"Cookie": cookie} if cookie else {})
    try:
        with urllib.request.urlopen(request) as res:
            return int(res.status)
    except urllib.error.HTTPError as err:
        return int(err.code)


def test_a_token_locks_every_path_without_the_cookie(locked: str) -> None:
    assert status(locked + "/") == 403
    assert status(locked + "/api/items") == 403
    assert status(locked + "/?k=wrong") == 403
    assert post(locked + "/api/answer", {"key": "claim-2", "value": "correct"})[0] == 403


def test_the_token_link_sets_a_cookie_that_opens_the_api(locked: str) -> None:
    with urllib.request.urlopen(locked + "/?k=s3cret") as res:
        cookie = res.headers["Set-Cookie"].split(";")[0]
        assert "HttpOnly" in res.headers["Set-Cookie"]
    assert cookie == "audit=s3cret"
    assert status(locked + "/api/items", cookie) == 200
    assert status(locked + "/", cookie) == 200
