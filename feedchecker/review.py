"""Record a person's decision on an issue. This never edits vendor data."""
from datetime import datetime


def decide(db, issue_key, decision, reviewer, note=""):
    if decision not in ("approved", "rejected"):
        raise ValueError("Decision must be approved or rejected")
    if not reviewer.strip():
        raise ValueError("A reviewer name is required")
    with db:
        changed = db.execute("UPDATE issues SET decision = ? WHERE issue_key = ?",
                             (decision, issue_key)).rowcount
        if not changed:
            raise ValueError("No such issue")
        db.execute("INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                   (issue_key, decision, reviewer.strip(), note.strip(),
                    datetime.now().strftime("%Y-%m-%d %H:%M")))
