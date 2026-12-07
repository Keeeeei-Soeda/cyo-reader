#!/usr/bin/env python3
"""読み取り結果の集計（件数・不明レコード・項目数不一致）。個人情報は出さない。"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cyo_reader.parser import parse_file  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cyo", type=Path, nargs="+")
    ap.add_argument("-o", "--output", type=Path, default=None)
    args = ap.parse_args()

    lines = ["# CYO 読み取りレポート", ""]
    for path in args.cyo:
        doc = parse_file(path)
        lines.append(f"## {path.name}")
        lines.append("")
        lines.append(f"- EOF: {'あり' if doc.had_eof else 'なし'}")
        lines.append(f"- レセプト数: {len(doc.receipts)}")
        lines.append("- レコード件数:")
        for k, v in sorted(doc.record_counts.items()):
            lines.append(f"  - {k}: {v}")
        unk = sum(1 for i in doc.issues if i.kind == "unknown_record")
        fc = sum(1 for i in doc.issues if i.kind == "field_count")
        lines.append(f"- 不明レコード: {unk} 件")
        lines.append(f"- 項目数不一致: {fc} 件")
        if doc.issues:
            lines.append("- 内訳:")
            c = Counter(i.kind for i in doc.issues)
            for k, v in c.items():
                lines.append(f"  - {k}: {v}")
        lines.append("")

    text = "\n".join(lines) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
