"""Check the sample data and the rules every recommendation must follow."""
import csv
import json
from types import SimpleNamespace

import pytest

import make_sample_data
from feedchecker.checks import SQL_FOLDER, run_checks
from feedchecker.database import connect
from feedchecker.explain import DEFAULT, PROMPT, TEMPLATES, explain_with_claude
from feedchecker.load import load_folder

NOW = "2026-12-04 09:00"


@pytest.fixture(params=["generated", "saved"])
def db(request, tmp_path):
    """Run each test on freshly generated data and on the files saved in sample_data."""
    folder = make_sample_data.FOLDER
    if request.param == "generated":
        folder = tmp_path
        make_sample_data.main(folder)
    db = connect(":memory:")
    load_folder(db, folder)
    run_checks(db, NOW)
    return db


def test_104_records_8_issues_and_3_vendors(db):
    assert db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 104
    assert db.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 8
    assert {r[0] for r in db.execute("SELECT DISTINCT vendor FROM records")} == {
        "northpharm", "carebridge", "medaccess"}


def test_medaccess_scenarios(db):
    rows = db.execute("""SELECT record_id, patient_id = '', prescriber_npi = '' FROM records
                         WHERE vendor = 'medaccess' ORDER BY record_id""").fetchall()
    assert [tuple(r) for r in rows] == [("MA001", 0, 0), ("MA002", 0, 1), ("MA003", 1, 0)]


def test_every_sample_npi_is_clearly_made_up(db):
    npis = [r[0] for r in db.execute(
        "SELECT DISTINCT prescriber_npi FROM records WHERE prescriber_npi <> ''")]
    assert npis and all(len(npi) == 10 and npi.startswith("9") for npi in npis)


def test_saved_files_match_the_generator(tmp_path):
    make_sample_data.main(tmp_path)

    def contents(folder):
        return {p.name: list(csv.reader(p.open(newline=""))) for p in folder.glob("*.csv")}

    assert contents(tmp_path) == contents(make_sample_data.FOLDER)


def test_every_check_has_a_safe_recommendation():
    assert {f.stem for f in SQL_FOLDER.glob("*.sql")} == set(TEMPLATES)
    for _, fix in [*TEMPLATES.values(), DEFAULT]:
        assert "vendor" in fix
        # Words about changing data may appear only in a "Do not" sentence.
        advice = [s for s in fix.split(". ") if not s.startswith("Do not")]
        for word in ("merge", "delete", "edit", "keep one", "guess"):
            assert word not in " ".join(advice)


def test_prompt_requires_approval():
    assert "A person must approve it" in PROMPT


@pytest.mark.parametrize("made_up", ["9123456789", "P1234"])
def test_ai_reply_with_a_made_up_id_is_not_used(db, made_up):
    text = json.dumps({"explanation": "Why.", "suggested_fix": f"Use {made_up}."})
    reply = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))
    key = "missing_npi:medaccess_2026-12-01.csv"
    assert not explain_with_claude(db, key, client)
    row = db.execute("SELECT * FROM issues WHERE issue_key = ?", (key,)).fetchone()
    assert row["written_by"] == "template"
    assert row["suggested_fix"] == TEMPLATES["missing_npi"][1]


def test_ai_reply_may_repeat_ids_from_the_issue(db):
    text = json.dumps({"explanation": "Why.",
                       "suggested_fix": "Ask the vendor to verify D101 and D900 for 9000000002."})
    reply = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))
    assert explain_with_claude(db, "duplicate_prescriber:9000000002", client)
