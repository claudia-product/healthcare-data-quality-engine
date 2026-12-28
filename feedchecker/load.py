"""Read vendor files into one table, whatever column names each vendor uses."""
import csv
import json
from pathlib import Path

VENDORS_FILE = Path(__file__).parent.parent / "vendors.json"
FIELDS = ["record_id", "patient_id", "prescriber_id", "prescriber_npi",
          "prescriber_name", "status"]


def load_folder(db, folder):
    """Replace the loaded data with what is in the folder now."""
    folder = Path(folder)
    vendors = json.loads(VENDORS_FILE.read_text())
    with db:  # save everything, or nothing if something fails
        for table in ("records", "schedule", "file_errors"):
            db.execute(f"DELETE FROM {table}")
        with open(folder / "schedule.csv", newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                db.execute("INSERT INTO schedule VALUES (?, ?, ?, ?)",
                           (row["file_name"], row["vendor"], row["due_at"], row["received_at"]))
        for path in sorted(folder.glob("*.csv")):
            if path.name != "schedule.csv":
                load_file(db, path, vendors)


def load_file(db, path, vendors):
    vendor = path.name.split("_")[0]
    if vendor not in vendors:
        add_error(db, path, vendor, "No column mapping for this vendor in vendors.json")
        return
    columns = vendors[vendor]
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            missing = [columns[x] for x in FIELDS if columns[x] not in (reader.fieldnames or [])]
            if missing:
                add_error(db, path, vendor, "Missing columns: " + ", ".join(missing))
                return
            rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        add_error(db, path, vendor, "The file could not be read as a CSV")
        return
    for line_number, row in enumerate(rows, start=2):  # line 1 is the header
        values = [(row[columns[x]] or "").strip() for x in FIELDS]
        db.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (vendor, path.name, line_number, *values))


def add_error(db, path, vendor, problem):
    db.execute("INSERT INTO file_errors VALUES (?, ?, ?)", (path.name, vendor, problem))
