from cyo_reader.anonymize import birth_to_yyyymm, make_patient_key

SECRET = "test-secret-for-fixtures-only"


def test_patient_key_stable():
    a = make_patient_key(dispensing_record_or_patient_id="P001", secret=SECRET)
    b = make_patient_key(dispensing_record_or_patient_id="P001", secret=SECRET)
    assert a == b
    c = make_patient_key(name="山田 太郎", birth_yyyymmdd="19580115", sex="1", secret=SECRET)
    d = make_patient_key(name="山田 太郎", birth_yyyymmdd="19580115", sex="1", secret=SECRET)
    assert c == d
    assert a != c


def test_birth_month_only():
    assert birth_to_yyyymm("19580115") == "195801"
