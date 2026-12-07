#!/usr/bin/env python3
"""人が手元で実行する伏せ字ツール。

本物の CYO はリポジトリ外に置き、このスクリプトで伏せ字化したファイルだけを
作業フォルダへ出す。Cursor で中身を見るのは伏せ字後のみ。
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from pathlib import Path

# パッケージを src レイアウトから読む
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cyo_reader.anonymize import birth_to_yyyymm, make_patient_key, mask_name  # noqa: E402
from cyo_reader.reader import EOF_BYTE, ENCODING, read_cyo_bytes  # noqa: E402


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def mask_line_fields(fields: list[str]) -> list[str]:
    if not fields:
        return fields
    rid = fields[0]
    out = list(fields)
    if rid == "RE" and len(out) >= 7:
        name = out[4]
        sex = out[5]
        birth = out[6]
        # 固定部のあとの規約: [医師名, 調剤録番号等, ...] — 実ファイルでは位置が変動しうる
        patient_id = ""
        if len(out) >= 16:
            # 所在地(index13)の次を医師、その次を調剤録番号と仮定（サンプル検証で見直す）
            patient_id = out[15] if len(out) > 15 else ""
        key = make_patient_key(
            dispensing_record_or_patient_id=patient_id,
            name=name,
            birth_yyyymmdd=birth,
            sex=sex,
        )
        out[4] = mask_name(name)
        out[6] = birth_to_yyyymm(birth)  # 生年月のみ
        if len(out) > 15:
            out[15] = key[:16]
        if len(out) > 14:
            out[14] = mask_name(out[14])  # 医師名
        # 末尾がカナなら伏せる
        if out and all("ァ" <= c <= "ン" or c in "ー　 " for c in out[-1]):
            out[-1] = "***"
    elif rid == "HO":
        if len(out) > 1:
            out[1] = ""  # 保険者番号
        if len(out) > 2:
            out[2] = ""
        if len(out) > 3:
            out[3] = ""
    elif rid == "KO":
        if len(out) > 1:
            out[1] = ""
        if len(out) > 2:
            out[2] = ""
    return out


def main() -> int:
    _load_dotenv()
    ap = argparse.ArgumentParser(description="CYO 伏せ字（手元実行）")
    ap.add_argument("input", type=Path, help="本物の CYO（リポジトリ外）")
    ap.add_argument("-o", "--output", type=Path, required=True, help="伏せ字後の出力先")
    args = ap.parse_args()

    data = args.input.read_bytes()
    result = read_cyo_bytes(data, source_name=args.input.name)
    if result.decode_errors:
        for e in result.decode_errors:
            print(f"DECODE ERROR line={e.line_no} byte={e.byte_offset}: {e.message}", file=sys.stderr)
        return 2

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    for line in result.lines:
        w.writerow(mask_line_fields(line.fields))
    out_bytes = buf.getvalue().encode(ENCODING) + bytes([EOF_BYTE])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(out_bytes)
    print(f"wrote {args.output} ({len(result.lines)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
