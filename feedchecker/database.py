"""Open the SQLite database and create its tables."""
import sqlite3

from .explain import DEFAULT, TEMPLATES

TABLES = """
CREATE TABLE IF NOT EXISTS records (
    vendor TEXT, file_name TEXT, line_number INTEGER,
    record_id TEXT, patient_id TEXT, prescriber_id TEXT,
    prescriber_npi TEXT, prescriber_name TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS schedule (
    file_name TEXT PRIMARY KEY, vendor TEXT, due_at TEXT, received_at TEXT
);
CREATE TABLE IF NOT EXISTS file_errors (file_name TEXT, vendor TEXT, problem TEXT);
CREATE TABLE IF NOT EXISTS issues (
    issue_key TEXT PRIMARY KEY,
    check_name TEXT, vendor TEXT, summary TEXT,
    explanation TEXT, suggested_fix TEXT, written_by TEXT,
    decision TEXT DEFAULT 'waiting',
    still_present INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS decisions (
    issue_key TEXT, decision TEXT, reviewer TEXT, note TEXT, decided_at TEXT
);
"""


def connect(path="feedchecker.db", any_thread=False):
    """any_thread is for a visitor's private database: Streamlit may use a new thread per click."""
    db = sqlite3.connect(path, check_same_thread=not any_thread)
    db.row_factory = sqlite3.Row
    db.executescript(TABLES)
    reset_old_ai_text(db)
    return db


def reset_old_ai_text(db):
    """One-time migration: put unreviewed AI text back to the rule-based text.

    AI text saved before the safety rules may contradict them. SQLite's user_version number
    records that this has run, so AI text generated afterwards is never reset.
    """
    if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    with db:  # save everything, or nothing if something fails
        db.execute("BEGIN IMMEDIATE")  # only one session can run this at a time
        if db.execute("PRAGMA user_version").fetchone()[0] >= 1:
            return  # another session finished it while this one waited
        old = db.execute("""SELECT issue_key, check_name FROM issues
                            WHERE written_by = 'Claude' AND decision = 'waiting'""").fetchall()
        for issue in old:
            explanation, fix = TEMPLATES.get(issue["check_name"], DEFAULT)
            db.execute("""UPDATE issues SET explanation = ?, suggested_fix = ?, written_by = 'template'
                          WHERE issue_key = ?""", (explanation, fix, issue["issue_key"]))
        db.execute("PRAGMA user_version = 1")
