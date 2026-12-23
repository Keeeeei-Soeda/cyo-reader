"""閲覧画面に渡す、個人情報を除いたデータ。"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from cyo_reader.anonymize import birth_to_yyyymm, make_patient_key
from cyo_reader.masters import YakuhinMaster, form_name, usage_name
from cyo_reader.parser import CyoDocument, ParsedRecord

SEX = {"1": "男", "2": "女"}

HISTORY_NAMES = {
    "MN": "レセプト管理",
    "EX": "審査運用",
    "RC": "レコード管理情報",
    "MD": "再審査等申し出",
    "RT": "理由対象",
    "JR": "レセプト縦覧",
    "MK": "再審査等申し出結果",
    "HR": "返戻理由",
    "JY": "事由",
    "ON": "資格確認運用",
}


def _f(pr: Optional[ParsedRecord], name: str) -> str:
    if pr is None:
        return ""
    value = pr.fields.get(name)
    return "" if value is None else str(value)


def _date(value: str) -> str:
    if len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value


def _month(value: str) -> str:
    if len(value) == 6 and value.isdigit():
        return f"{value[:4]}-{value[4:]}"
    return value


def build_view(doc: CyoDocument, *, secret: str, yakuhin: Optional[YakuhinMaster] = None) -> Dict[str, Any]:
    yakuhin = yakuhin or YakuhinMaster()
    receipts: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []
    patients = set()
    clinics: Counter = Counter()
    months: Counter = Counter()
    id_from_record = 0
    history_receipts = 0
    missing_drug_names = 0

    for index, receipt in enumerate(doc.receipts, start=1):
        re_ = receipt.re
        name = _f(re_, "氏名")
        sex = _f(re_, "男女区分")
        birth = _f(re_, "生年月日")
        record_id = _f(re_, "調剤録番号等").strip()
        if record_id:
            id_from_record += 1
        key = make_patient_key(
            dispensing_record_or_patient_id=record_id,
            name=name,
            birth_yyyymmdd=birth,
            sex=sex,
            secret=secret,
        )
        patients.add(key)
        clinic = _f(re_, "名称")
        clinic_code = _f(re_, "医療機関コード")
        month = _f(re_, "調剤年月")
        clinics[clinic or clinic_code or "（不明）"] += 1
        months[month] += 1
        if receipt.history_records:
            history_receipts += 1

        prescriptions = []
        dispense_days = set()
        medicine_count = 0
        for rx in receipt.prescriptions:
            sh = rx.sh
            form_code = _f(sh, "剤形コード")
            usage_code = _f(sh, "用法コード")
            instruction = _f(sh, "特別指示")
            usage_label = usage_name(usage_code)
            if usage_code == "900" and instruction:
                usage_label = instruction
            dispensings = []
            for disp in rx.dispensings:
                cz = disp.get("cz")
                rx_date = _f(cz, "処方月日")
                disp_date = _f(cz, "調剤月日")
                quantity = _f(cz, "調剤数量")
                if disp_date:
                    dispense_days.add(disp_date)
                medicines = []
                for med in disp.get("medicines") or []:
                    code = _f(med, "医薬品コード")
                    drug = yakuhin.by_code.get(code, "")
                    if not drug:
                        missing_drug_names += 1
                    item = {
                        "code": code,
                        "name": drug,
                        "amount": _f(med, "使用量"),
                        "once": _f(med, "１回用量"),
                        "line": med.line_no,
                    }
                    medicines.append(item)
                    medicine_count += 1
                    rows.append(
                        {
                            "receipt": index,
                            "patient_key": key,
                            "sex": sex,
                            "birth_month": _month(birth_to_yyyymm(birth)),
                            "claim_month": _month(month),
                            "rx_date": _date(rx_date),
                            "disp_date": _date(disp_date),
                            "clinic_code": clinic_code,
                            "clinic": clinic,
                            "rx_no": _f(sh, "No"),
                            "form_code": form_code,
                            "form": form_name(form_code),
                            "usage_code": usage_code,
                            "usage": usage_label,
                            "quantity": quantity,
                            "drug_code": code,
                            "drug": drug,
                            "amount": item["amount"],
                            "public_expense": bool(receipt.public_expense),
                            "line": med.line_no,
                        }
                    )
                equipment = [
                    {
                        "code": _f(eq, "特定器材コード"),
                        "amount": _f(eq, "使用量"),
                        "unit": _f(eq, "単位コード"),
                    }
                    for eq in disp.get("equipment") or []
                ]
                comments = [
                    {"code": _f(co, "コメントコード"), "text": _f(co, "文字データ")}
                    for co in disp.get("comments") or []
                ]
                dispensings.append(
                    {
                        "rx_date": _date(rx_date),
                        "disp_date": _date(disp_date),
                        "quantity": quantity,
                        "medicines": medicines,
                        "equipment": equipment,
                        "comments": comments,
                    }
                )
            prescriptions.append(
                {
                    "no": _f(sh, "No"),
                    "form_code": form_code,
                    "form": form_name(form_code),
                    "usage_code": usage_code,
                    "usage": usage_label,
                    "instruction": instruction,
                    "dispensings": dispensings,
                }
            )

        history = Counter(h.record_id for h in receipt.history_records)
        receipts.append(
            {
                "index": index,
                "receipt_no": _f(re_, "レセプト番号"),
                "patient_key": key,
                "sex": sex,
                "sex_label": SEX.get(sex, sex),
                "birth_month": _month(birth_to_yyyymm(birth)),
                "claim_month": _month(month),
                "clinic_code": clinic_code,
                "clinic": clinic,
                "clinic_address": _f(re_, "所在地"),
                "public_expense": bool(receipt.public_expense),
                "dispense_days": [_date(d) for d in sorted(dispense_days)],
                "medicine_count": medicine_count,
                "prescriptions": prescriptions,
                "abstracts": [
                    {"code": _f(tk, "コメントコード"), "text": _f(tk, "文字データ")}
                    for tk in receipt.abstracts
                ],
                "history": [
                    {"id": hid, "name": HISTORY_NAMES.get(hid, ""), "count": n}
                    for hid, n in sorted(history.items())
                ],
                "unknown_count": len(receipt.unknown_records),
                "line": re_.line_no if re_ else 0,
            }
        )

    issue_counts = Counter(i.kind for i in doc.issues)
    pharmacy = doc.pharmacy
    bill = doc.bill
    return {
        "source_name": doc.source_name,
        "pharmacy": {
            "code": _f(pharmacy, "薬局コード"),
            "name": _f(pharmacy, "薬局連絡先名称"),
            "claim_month": _month(_f(pharmacy, "請求年月")),
        },
        "summary": {
            "receipts": len(receipts),
            "patients": len(patients),
            "prescriptions": sum(len(r["prescriptions"]) for r in receipts),
            "medicines": len(rows),
            "clinics": len(clinics),
            "patient_id_from_record": id_from_record,
            "history_receipts": history_receipts,
            "unknown_records": issue_counts.get("unknown_record", 0),
            "field_count_issues": issue_counts.get("field_count", 0),
            "decode_errors": issue_counts.get("decode", 0),
            "had_eof": doc.had_eof,
            "bill_total": _f(bill, "総件数"),
            "missing_drug_names": missing_drug_names,
            "drug_master_loaded": bool(yakuhin.by_code),
        },
        "warnings": list(doc.warnings),
        "record_counts": dict(sorted(doc.record_counts.items())),
        "clinics": [{"name": n, "count": c} for n, c in clinics.most_common()],
        "months": [{"month": _month(m), "count": c} for m, c in sorted(months.items())],
        "receipts": receipts,
        "rows": rows,
    }
