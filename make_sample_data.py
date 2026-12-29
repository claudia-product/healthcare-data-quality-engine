"""Create made-up vendor files with known problems planted in them.

Nothing here is real. The NPIs start with 9, which real ones never do.
"""
import csv
import json
import random
from pathlib import Path

from feedchecker.load import FIELDS

DAYS = ["2026-12-01", "2026-12-02", "2026-12-03"]
FOLDER = Path(__file__).parent / "sample_data"
VENDORS = json.loads((Path(__file__).parent / "vendors.json").read_text())
DOCTORS = [
    ("D100", "9000000001", "Dr. Ada Example"),
    ("D101", "9000000002", "Dr. Ben Sample"),
    ("D102", "9000000003", "Dr. Cora Test"),
    ("D103", "9000000004", "Dr. Dev Placeholder"),
]
# A small third feed: one clean record, one with no NPI and one with no patient ID.
MEDACCESS_FILE = "medaccess_2026-12-01.csv"
MEDACCESS_ROWS = [
    ("MA001", "M9001", "PR901", "9000000011", "Dr Test One", "Active"),
    ("MA002", "M9002", "PR902", "", "Dr Test Two", "Pending"),
    ("MA003", "", "PR903", "9000000013", "Dr Test Three", "Active"),
]
STATUSES = ["enrolled", "benefits check", "approved", "shipped"]


def make_rows(vendor, day, rng):
    prefix = vendor[:2].upper()
    rows = []
    for n in range(1, 21):
        doctor_id, npi, name = rng.choice(DOCTORS)
        rows.append({
            "record_id": f"{prefix}-{day[-2:]}-{n:03}",
            "patient_id": f"P{rng.randint(1000, 1999)}",
            "prescriber_id": doctor_id,
            "prescriber_npi": npi,
            "prescriber_name": name,
            "status": rng.choice(STATUSES),
        })
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main(folder=FOLDER):
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    rng = random.Random(7)  # same "random" data every time
    schedule = []
    for vendor in ("northpharm", "carebridge"):
        columns = VENDORS[vendor]
        for day in DAYS:
            name = f"{vendor}_{day}.csv"
            received = f"{day} 07:40"
            rows = make_rows(vendor, day, rng)

            # Planted problems
            if name == "northpharm_2026-12-01.csv":
                rows[3]["patient_id"] = ""
                rows[11]["patient_id"] = "   "
            if name == "carebridge_2026-12-02.csv":
                rows[5]["patient_id"] = ""
                rows[7].update(prescriber_id="D900", prescriber_npi="9000000002",
                               prescriber_name="Dr. B. Sample")
            if name == "northpharm_2026-12-02.csv":
                rows.append(dict(rows[0]))
                received = f"{day} 11:15"
            if name == "carebridge_2026-12-03.csv":
                received = ""  # this file never arrived

            schedule.append({"file_name": name, "vendor": vendor,
                             "due_at": f"{day} 08:00", "received_at": received})
            if received:
                # Save with the column names this vendor uses
                write_csv(folder / name,
                          [{columns[key]: value for key, value in row.items()} for row in rows])

    headings = [VENDORS["medaccess"][field] for field in FIELDS]
    write_csv(folder / MEDACCESS_FILE, [dict(zip(headings, row)) for row in MEDACCESS_ROWS])
    schedule.append({"file_name": MEDACCESS_FILE, "vendor": "medaccess",
                     "due_at": "2026-12-01 08:00", "received_at": "2026-12-01 07:45"})
    write_csv(folder / "schedule.csv", schedule)


if __name__ == "__main__":
    main()
    print(f"Sample files written to {FOLDER}")
