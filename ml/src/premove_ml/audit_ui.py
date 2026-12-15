r"""Local page for a coach eval hand audit: one item at a time, saved to the audit CSV files.

Run from the repo root, then open the printed address in a browser:

    uv run --package premove-ml python -m premove_ml.audit_ui \
        --dir ml/data/coach-eval/audit-v2-test-pairs-v2

The page shows the position with the move as an arrow, then the claim (mark it correct or
incorrect) or the whole answer (count the claims it missed). Each answer is written to
`audit-claims.csv` or `audit-completeness.csv` at once, so `coach_eval audit-score` reads it
as before. Notes go to `audit-notes.json`. The server listens on 127.0.0.1 only.
"""

import argparse
import csv
import hmac
import json
import os
import secrets
import socket
import sys
import threading
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import chess
import chess.svg

CLAIMS = "audit-claims.csv"
ANSWERS = "audit-completeness.csv"
NOTES = "audit-notes.json"
LABELS = "audit-labels.json"
"""Optional page wording, so other audits (G5d concepts) reuse this page. `verdicts` may list
the claim answers (G5h pairs: 1, 2 or unclear). A claim row with `analysis_url_b` shows a
second board."""
HIDDEN = "audit-hidden.json"
"""Optional rater labels by item key. The page shows one only after the item is answered."""
VERDICTS = ("correct", "incorrect")
MAX_BODY = 64_000


class AuditError(Exception):
    """A bad answer or a missing file. The message says which."""


def fen_of(analysis_url: str) -> str:
    """The FEN in a lichess.org/analysis URL, where `_` stands for a space."""
    return unquote(urlparse(analysis_url).path.removeprefix("/analysis/")).replace("_", " ")


def board_svg(analysis_url: str, san: str) -> str:
    """The position from White's side of the mover, with the move drawn as an arrow."""
    board = chess.Board(fen_of(analysis_url))
    arrows = []
    try:
        move = board.parse_san(san)
        arrows = [chess.svg.Arrow(move.from_square, move.to_square)]
    except ValueError:
        pass  # Show the board without an arrow. The move text still shows.
    return chess.svg.board(board, arrows=arrows, orientation=board.turn, size=360)


def _read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.exists():
        raise AuditError(f"{path} is missing. Run coach_eval audit first.")
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def _write(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


class Audit:
    """The audit folder: items to show, and answers written back to the CSV files."""

    def __init__(self, folder: Path) -> None:
        """Open the folder. Raises AuditError when a CSV file is missing."""
        self.folder = folder
        self.lock = threading.Lock()
        _read(folder / CLAIMS)
        _read(folder / ANSWERS)

    def _notes(self) -> dict[str, str]:
        path = self.folder / NOTES
        return dict(json.loads(path.read_text("utf-8"))) if path.exists() else {}

    def _labels(self) -> dict[str, Any]:
        path = self.folder / LABELS
        return dict(json.loads(path.read_text("utf-8"))) if path.exists() else {}

    def _hidden(self) -> dict[str, str]:
        path = self.folder / HIDDEN
        return dict(json.loads(path.read_text("utf-8"))) if path.exists() else {}

    def items(self) -> list[dict[str, Any]]:
        """Claims first, then answers, each with its board and the saved answer."""
        notes = self._notes()
        labels = self._labels()
        hidden = self._hidden()
        out = []
        for row in _read(self.folder / CLAIMS)[1]:
            key = f"claim-{row['audit_id']}"
            out.append(
                {
                    "key": key,
                    "kind": "claim",
                    "move": row["move"],
                    "url": row["analysis_url"],
                    "board": board_svg(row["analysis_url"], row["move"]),
                    "sentence": row["sentence"],
                    "claim": row["claim"],
                    "value": row["your_verdict"],
                    "note": notes.get(key, ""),
                    "labels": labels,
                    "reveal": hidden.get(key, "") if row["your_verdict"] else "",
                }
            )
            if row.get("analysis_url_b"):
                out[-1] |= {
                    "url_b": row["analysis_url_b"],
                    "board_b": board_svg(row["analysis_url_b"], ""),
                }
        for row in _read(self.folder / ANSWERS)[1]:
            key = f"answer-{row['answer_id']}"
            out.append(
                {
                    "key": key,
                    "kind": "answer",
                    "move": row["move"],
                    "url": row["analysis_url"],
                    "board": board_svg(row["analysis_url"], row["move"]),
                    "sentence": row["sentences"],
                    "claim": row["claims"],
                    "value": row["missed_claims"],
                    "note": notes.get(key, ""),
                    "labels": labels,
                }
            )
        return out

    def save(self, key: str, value: str, note: str = "") -> str:
        """Write one answer. A claim takes correct or incorrect, an answer a count from 0.

        Returns the hidden label for the item, or an empty string.
        """
        kind, _, item_id = key.partition("-")
        value = value.strip().lower()
        if kind == "claim":
            file, id_field, field = CLAIMS, "audit_id", "your_verdict"
            allowed = [str(v) for v in self._labels().get("verdicts", VERDICTS)]
            if value not in allowed:
                raise AuditError(f"A claim takes {' or '.join(allowed)}.")
        elif kind == "answer":
            file, id_field, field = ANSWERS, "answer_id", "missed_claims"
            if not value.isdigit():
                raise AuditError("Missed claims take a whole number from 0.")
        else:
            raise AuditError(f"Unknown item {key}.")
        with self.lock:
            fields, rows = _read(self.folder / file)
            match = [r for r in rows if r[id_field] == item_id]
            if not match:
                raise AuditError(f"Unknown item {key}.")
            match[0][field] = value
            _write(self.folder / file, fields, rows)
            notes = self._notes()
            if note.strip():
                notes[key] = note.strip()
            else:
                notes.pop(key, None)
            tmp = self.folder / (NOTES + ".tmp")
            tmp.write_text(json.dumps(notes, indent=2) + "\n", "utf-8")
            os.replace(tmp, self.folder / NOTES)
        return self._hidden().get(key, "")


PAGE = (Path(__file__).with_name("audit_ui.html")).read_text("utf-8")


def make_handler(audit: Audit, token: str | None = None) -> type[BaseHTTPRequestHandler]:
    """A request handler bound to one audit folder."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass  # Keep the terminal quiet. The page shows errors.

        def _send(self, code: int, body: str, kind: str) -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code: int, data: Any) -> None:
            self._send(code, json.dumps(data), "application/json")

        def _allowed(self) -> bool:
            """True without a token, else only with the token cookie."""
            if token is None:
                return True
            for part in (self.headers.get("Cookie") or "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == "audit" and hmac.compare_digest(value, token):
                    return True
            return False

        def do_GET(self) -> None:
            if token is not None and self.path.startswith("/?k="):
                if not hmac.compare_digest(self.path[4:], token):
                    self._json(403, {"error": "Wrong link."})
                    return
                # The link's key becomes a cookie, so the page's own fetches carry it.
                data = PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Set-Cookie", f"audit={token}; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
                return
            if not self._allowed():
                self._json(403, {"error": "Open the link with its key."})
                return
            if self.path == "/":
                self._send(200, PAGE, "text/html")
            elif self.path == "/api/items":
                self._json(200, audit.items())
            else:
                self._json(404, {"error": "Not found."})

        def do_POST(self) -> None:
            if not self._allowed():
                self._json(403, {"error": "Open the link with its key."})
                return
            if self.path != "/api/answer":
                self._json(404, {"error": "Not found."})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._json(413, {"error": "Answer too long."})
                return
            try:
                body: Mapping[str, Any] = json.loads(self.rfile.read(length) or b"{}")
                reveal = audit.save(str(body["key"]), str(body["value"]), str(body.get("note", "")))
            except (AuditError, KeyError, ValueError) as err:
                self._json(400, {"error": str(err)})
                return
            self._json(200, {"ok": True, "reveal": reveal} if reveal else {"ok": True})

    return Handler


def serve(
    folder: Path, port: int, host: str = "127.0.0.1", token: str | None = None
) -> ThreadingHTTPServer:
    """Start the server. Port 0 picks a free port.

    A token locks every path. Only the link with the token, then its cookie, opens the page.
    """
    return ThreadingHTTPServer((host, port), make_handler(Audit(folder), token))


def lan_address() -> str:
    """This machine's address on the local network, for a phone on the same Wi-Fi."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))  # No packet is sent. This only picks the route.
        return str(probe.getsockname()[0])


def main(argv: list[str] | None = None) -> int:
    """Command line entry. See the module docstring."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dir", type=Path, required=True, help="audit folder from coach_eval audit"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--phone",
        action="store_true",
        help="listen on the local network behind a one-time key, for a phone on the same Wi-Fi",
    )
    args = parser.parse_args(argv)
    token = secrets.token_urlsafe(16) if args.phone else None
    try:
        server = serve(args.dir, args.port, "0.0.0.0" if args.phone else "127.0.0.1", token)
    except AuditError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    port = server.server_address[1]
    if token is None:
        print(f"Audit page: http://127.0.0.1:{port}/  (Ctrl+C stops it)")
    else:
        print(f"Phone link: http://{lan_address()}:{port}/?k={token}  (Ctrl+C stops it)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
