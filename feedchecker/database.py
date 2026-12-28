"""Open the SQLite database and create its tables."""
import sqlite3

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


def connect(path="feedchecker.db"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(TABLES)
    return db
