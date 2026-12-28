"""Check the files from the command line: python run.py [folder]"""
import sys

from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.load import load_folder

folder = sys.argv[1] if len(sys.argv) > 1 else "sample_data"
db = connect()
load_folder(db, folder)
count = run_checks(db)
records = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]
print(f"Checked {records} records. Found {count} issues.\n")
for issue in db.execute("SELECT * FROM issues WHERE still_present = 1 ORDER BY check_name, issue_key"):
    print(f"[{issue['decision']}] {issue['check_name']}: {issue['summary']}")
