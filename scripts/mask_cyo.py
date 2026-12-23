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
from cyo_reader.parser import history_inner_id  # noqa: E402
from cyo_reader.re_layout import read_re_tail  # noqa: E402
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


def _mask_re(out: list[str]) -> list[str]:
    name = out[4]
    sex = out[5]
    birth = out[6]
    tail = read_re_tail(out)
    key = make_patient_key(
        dispensing_record_or_patient_id=tail.dispensing_id,
        name=name,
        birth_yyyymmdd=birth,
        sex=sex,
    )
    out[4] = mask_name(name)
    out[6] = birth_to_yyyymm(birth)  # 生年月のみ
    for i in tail.doctor_indexes:
        if i < len(out) and out[i]:
            out[i] = mask_name(out[i])
    if 0 <= tail.dispensing_id_index < len(out):
        out[tail.dispensing_id_index] = key[:16]
    if 0 <= tail.kana_index < len(out) and out[tail.kana_index]:
        out[tail.kana_index] = "***"
    return out


def mask_line_fields(fields: list[str]) -> list[str]:
    if not fields:
        return fields
    inner = history_inner_id(fields)
    if inner:
        payload = list(fields[3:])
        if inner in ("YK", "RE", "HO", "KO", "SN", "JD", "MF", "SH", "CZ", "IY", "TO", "CO", "TK", "KI", "ST", "GO"):
            return list(fields[:3]) + mask_line_fields(payload)
        # 返戻専用レコードは項目定義が未転記のため、識別子以外を伏せる
        return list(fields[:3]) + [inner] + ["" for _ in payload[1:]]
    rid = fields[0]
    out = list(fields)
    if rid == "RE" and len(out) >= 7:
        return _mask_re(out)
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
    elif rid == "SN":
        for i in range(3, len(out)):
            out[i] = ""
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
