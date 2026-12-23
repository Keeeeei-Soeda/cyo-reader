"""剤形・用法・医薬品コードの名前引き。"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Optional, Tuple

import yaml

from cyo_reader.spec import R08_CHOZAI_YAML

# 医薬品マスターは副田が手元配置（README参照）。未配置時は空。
DEFAULT_YAKUHIN_DIR = Path(__file__).resolve().parents[2] / "data" / "masters"


_ANNEX_CACHE: Optional[dict] = None


def _annex() -> dict:
    global _ANNEX_CACHE
    if _ANNEX_CACHE is None:
        with R08_CHOZAI_YAML.open(encoding="utf-8") as f:
            _ANNEX_CACHE = yaml.safe_load(f).get("annex") or {}
    return _ANNEX_CACHE


def form_name(code: str) -> str:
    vals = (_annex().get("form_codes") or {}).get("values") or {}
    return vals.get(str(code).lstrip("0") or "0") or vals.get(str(code)) or ""


def usage_name(code: str) -> str:
    vals = (_annex().get("usage_codes") or {}).get("values") or {}
    key = str(code).zfill(3)
    return vals.get(key) or vals.get(str(code)) or ""


class YakuhinMaster:
    """診療報酬情報提供サービスの医薬品マスター（手元CSV等）。

    想定列: 医薬品コード, 医薬品名（ヘッダ名は load 時に柔軟に探す）
    """

    def __init__(self) -> None:
        self.by_code: Dict[str, str] = {}
        self.missing_hits = 0

    def load_csv(self, path: Path, encoding: str = "cp932") -> int:
        import csv

        with path.open(encoding=encoding, newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                return 0
            code_key = next((h for h in reader.fieldnames if "コード" in h or "code" in h.lower()), reader.fieldnames[0])
            name_key = next((h for h in reader.fieldnames if "名" in h or "name" in h.lower()), reader.fieldnames[1] if len(reader.fieldnames) > 1 else reader.fieldnames[0])
            n = 0
            for row in reader:
                code = (row.get(code_key) or "").strip()
                name = (row.get(name_key) or "").strip()
                if code:
                    self.by_code[code] = name
                    n += 1
            return n

    def name(self, code: str) -> str:
        name = self.by_code.get(str(code), "")
        if not name:
            self.missing_hits += 1
        return name


def load_default_yakuhin(master_dir: Optional[Path] = None) -> Tuple[YakuhinMaster, Optional[Path]]:
    d = master_dir or DEFAULT_YAKUHIN_DIR
    m = YakuhinMaster()
    if not d.exists():
        return m, None
    for p in sorted(d.glob("*.csv")):
        m.load_csv(p)
        return m, p
    return m, None
