"""CYO バイト列の読み込み（文字コード・行・EOF・CSV分割）。"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Union


EOF_BYTE = 0x1A
ENCODING = "cp932"


@dataclass
class DecodeError:
    line_no: int  # 1-origin（分割後）。ファイル全体失敗時は 0
    byte_offset: int
    message: str


@dataclass
class RawLine:
    line_no: int
    raw_text: str
    fields: List[str]
    record_id: str


@dataclass
class ReadResult:
    lines: List[RawLine] = field(default_factory=list)
    had_eof: bool = False
    decode_errors: List[DecodeError] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    source_name: str = ""


def _split_crlf(data: bytes) -> tuple[List[bytes], bool, List[str]]:
    """CR+LF で分割し、末尾 EOF を除去。戻り: (行バイト列, had_eof, warnings)."""
    warnings: List[str] = []
    had_eof = False
    if data.endswith(bytes([EOF_BYTE])):
        had_eof = True
        data = data[:-1]
    else:
        warnings.append("EOF(0x1A) が末尾にありません")

    if not data:
        return [], had_eof, warnings

    # 仕様は CR+LF。LF のみも分割はするが警告する。
    if b"\r\n" in data:
        parts = data.split(b"\r\n")
    else:
        warnings.append("CR+LF ではなく別の改行で分割しました")
        parts = data.split(b"\n")

    # 末尾が改行で終わると空要素が付く → 落とす
    if parts and parts[-1] == b"":
        parts = parts[:-1]
    return parts, had_eof, warnings


def _decode_line(raw: bytes, line_no: int, byte_offset: int) -> tuple[Optional[str], Optional[DecodeError]]:
    try:
        return raw.decode(ENCODING), None
    except UnicodeDecodeError as e:
        # 置き換えず、位置を記録してエラー報告（指示書）
        pos = byte_offset + (e.start or 0)
        return None, DecodeError(
            line_no=line_no,
            byte_offset=pos,
            message=f"cp932 でデコードできないバイト列: {e.reason} (start={e.start})",
        )


def _split_csv_fields(text: str) -> List[str]:
    """カンマ区切り。引用符付きフィールドも csv モジュールで仕様どおり扱う。"""
    reader = csv.reader(io.StringIO(text), delimiter=",", quotechar='"', doublequote=True)
    try:
        row = next(reader)
    except StopIteration:
        return []
    return row


def read_cyo_bytes(data: bytes, *, source_name: str = "") -> ReadResult:
    result = ReadResult(source_name=source_name)
    parts, had_eof, warnings = _split_crlf(data)
    result.had_eof = had_eof
    result.warnings.extend(warnings)

    offset = 0
    for i, part in enumerate(parts, start=1):
        text, err = _decode_line(part, i, offset)
        offset += len(part) + 2  # 概算（CRLF）
        if err:
            result.decode_errors.append(err)
            continue
        assert text is not None
        fields = _split_csv_fields(text)
        rid = fields[0].strip() if fields else ""
        result.lines.append(RawLine(line_no=i, raw_text=text, fields=fields, record_id=rid))
    return result


def read_cyo_file(path: Union[str, Path]) -> ReadResult:
    p = Path(path)
    data = p.read_bytes()
    return read_cyo_bytes(data, source_name=p.name)
