from pathlib import Path

from cyo_reader.parser import parse_file

FIX = Path(__file__).parent / "fixtures"


def test_ok_minimal_tree_and_counts():
    doc = parse_file(FIX / "ok_minimal.CYO")
    assert doc.had_eof
    assert doc.pharmacy is not None
    assert doc.pharmacy.fields["薬局コード"] == "1234567"
    assert len(doc.receipts) == 1
    r = doc.receipts[0]
    assert r.re.fields["生年月日"] == "19580115"
    assert r.re.fields["調剤録番号等"] == "P001"
    assert len(r.prescriptions) == 1
    assert r.prescriptions[0].sh.fields["剤形コード"] == "1"
    assert r.prescriptions[0].sh.fields["用法コード"] == "003"
    disp = r.prescriptions[0].dispensings[0]
    assert disp["cz"].fields["調剤月日"] == "20260210"
    assert disp["medicines"][0].fields["医薬品コード"] == "612270047"
    assert doc.record_counts["IY"] == 1
    assert not any(i.kind == "unknown_record" for i in doc.issues)
    assert not any(i.kind == "field_count" for i in doc.issues)


def test_optional_missing_ok():
    doc = parse_file(FIX / "ok_optional_missing.CYO")
    assert doc.had_eof
    assert doc.receipts[0].insurance == []
    assert doc.receipts[0].abstracts == []


def test_unknown_record_kept():
    doc = parse_file(FIX / "unknown_record.CYO")
    unk = [i for i in doc.issues if i.kind == "unknown_record"]
    assert len(unk) == 1
    assert doc.receipts[0].unknown_records[0].raw[0] == "XX"
    assert "something" in doc.receipts[0].unknown_records[0].raw


def test_no_eof_reported():
    doc = parse_file(FIX / "no_eof.CYO")
    assert not doc.had_eof
    assert any(i.kind == "structure" and "EOF" in i.message for i in doc.issues)


def test_short_fields_reported():
    doc = parse_file(FIX / "short_fields.CYO")
    assert any(i.kind == "field_count" and i.record_id == "RE" for i in doc.issues)
