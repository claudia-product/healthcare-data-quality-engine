# Summary of changes

Compared with the project files uploaded on December 28, 2026.

## Results

| | Before | After |
|---|---|---|
| Automated tests passing | 13 | 36 |
| Records | 104 | 104 |
| Issues | 8 | 8 |
| Vendors | 3 | 3 |

## Files changed

- `app.py`: "Explanation source" labels, "Generate AI analysis" button, "Missing Prescriber NPI"
  name, and one line stating the approval and data rules.
- `feedchecker/explain.py`: every rule-based recommendation asks for vendor verification. The AI
  prompt has the same rules. AI replies containing an ID that is not in the issue are not used.
- `feedchecker/checks.py`: issues waiting for review pick up new rule-based wording. AI-written
  and reviewed issues are left alone.
- `make_sample_data.py`: creates the MedAccess file and its test cases.
- `sample_data/medaccess_2026-12-01.csv`: NPIs now start with 9, so they are clearly made up.
- `tests/test_feedchecker.py`: two expected results updated for the generated MedAccess file.
- `tests/test_app.py`, `tests/test_data_integrity.py`: new tests.
- `docs/demo_script.md`, `README.md`: current numbers and safety rules.

## Not changed

SQL checks, vendor mappings, file loading, approvals, decision history and vendor counts.

## Not tested

The live Claude API. Tests use a stand-in reply.
