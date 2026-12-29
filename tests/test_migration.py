"""Check the one-time reset of AI text saved before the safety rules."""
import json
from types import SimpleNamespace

import make_sample_data
from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.explain import TEMPLATES, explain_with_claude
from feedchecker.load import load_folder
from feedchecker.review import decide

NOW = "2026-12-04 09:00"
WAITING = "duplicate_prescriber:9000000002"
APPROVED = "repeated_record:northpharm:NO-02-001"
REJECTED = "missing_npi:medaccess_2026-12-01.csv"


def issue(db, key):
    return tuple(db.execute("""SELECT explanation, suggested_fix, written_by, decision
                               FROM issues WHERE issue_key = ?""", (key,)).fetchone())


def new_ai_text(db, key):
    text = json.dumps({"explanation": "New.", "suggested_fix": "Ask the vendor."})
    reply = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))
    assert explain_with_claude(db, key, client)


def test_old_ai_text_is_reset_once_and_reviews_are_kept(tmp_path):
    # Build a database as it was before the migration, with old AI text in it.
    path = tmp_path / "old.db"
    make_sample_data.main(tmp_path / "feeds")
    db = connect(path)
    load_folder(db, tmp_path / "feeds")
    run_checks(db, NOW)
    with db:
        db.execute("UPDATE issues SET explanation = 'Old.', suggested_fix = 'Merge them.', "
                   "written_by = 'Claude' WHERE issue_key IN (?, ?, ?)",
                   (WAITING, APPROVED, REJECTED))
    decide(db, APPROVED, "approved", "Reviewer One", "Checked with vendor")
    decide(db, REJECTED, "rejected", "Reviewer Two", "Not needed")
    db.execute("PRAGMA user_version = 0")
    history = [tuple(r) for r in db.execute("SELECT * FROM decisions")]
    db.close()

    # Opening it runs the migration.
    db = connect(path)
    assert issue(db, WAITING) == (*TEMPLATES["duplicate_prescriber"], "template", "waiting")
    assert issue(db, APPROVED) == ("Old.", "Merge them.", "Claude", "approved")
    assert issue(db, REJECTED) == ("Old.", "Merge them.", "Claude", "rejected")
    assert [tuple(r) for r in db.execute("SELECT * FROM decisions")] == history
    assert db.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 8

    # New AI text survives reopening the database and checking the files again.
    new_ai_text(db, WAITING)
    db.close()
    db = connect(path)
    run_checks(db, NOW)
    assert issue(db, WAITING) == ("New.", "Ask the vendor.", "Claude", "waiting")


def test_ai_text_in_a_new_database_is_never_reset(tmp_path):
    path = tmp_path / "new.db"
    make_sample_data.main(tmp_path / "feeds")
    db = connect(path)
    load_folder(db, tmp_path / "feeds")
    run_checks(db, NOW)
    new_ai_text(db, WAITING)
    db.close()
    assert issue(connect(path), WAITING)[2] == "Claude"
