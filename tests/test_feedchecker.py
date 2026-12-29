import json
from types import SimpleNamespace

import pytest

import make_sample_data
from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.explain import explain_with_claude
from feedchecker.load import load_folder
from feedchecker.review import decide

NOW = "2026-12-04 09:00"
KEY = "missing_patient_id:northpharm_2026-12-01.csv"


@pytest.fixture
def folder(tmp_path):
    make_sample_data.main(tmp_path)
    return tmp_path


@pytest.fixture
def db(folder):
    db = connect(":memory:")
    load_folder(db, folder)
    run_checks(db, NOW)
    return db


def keys(db):
    return {r[0] for r in db.execute("SELECT issue_key FROM issues WHERE still_present = 1")}


def decision(db, key):
    return db.execute("SELECT decision FROM issues WHERE issue_key = ?", (key,)).fetchone()[0]


def fake_claude(text):
    reply = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))


def test_finds_every_planted_problem_and_nothing_else(db):
    assert keys(db) == {
        KEY,
        "missing_patient_id:carebridge_2026-12-02.csv",
        "duplicate_prescriber:9000000002",
        "repeated_record:northpharm:NO-02-001",
        "late_file:northpharm_2026-12-02.csv",
        "late_file:carebridge_2026-12-03.csv",
        "missing_npi:medaccess_2026-12-01.csv",
        "missing_patient_id:medaccess_2026-12-01.csv",
    }


def test_file_not_yet_due_is_not_late(folder):
    db = connect(":memory:")
    load_folder(db, folder)
    run_checks(db, "2026-12-03 07:00")
    assert "late_file:carebridge_2026-12-03.csv" not in keys(db)


def test_file_with_wrong_columns_is_reported_and_others_still_load(folder):
    (folder / "carebridge_2026-12-04.csv").write_text("RefNo,Wrong\n1,2\n")
    db = connect(":memory:")
    load_folder(db, folder)
    run_checks(db, NOW)
    assert "unreadable_file:carebridge_2026-12-04.csv" in keys(db)
    assert db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 104


def test_decision_is_kept_when_files_are_checked_again(db, folder):
    decide(db, KEY, "approved", "Test Reviewer")
    load_folder(db, folder)
    run_checks(db, NOW)
    assert decision(db, KEY) == "approved"


def test_issue_needs_a_new_decision_when_its_facts_change(db):
    decide(db, KEY, "approved", "Test Reviewer")
    db.execute("UPDATE records SET patient_id = '' WHERE file_name LIKE 'northpharm_2026-12-01%' AND line_number = 2")
    run_checks(db, NOW)
    assert decision(db, KEY) == "waiting"


def test_fixed_issue_drops_off_the_list(db):
    db.execute("UPDATE records SET patient_id = 'P1' WHERE patient_id = ''")
    run_checks(db, NOW)
    assert KEY not in keys(db)


def test_decision_needs_a_name(db):
    with pytest.raises(ValueError):
        decide(db, KEY, "approved", "  ")
    assert decision(db, KEY) == "waiting"


def test_claude_text_is_saved_but_does_not_approve(db):
    client = fake_claude(json.dumps({"explanation": "Why.", "suggested_fix": "Do this."}))
    assert explain_with_claude(db, KEY, client)
    row = db.execute("SELECT * FROM issues WHERE issue_key = ?", (KEY,)).fetchone()
    assert (row["explanation"], row["written_by"], row["decision"]) == ("Why.", "Claude", "waiting")


@pytest.mark.parametrize("text", ["not json", '{"explanation": "only half"}', "{}"])
def test_bad_claude_reply_keeps_the_template(db, text):
    assert not explain_with_claude(db, KEY, fake_claude(text))
    row = db.execute("SELECT written_by FROM issues WHERE issue_key = ?", (KEY,)).fetchone()
    assert row["written_by"] == "template"


def test_missing_npi_is_detected_and_resolved(db):
    key = "missing_npi:carebridge_2026-12-01.csv"

    assert key not in keys(db)

    db.execute(
        "UPDATE records SET prescriber_npi = '' "
        "WHERE file_name = 'carebridge_2026-12-01.csv' "
        "AND line_number = 2"
    )

    run_checks(db, NOW)

    assert key in keys(db)
    assert decision(db, key) == "waiting"

    db.execute(
        "UPDATE records SET prescriber_npi = '9000000003' "
        "WHERE file_name = 'carebridge_2026-12-01.csv' "
        "AND line_number = 2"
    )

    run_checks(db, NOW)

    assert key not in keys(db)

def test_medaccess_vendor_integration(folder):
    (folder / "medaccess_2026-12-01.csv").write_text(
        "CaseID,MemberID,ProviderID,ProviderNPI,"
        "ProviderName,EnrollmentStatus\n"
        "MA-001,P1001,D001,9000000001,Dr. Sample,enrolled\n"
    )

    db = connect(":memory:")
    load_folder(db, folder)

    row = db.execute(
        "SELECT * FROM records "
        "WHERE vendor = 'medaccess' AND record_id = 'MA-001'"
    ).fetchone()

    assert row is not None
    assert row["patient_id"] == "P1001"
    assert row["prescriber_id"] == "D001"
    assert row["prescriber_npi"] == "9000000001"
    assert row["prescriber_name"] == "Dr. Sample"
    assert row["status"] == "enrolled"
