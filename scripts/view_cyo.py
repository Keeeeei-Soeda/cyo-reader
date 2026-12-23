#!/usr/bin/env python3
"""CYO 閲覧画面を手元で起動する。

例:
  python3 scripts/view_cyo.py
  python3 scripts/view_cyo.py ~/kutsuki-private/cyo_raw/RECEIPTY.CYO
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cyo_reader.viewer import serve  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="CYO 閲覧画面（手元専用）")
    ap.add_argument("cyo", nargs="?", type=Path, help="最初に読み込む CYO。省略時は画面から選ぶ")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    server = serve(args.cyo, port=args.port)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"CYO 閲覧画面: {url}")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
