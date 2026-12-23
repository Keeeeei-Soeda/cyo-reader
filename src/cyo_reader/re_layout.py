"""RE（レセプト共通）レコードの項目位置。

実ファイルの RE は 42 項目で、保険医氏名の 20 枠が空欄も含めて並ぶ。
架空フィクスチャの短い RE は、医師 1 名の直後に調剤録番号等を置いている。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

DOCTOR_START = 14
DOCTOR_SLOTS = 20

# 実ファイル（42項目）の位置。PDF p9-10。
PADDED_NARCOTIC = 34
PADDED_DISPENSING_ID = 35
PADDED_RESERVED_1 = 36
PADDED_SEARCH_NO = 37
PADDED_RESERVED_2 = 38
PADDED_CLAIM_INFO = 39
PADDED_COPAY_CLASS = 40
PADDED_KANA = 41
PADDED_LENGTH = 42


@dataclass
class ReTail:
    layout: str  # padded | compact
    doctors: List[str]
    doctor_indexes: List[int]
    dispensing_id: str
    dispensing_id_index: int
    narcotic_license: str
    search_no: str
    claim_info: str
    copay_class: str
    kana: str
    kana_index: int


def is_padded(values: List[str]) -> bool:
    if len(values) >= PADDED_LENGTH:
        return True
    if len(values) > PADDED_DISPENSING_ID:
        # 20枠のうち2枠目以降が空で、調剤録番号等が36番目にある
        later_doctors = values[DOCTOR_START + 1 : DOCTOR_START + DOCTOR_SLOTS]
        return all(v == "" for v in later_doctors) and values[PADDED_DISPENSING_ID] != ""
    return False


def _at(values: List[str], index: int) -> str:
    return values[index] if 0 <= index < len(values) else ""


def read_re_tail(values: List[str]) -> ReTail:
    if is_padded(values):
        doctor_indexes = list(range(DOCTOR_START, DOCTOR_START + DOCTOR_SLOTS))
        return ReTail(
            layout="padded",
            doctors=[_at(values, i) for i in doctor_indexes if _at(values, i)],
            doctor_indexes=doctor_indexes,
            dispensing_id=_at(values, PADDED_DISPENSING_ID),
            dispensing_id_index=PADDED_DISPENSING_ID,
            narcotic_license=_at(values, PADDED_NARCOTIC),
            search_no=_at(values, PADDED_SEARCH_NO),
            claim_info=_at(values, PADDED_CLAIM_INFO),
            copay_class=_at(values, PADDED_COPAY_CLASS),
            kana=_at(values, PADDED_KANA),
            kana_index=PADDED_KANA,
        )

    # 架空フィクスチャの短い並び: 医師1名 → 調剤録番号等 → … → カナ
    kana_index = len(values) - 1 if len(values) > DOCTOR_START + 1 else -1
    return ReTail(
        layout="compact",
        doctors=[_at(values, DOCTOR_START)] if _at(values, DOCTOR_START) else [],
        doctor_indexes=[DOCTOR_START] if len(values) > DOCTOR_START else [],
        dispensing_id=_at(values, DOCTOR_START + 1),
        dispensing_id_index=DOCTOR_START + 1,
        narcotic_license="",
        search_no="",
        claim_info="",
        copay_class="",
        kana=_at(values, kana_index),
        kana_index=kana_index,
    )
