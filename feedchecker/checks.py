"""Run every SQL check and keep one list of issues."""
from datetime import datetime
from pathlib import Path

from .explain import DEFAULT, TEMPLATES

SQL_FOLDER = Path(__file__).parent.parent / "sql"


def run_checks(db, now=None):
    """Each .sql file in sql/ is one check. Decisions already made are kept."""
    now = now or datetime.now().strftime("%Y-%m-%d %H:%M")
    with db:
        db.execute("UPDATE issues SET still_present = 0")
        for sql_file in sorted(SQL_FOLDER.glob("*.sql")):
            check = sql_file.stem
            for row in db.execute(sql_file.read_text(), {"now": now}).fetchall():
                save_issue(db, check, row)
    return db.execute("SELECT COUNT(*) FROM issues WHERE still_present = 1").fetchone()[0]


def save_issue(db, check, row):
    key = f"{check}:{row['issue_id']}"
    explanation, fix = TEMPLATES.get(check, DEFAULT)
    old = db.execute("SELECT summary FROM issues WHERE issue_key = ?", (key,)).fetchone()
    if old and old["summary"] == row["summary"]:
        db.execute("UPDATE issues SET still_present = 1 WHERE issue_key = ?", (key,))
        # Show the latest rule-based wording, but never change AI text or a reviewed issue.
        db.execute("""UPDATE issues SET explanation = ?, suggested_fix = ?
                      WHERE issue_key = ? AND written_by = 'template' AND decision = 'waiting'""",
                   (explanation, fix, key))
        return
    # New issue, or its facts changed: it needs a fresh look from a person.
    db.execute(
        """INSERT OR REPLACE INTO issues
           (issue_key, check_name, vendor, summary, explanation, suggested_fix, written_by)
           VALUES (?, ?, ?, ?, ?, ?, 'template')""",
        (key, check, row["vendor"], row["summary"], explanation, fix))
