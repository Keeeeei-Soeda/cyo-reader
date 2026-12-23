import json
import os
from pathlib import Path

from cyo_reader.anonymize import make_patient_key
from cyo_reader.export import iter_dispensing_rows
from cyo_reader.parser import parse_file
from cyo_reader.reader import read_cyo_file
from cyo_reader.viewer_data import build_view

FIX = Path(__file__).parent / "fixtures"
SECRET = "test-secret-for-fixtures-only"


def test_padded_re_uses_dispensing_id_slot():
    doc = parse_file(FIX / "ok_padded_re.CYO")
    re_ = doc.receipts[0].re.fields
    assert re_["_layout"] == "padded"
    assert re_["調剤録番号等"] == "4821"
    assert re_["保険医氏名"] == ["医師一郎", "医師二郎"]
    assert re_["カタカナ（氏名）"] == "ヤマダタロウ"


def test_compact_fixture_still_reads_dispensing_id():
    doc = parse_file(FIX / "ok_minimal.CYO")
    re_ = doc.receipts[0].re.fields
    assert re_["_layout"] == "compact"
    assert re_["調剤録番号等"] == "P001"


def test_patient_key_comes_from_dispensing_id():
    doc = parse_file(FIX / "ok_padded_re.CYO")
    rows = iter_dispensing_rows(doc, secret=SECRET)
    expected = make_patient_key(dispensing_record_or_patient_id="4821", secret=SECRET)
    assert rows[0]["患者キー"] == expected


def test_history_block_is_separated():
    doc = parse_file(FIX / "ok_padded_re.CYO")
    receipt = doc.receipts[0]
    assert [h.record_id for h in receipt.history_records] == ["MN", "RE", "HR"]
    assert receipt.history_records[1].fields["調剤録番号等"] == "4821"
    assert not any(i.kind == "unknown_record" for i in doc.issues)
    assert len(receipt.prescriptions) == 2
    assert len(receipt.fees) == 1


def test_mask_padded_re(monkeypatch):
    monkeypatch.setenv("CYO_PATIENT_KEY_SECRET", SECRET)
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "scripts" / "mask_cyo.py"
    spec = importlib.util.spec_from_file_location("mask_cyo", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    read = read_cyo_file(FIX / "ok_padded_re.CYO")
    re_line = next(line for line in read.lines if line.record_id == "RE")
    masked = mod.mask_line_fields(re_line.fields)
    assert masked[4] == "***"
    assert masked[6] == "195801"
    assert masked[14] == "***"
    assert masked[15] == "***"
    assert masked[35] == make_patient_key(dispensing_record_or_patient_id="4821", secret=SECRET)[:16]
    assert masked[41] == "***"
    assert masked[12] == "はせがわ耳鼻咽喉科"

    history_re = next(line for line in read.lines if line.fields[:4] == ["1", "2", "0", "RE"])
    masked_h = mod.mask_line_fields(history_re.fields)
    assert masked_h[3 + 35] == masked[35]
    assert "山田" not in ",".join(masked_h)


def test_view_hides_personal_information():
    doc = parse_file(FIX / "ok_padded_re.CYO")
    view = build_view(doc, secret=SECRET)
    text = json.dumps(view, ensure_ascii=False)
    assert "山田" not in text
    assert "19580115" not in text
    assert "4821" not in text
    assert "医師一郎" not in text
    assert view["summary"]["patient_id_from_record"] == 1
    assert view["summary"]["history_receipts"] == 1
    usages = {row["usage_code"]: row["usage"] for row in view["rows"]}
    assert usages["036"] == "１日２回朝食後寝前服用"
    assert usages["900"] == "朝夕の食後"


def test_viewer_upload(tmp_path, monkeypatch):
    monkeypatch.setenv("CYO_PATIENT_KEY_SECRET", SECRET)
    from cyo_reader.viewer import ViewerState, rows_csv

    state = ViewerState()
    data = (FIX / "ok_padded_re.CYO").read_bytes()
    view = state.load(data, "ok_padded_re.CYO")
    assert view["summary"]["receipts"] == 1
    csv_text = rows_csv(view).decode("utf-8-sig")
    assert "山田" not in csv_text
    assert "4821" not in csv_text
    assert "612270047" in csv_text
    assert os.environ["CYO_PATIENT_KEY_SECRET"] == SECRET
