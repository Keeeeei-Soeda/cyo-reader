"""レコードを YK→RE→処方… の木構造に組み立てる。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from cyo_reader.reader import RawLine, ReadResult, read_cyo_file
from cyo_reader.spec import R08_CHOZAI_YAML

KNOWN_IDS = {
    "YK", "RE", "HO", "KO", "SN", "JD", "MF",
    "SH", "CZ", "IY", "TO", "CO", "TK", "KI", "ST", "GO",
}


@dataclass
class Issue:
    kind: str  # field_count | unknown_record | structure | decode
    line_no: int
    message: str
    record_id: str = ""


@dataclass
class ParsedRecord:
    record_id: str
    line_no: int
    raw: List[str]
    fields: Dict[str, Any]
    unknown: bool = False


@dataclass
class Prescription:
    sh: Optional[ParsedRecord] = None
    dispensings: List[Dict[str, Any]] = field(default_factory=list)  # each: cz + medicines/equipment/comments


@dataclass
class Receipt:
    re: Optional[ParsedRecord] = None
    insurance: List[ParsedRecord] = field(default_factory=list)  # HO
    public_expense: List[ParsedRecord] = field(default_factory=list)  # KO
    qualification: List[ParsedRecord] = field(default_factory=list)  # SN
    visit_days: List[ParsedRecord] = field(default_factory=list)  # JD
    window_burden: List[ParsedRecord] = field(default_factory=list)  # MF
    prescriptions: List[Prescription] = field(default_factory=list)
    abstracts: List[ParsedRecord] = field(default_factory=list)  # TK
    fees: List[ParsedRecord] = field(default_factory=list)  # KI
    splits: List[ParsedRecord] = field(default_factory=list)  # ST
    unknown_records: List[ParsedRecord] = field(default_factory=list)


@dataclass
class CyoDocument:
    source_name: str
    pharmacy: Optional[ParsedRecord] = None
    receipts: List[Receipt] = field(default_factory=list)
    bill: Optional[ParsedRecord] = None
    unknown_top: List[ParsedRecord] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)
    had_eof: bool = False
    warnings: List[str] = field(default_factory=list)
    record_counts: Dict[str, int] = field(default_factory=dict)


def load_spec(path: Optional[Path] = None) -> dict:
    p = path or R08_CHOZAI_YAML
    with p.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _map_fields(rec_id: str, values: List[str], spec: dict) -> Dict[str, Any]:
    rec = spec["records"].get(rec_id, {})
    out: Dict[str, Any] = {"_raw": values}
    field_defs = rec.get("fields") or rec.get("fixed_fields") or []
    for i, fd in enumerate(field_defs):
        name = fd["name"]
        out[name] = values[i] if i < len(values) else None
    if rec.get("allow_extra") and len(values) > len(field_defs):
        out["_extra"] = values[len(field_defs) :]
    if rec_id == "RE":
        # 固定部のあとを rest として保持（保険医氏名の省略で位置が動く）
        n = len(field_defs)
        rest = values[n:]
        out["_rest"] = rest
        # フィクスチャ向け簡易抽出: rest[0]=医師, rest[1]=調剤録番号等 … は fixtures 規約
        if rest:
            out["保険医氏名"] = [rest[0]] if rest[0] != "" else []
        if len(rest) >= 2:
            out["調剤録番号等"] = rest[1]
        if rest:
            out["カタカナ（氏名）"] = rest[-1] if _looks_kana(rest[-1]) else None
    return out


def _looks_kana(s: str) -> bool:
    if not s:
        return False
    return all("ァ" <= ch <= "ヶ" or ch in "ー゛゜　 " or "ァ" <= ch <= "ン" for ch in s) or all(
        "\uff66" <= ch <= "\uff9d" or ch in "ｰ " for ch in s
    )


def _check_field_count(rec_id: str, values: List[str], spec: dict, line_no: int, issues: List[Issue]) -> None:
    rec = spec["records"].get(rec_id)
    if not rec:
        return
    mn = rec.get("min_fields")
    if mn is not None and len(values) < mn:
        issues.append(
            Issue(
                kind="field_count",
                line_no=line_no,
                record_id=rec_id,
                message=f"{rec_id}: 項目数 {len(values)} < 仕様の最小 {mn}（PDF転記 min_fields）",
            )
        )


def parse_read_result(read: ReadResult, *, spec: Optional[dict] = None) -> CyoDocument:
    spec = spec or load_spec()
    doc = CyoDocument(source_name=read.source_name, had_eof=read.had_eof, warnings=list(read.warnings))
    for err in read.decode_errors:
        doc.issues.append(
            Issue(kind="decode", line_no=err.line_no, message=f"byte:{err.byte_offset} {err.message}")
        )

    current: Optional[Receipt] = None
    current_rx: Optional[Prescription] = None
    current_disp: Optional[Dict[str, Any]] = None

    def bump(rid: str) -> None:
        doc.record_counts[rid] = doc.record_counts.get(rid, 0) + 1

    for line in read.lines:
        rid = line.record_id
        bump(rid if rid else "?")
        if rid not in KNOWN_IDS:
            pr = ParsedRecord(record_id=rid or "?", line_no=line.line_no, raw=line.fields, fields={"_raw": line.fields}, unknown=True)
            doc.issues.append(
                Issue(kind="unknown_record", line_no=line.line_no, record_id=rid, message=f"仕様にない識別子: {rid!r}（原文保持）")
            )
            if current is not None:
                current.unknown_records.append(pr)
            else:
                doc.unknown_top.append(pr)
            continue

        _check_field_count(rid, line.fields, spec, line.line_no, doc.issues)
        mapped = _map_fields(rid, line.fields, spec)
        pr = ParsedRecord(record_id=rid, line_no=line.line_no, raw=line.fields, fields=mapped)

        if rid == "YK":
            doc.pharmacy = pr
            continue
        if rid == "GO":
            doc.bill = pr
            continue
        if rid == "RE":
            current = Receipt(re=pr)
            doc.receipts.append(current)
            current_rx = None
            current_disp = None
            continue
        if current is None:
            doc.issues.append(Issue(kind="structure", line_no=line.line_no, record_id=rid, message=f"{rid} が RE より前に出現"))
            doc.unknown_top.append(pr)
            continue

        if rid == "HO":
            current.insurance.append(pr)
        elif rid == "KO":
            current.public_expense.append(pr)
        elif rid == "SN":
            current.qualification.append(pr)
        elif rid == "JD":
            current.visit_days.append(pr)
        elif rid == "MF":
            current.window_burden.append(pr)
        elif rid == "SH":
            current_rx = Prescription(sh=pr)
            current.prescriptions.append(current_rx)
            current_disp = None
        elif rid == "CZ":
            if current_rx is None:
                current_rx = Prescription()
                current.prescriptions.append(current_rx)
            current_disp = {"cz": pr, "medicines": [], "equipment": [], "comments": []}
            current_rx.dispensings.append(current_disp)
        elif rid == "IY":
            if current_disp is None:
                current_disp = {"cz": None, "medicines": [], "equipment": [], "comments": []}
                if current_rx is None:
                    current_rx = Prescription()
                    current.prescriptions.append(current_rx)
                current_rx.dispensings.append(current_disp)
            current_disp["medicines"].append(pr)
        elif rid == "TO":
            if current_disp is None:
                current_disp = {"cz": None, "medicines": [], "equipment": [], "comments": []}
                if current_rx is None:
                    current_rx = Prescription()
                    current.prescriptions.append(current_rx)
                current_rx.dispensings.append(current_disp)
            current_disp["equipment"].append(pr)
        elif rid == "CO":
            if current_disp is None:
                current_disp = {"cz": None, "medicines": [], "equipment": [], "comments": []}
                if current_rx is None:
                    current_rx = Prescription()
                    current.prescriptions.append(current_rx)
                current_rx.dispensings.append(current_disp)
            current_disp["comments"].append(pr)
        elif rid == "TK":
            current.abstracts.append(pr)
        elif rid == "KI":
            current.fees.append(pr)
        elif rid == "ST":
            current.splits.append(pr)

    if not doc.had_eof:
        doc.issues.append(Issue(kind="structure", line_no=0, message="EOF(0x1A) なし"))
    return doc


def parse_file(path: Path, *, spec: Optional[dict] = None) -> CyoDocument:
    return parse_read_result(read_cyo_file(path), spec=spec)
