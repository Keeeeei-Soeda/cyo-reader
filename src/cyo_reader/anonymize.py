"""患者キー（HMAC）と伏せ字。"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from typing import Optional


def patient_key_secret() -> str:
    secret = os.environ.get("CYO_PATIENT_KEY_SECRET", "").strip()
    if not secret:
        raise RuntimeError("CYO_PATIENT_KEY_SECRET が .env / 環境変数に未設定です")
    return secret


def make_patient_key(
    *,
    dispensing_record_or_patient_id: str = "",
    name: str = "",
    birth_yyyymmdd: str = "",
    sex: str = "",
    secret: Optional[str] = None,
) -> str:
    """同じ秘密値なら同じ患者は同じキー。

    ID が空のときは（氏名＋生年月日＋性別）から作る。
    """
    sec = (secret if secret is not None else patient_key_secret()).encode("utf-8")
    raw_id = (dispensing_record_or_patient_id or "").strip()
    if raw_id:
        material = f"id:{raw_id}"
    else:
        material = f"fallback:{(name or '').strip()}|{(birth_yyyymmdd or '').strip()}|{(sex or '').strip()}"
    digest = hmac.new(sec, material.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest


def birth_to_yyyymm(birth_yyyymmdd: str) -> str:
    s = re.sub(r"\D", "", birth_yyyymmdd or "")
    if len(s) >= 6:
        return s[:6]
    return s


def mask_name(_: str) -> str:
    return "***"


def mask_insurance_id(_: str) -> str:
    return ""
