"""JSON・分析用CSVの出力（個人情報を含めない）。"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from cyo_reader.anonymize import birth_to_yyyymm, make_patient_key
from cyo_reader.masters import YakuhinMaster, form_name, usage_name
from cyo_reader.parser import CyoDocument, ParsedRecord


def _rec_to_dict(pr: Optional[ParsedRecord]) -> Optional[dict]:
    if pr is None:
        return None
    d = {k: v for k, v in pr.fields.items() if not str(k).startswith("_")}
    d["_line_no"] = pr.line_no
    d["_record_id"] = pr.record_id
    if pr.unknown:
        d["_unknown"] = True
        d["_raw"] = pr.raw
    return d


def _public_fields(pr: Optional[ParsedRecord], *, strip_raw: bool = True) -> Optional[dict]:
    d = _rec_to_dict(pr)
    if d is None:
        return None
    if strip_raw:
        d.pop("_raw", None)
        # parser が fields に入れた raw 系も落とす
    return d


def document_to_jsonable(doc: CyoDocument, *, anonymized: bool = True) -> dict:
    receipts = []
    for r in doc.receipts:
        if r.re:
            re_fields = dict(r.re.fields)
            if anonymized:
                re_fields = _anonymize_re_fields(re_fields)
            re_out = {k: v for k, v in re_fields.items() if not str(k).startswith("_")}
            re_out["_line_no"] = r.re.line_no
            re_out["_record_id"] = "RE"
        else:
            re_out = None
        receipts.append(
            {
                "re": re_out,
                "has_ko": bool(r.public_expense),
                "prescriptions": [
                    {
                        "sh": _public_fields(rx.sh),
                        "dispensings": [
                            {
                                "cz": _public_fields(d.get("cz")),
                                "medicines": [_public_fields(x) for x in d.get("medicines") or []],
                                "equipment": [_public_fields(x) for x in d.get("equipment") or []],
                                "comments": [_public_fields(x) for x in d.get("comments") or []],
                            }
                            for d in rx.dispensings
                        ],
                    }
                    for rx in r.prescriptions
                ],
                "unknown_records": [
                    {"_record_id": u.record_id, "_line_no": u.line_no, "_raw": u.raw}
                    for u in r.unknown_records
                ],
            }
        )
    return {
        "source_name": doc.source_name,
        "pharmacy": _public_fields(doc.pharmacy),
        "receipts": receipts,
        "bill": _public_fields(doc.bill),
        "unknown_top": [
            {"_record_id": u.record_id, "_line_no": u.line_no, "_raw": u.raw}
            for u in doc.unknown_top
        ],
        "record_counts": doc.record_counts,
        "issues": [i.__dict__ for i in doc.issues],
        "had_eof": doc.had_eof,
        "warnings": doc.warnings,
    }


def _anonymize_re_fields(fields: Dict[str, Any], *, secret: Optional[str] = None) -> Dict[str, Any]:
    out = dict(fields)
    name = str(out.get("氏名") or "")
    sex = str(out.get("男女区分") or "")
    birth = str(out.get("生年月日") or "")
    rid = str(out.get("調剤録番号等") or "")
    out["患者キー"] = make_patient_key(
        dispensing_record_or_patient_id=rid,
        name=name,
        birth_yyyymmdd=birth,
        sex=sex,
        secret=secret,
    )
    out["生年月"] = birth_to_yyyymm(birth)
    out["氏名"] = "***"
    out["カタカナ（氏名）"] = "***" if out.get("カタカナ（氏名）") else None
    out["調剤録番号等"] = out["患者キー"][:16]
    # 生年月日（日まで）は出さない
    out.pop("生年月日", None)
    out["保険医氏名"] = ["***" for _ in (out.get("保険医氏名") or [])] if out.get("保険医氏名") else []
    return out


def iter_dispensing_rows(
    doc: CyoDocument,
    *,
    yakuhin: Optional[YakuhinMaster] = None,
    secret: Optional[str] = None,
) -> List[Dict[str, Any]]:
    yakuhin = yakuhin or YakuhinMaster()
    rows: List[Dict[str, Any]] = []
    for receipt in doc.receipts:
        if not receipt.re:
            continue
        re_f = _anonymize_re_fields(dict(receipt.re.fields), secret=secret)
        has_ko = bool(receipt.public_expense)
        for rx in receipt.prescriptions:
            sh = rx.sh.fields if rx.sh else {}
            form_code = str(sh.get("剤形コード") or "")
            usage_code = str(sh.get("用法コード") or "")
            sh_no = str(sh.get("No") or "")
            for disp in rx.dispensings:
                cz = disp.get("cz")
                cz_f = cz.fields if cz else {}
                meds = disp.get("medicines") or []
                if not meds:
                    # 器材のみ等でも行を残す場合は TO を展開
                    for eq in disp.get("equipment") or []:
                        ef = eq.fields
                        rows.append(
                            _row(
                                doc,
                                re_f,
                                sh_no,
                                form_code,
                                usage_code,
                                cz_f,
                                has_ko,
                                medicine_code=str(ef.get("特定器材コード") or ""),
                                medicine_name="",
                                amount=str(ef.get("使用量") or ""),
                                line_no=eq.line_no,
                            )
                        )
                    continue
                for med in meds:
                    mf = med.fields
                    code = str(mf.get("医薬品コード") or "")
                    rows.append(
                        _row(
                            doc,
                            re_f,
                            sh_no,
                            form_code,
                            usage_code,
                            cz_f,
                            has_ko,
                            medicine_code=code,
                            medicine_name=yakuhin.name(code),
                            amount=str(mf.get("使用量") or ""),
                            line_no=med.line_no,
                        )
                    )
    return rows


def _row(doc, re_f, sh_no, form_code, usage_code, cz_f, has_ko, *, medicine_code, medicine_name, amount, line_no):
    return {
        "患者キー": re_f.get("患者キー"),
        "性別": re_f.get("男女区分"),
        "生年月": re_f.get("生年月"),
        "調剤年月": re_f.get("調剤年月"),
        "処方年月日": cz_f.get("処方月日"),
        "調剤年月日": cz_f.get("調剤月日"),
        "処方元コード": re_f.get("医療機関コード"),
        "処方元名": re_f.get("名称"),
        "処方番号": sh_no,
        "剤形コード": form_code,
        "剤形名": form_name(form_code),
        "用法コード": usage_code,
        "用法名": usage_name(usage_code),
        "調剤数量": cz_f.get("調剤数量"),
        "医薬品コード": medicine_code,
        "医薬品名": medicine_name,
        "使用量": amount,
        "公費の有無": "1" if has_ko else "0",
        "元のファイル名": doc.source_name,
        "行番号": line_no,
    }


CSV_COLUMNS = [
    "患者キー", "性別", "生年月", "調剤年月", "処方年月日", "調剤年月日",
    "処方元コード", "処方元名", "処方番号", "剤形コード", "剤形名",
    "用法コード", "用法名", "調剤数量", "医薬品コード", "医薬品名", "使用量",
    "公費の有無", "元のファイル名", "行番号",
]


def write_json(doc: CyoDocument, path: Path, *, anonymized: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document_to_jsonable(doc, anonymized=anonymized), ensure_ascii=False, indent=2), encoding="utf-8")


def write_csv(doc: CyoDocument, path: Path, *, yakuhin: Optional[YakuhinMaster] = None, secret: Optional[str] = None) -> int:
    rows = iter_dispensing_rows(doc, yakuhin=yakuhin, secret=secret)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for row in rows:
            w.writerow(row)
    return len(rows)
