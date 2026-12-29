"""Limit what the public demo can spend on Claude, and reuse answers already paid for.

Usage is shared by every visitor and kept in its own SQLite file, apart from review decisions.
It holds random session codes, times and Claude's answers. It never holds names or notes.
"""
import hashlib
import os
import sqlite3
import time
from contextlib import closing

from .explain import ask_claude, build_prompt, model_name, save_ai_text

HOUR, DAY = 3600, 24 * 3600
FAILED_WAIT = 600    # seconds before an issue can be tried again after a failure
RUNNING_WAIT = 120   # after this long, a request with no result counts as failed

TABLES = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY, session_id TEXT, answer_key TEXT, sent_at REAL, result TEXT
);
CREATE TABLE IF NOT EXISTS answers (
    answer_key TEXT PRIMARY KEY, explanation TEXT, suggested_fix TEXT
);
"""

KEPT = " The rule-based explanation is still shown."
MESSAGES = {
    "session": "You have used all the AI requests for this session." + KEPT,
    "hour": "The demo has reached its hourly AI limit. Please try again later." + KEPT,
    "day": "The demo has reached its daily AI limit. Please try again tomorrow." + KEPT,
    "running": "This issue is already being analyzed. Please try again in a minute." + KEPT,
    "failed": "AI analysis failed for this issue a short time ago. Please try again later." + KEPT,
    "unavailable": "AI analysis is unavailable right now." + KEPT,
}


def limit(name, default):
    """Read a limit from the app's settings. A missing or invalid value means the default."""
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


class Usage:
    def __init__(self, path):
        self.path = str(path)
        self.per_session = limit("AI_LIMIT_PER_SESSION", 3)
        self.per_hour = limit("AI_LIMIT_PER_HOUR", 10)
        self.per_day = limit("AI_LIMIT_PER_DAY", 25)

    def open(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.executescript(TABLES)
        return closing(db)

    def left_in_session(self, session_id):
        with self.open() as db:
            used = db.execute("SELECT COUNT(*) FROM requests WHERE session_id = ?",
                              (session_id,)).fetchone()[0]
        return max(0, self.per_session - used)

    def reserve(self, session_id, key, now=None):
        """Return (status, value).

        "saved" comes with an answer that costs nothing. "send" comes with a request number: the
        request is already counted, so visitors clicking at the same moment cannot pass a limit.
        Any other status is a key in MESSAGES, and nothing may be sent.
        """
        now = time.time() if now is None else now
        with self.open() as db, db:
            db.execute("BEGIN IMMEDIATE")  # one visitor at a time from here
            saved = db.execute("SELECT explanation, suggested_fix FROM answers WHERE answer_key = ?",
                               (key,)).fetchone()
            if saved:
                return "saved", saved
            last = db.execute("""SELECT sent_at, result FROM requests WHERE answer_key = ?
                                 ORDER BY id DESC LIMIT 1""", (key,)).fetchone()
            if last:
                age = now - last[0]
                if last[1] == "running" and age < RUNNING_WAIT:
                    return "running", None
                if age < FAILED_WAIT:
                    return "failed", None

            def used(where, value):
                return db.execute(f"SELECT COUNT(*) FROM requests WHERE {where}",
                                  (value,)).fetchone()[0]

            if used("session_id = ?", session_id) >= self.per_session:
                return "session", None
            if used("sent_at > ?", now - DAY) >= self.per_day:
                return "day", None
            if used("sent_at > ?", now - HOUR) >= self.per_hour:
                return "hour", None
            row = db.execute("""INSERT INTO requests (session_id, answer_key, sent_at, result)
                                VALUES (?, ?, ?, 'running')""", (session_id, key, now))
            return "send", row.lastrowid

    def finish(self, request_id, key, answer):
        """Record the result. Only answers that passed every check are saved for reuse."""
        with self.open() as db, db:
            db.execute("UPDATE requests SET result = ? WHERE id = ?",
                       ("answered" if answer else "failed", request_id))
            if answer:
                db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?)", (key, *answer))


def analyze(db, issue_key, usage, session_id, client=None):
    """Add AI text to one waiting issue. Return None if it worked, or a message for the visitor."""
    issue = db.execute("SELECT * FROM issues WHERE issue_key = ?", (issue_key,)).fetchone()
    if not issue or issue["decision"] != "waiting" or issue["written_by"] == "Claude":
        return None  # nothing to do, so nothing is spent
    # The same facts, instructions and model give the same key, whoever is asking.
    key = hashlib.sha256(f"{model_name()}\n{build_prompt(issue)}".encode()).hexdigest()
    try:
        status, value = usage.reserve(session_id, key)
        if status == "send":
            answer = ask_claude(issue, client)
            usage.finish(value, key, answer)
        elif status == "saved":
            answer = value
        else:
            return MESSAGES[status]
    except sqlite3.Error as error:  # if usage cannot be counted, nothing may be spent
        print(f"AI usage store failed: {type(error).__name__}")
        return MESSAGES["unavailable"]
    if not answer:
        return MESSAGES["unavailable"]
    save_ai_text(db, issue_key, answer)
    return None
