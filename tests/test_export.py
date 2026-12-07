import os
from pathlib import Path

from cyo_reader.export import write_csv, write_json
from cyo_reader.parser import parse_file

FIX = Path(__file__).parent / "fixtures"
SECRET = "test-secret-for-fixtures-only"


def test_csv_export_no_pii_columns(tmp_path):
    doc = parse_file(FIX / "ok_minimal.CYO")
    out = tmp_path / "out.csv"
    n = write_csv(doc, out, secret=SECRET)
    assert n >= 1
    text = out.read_text(encoding="utf-8-sig")
    assert "山田" not in text
    assert "19580115" not in text
    assert "患者キー" in text
    assert "612270047" in text


def test_json_export(tmp_path):
    os.environ["CYO_PATIENT_KEY_SECRET"] = SECRET
    doc = parse_file(FIX / "ok_minimal.CYO")
    out = tmp_path / "out.json"
    write_json(doc, out, anonymized=True)
    data = out.read_text(encoding="utf-8")
    assert "山田" not in data
