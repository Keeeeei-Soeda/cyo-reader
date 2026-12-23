"""手元だけで動く CYO 閲覧画面。127.0.0.1 にだけ待ち受ける。"""

from __future__ import annotations

import csv
import io
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

from cyo_reader.masters import load_default_yakuhin
from cyo_reader.parser import parse_read_result
from cyo_reader.reader import read_cyo_bytes
from cyo_reader.viewer_data import build_view

ROOT = Path(__file__).resolve().parents[2]
STATIC = Path(__file__).resolve().parent / "viewer" / "index.html"
MAX_UPLOAD = 50 * 1024 * 1024


def load_dotenv(path: Optional[Path] = None) -> None:
    env = path or (ROOT / ".env")
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def ensure_secret() -> str:
    load_dotenv()
    secret = os.environ.get("CYO_PATIENT_KEY_SECRET", "").strip()
    if secret:
        return secret
    secret = secrets.token_hex(32)
    env = ROOT / ".env"
    existing = env.read_text(encoding="utf-8") if env.exists() else ""
    prefix = "" if not existing or existing.endswith("\n") else "\n"
    env.write_text(f"{existing}{prefix}CYO_PATIENT_KEY_SECRET={secret}\n", encoding="utf-8")
    os.environ["CYO_PATIENT_KEY_SECRET"] = secret
    return secret


class ViewerState:
    def __init__(self) -> None:
        self.secret = ensure_secret()
        self.yakuhin, _ = load_default_yakuhin()
        self.view: Optional[dict] = None

    def load(self, data: bytes, name: str) -> dict:
        read = read_cyo_bytes(data, source_name=name)
        if not read.lines:
            raise ValueError("CYO として読める行がありません")
        if read.lines[0].record_id != "YK":
            raise ValueError("先頭が薬局情報レコード（YK）ではありません")
        doc = parse_read_result(read)
        self.view = build_view(doc, secret=self.secret, yakuhin=self.yakuhin)
        return self.view


def rows_csv(view: dict) -> bytes:
    columns = [
        ("patient_key", "患者キー"),
        ("sex", "性別"),
        ("birth_month", "生年月"),
        ("claim_month", "調剤年月"),
        ("rx_date", "処方年月日"),
        ("disp_date", "調剤年月日"),
        ("clinic_code", "処方元コード"),
        ("clinic", "処方元名"),
        ("rx_no", "処方番号"),
        ("form_code", "剤形コード"),
        ("form", "剤形名"),
        ("usage_code", "用法コード"),
        ("usage", "用法名"),
        ("quantity", "調剤数量"),
        ("drug_code", "医薬品コード"),
        ("drug", "医薬品名"),
        ("amount", "使用量"),
        ("public_expense", "公費の有無"),
        ("line", "行番号"),
    ]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([label for _, label in columns] + ["元のファイル名"])
    for row in view.get("rows") or []:
        values = []
        for key, _ in columns:
            value = row.get(key, "")
            if key == "public_expense":
                value = "1" if value else "0"
            values.append(value)
        values.append(view.get("source_name", ""))
        writer.writerow(values)
    return buf.getvalue().encode("utf-8-sig")


def make_handler(state: ViewerState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:  # 内容をログに出さない
            return

        def _send(self, status: int, body: bytes, content_type: str, extra: Optional[dict] = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: dict) -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, STATIC.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/view":
                if state.view is None:
                    self._json(200, {"empty": True})
                else:
                    self._json(200, state.view)
            elif path == "/api/csv":
                if state.view is None:
                    self._json(404, {"error": "まだファイルを読み込んでいません"})
                else:
                    self._send(
                        200,
                        rows_csv(state.view),
                        "text/csv; charset=utf-8",
                        {"Content-Disposition": 'attachment; filename="cyo_dispensing.csv"'},
                    )
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if path != "/api/upload":
                self._json(404, {"error": "not found"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_UPLOAD:
                self._json(400, {"error": "ファイルサイズが不正です"})
                return
            data = self.rfile.read(length)
            name = unquote(self.headers.get("X-File-Name") or "RECEIPTY.CYO")
            try:
                view = state.load(data, Path(name).name)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, view)

    return Handler


def serve(initial: Optional[Path] = None, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    state = ViewerState()
    if initial is not None:
        state.load(initial.read_bytes(), initial.name)
    return ThreadingHTTPServer((host, port), make_handler(state))
