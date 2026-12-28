# Code walkthrough and practice tasks

Read the files in this order. Each is short.

1. `sample_data/`: open two vendor files and compare their column names.
2. `vendors.json`: see how those names are matched up.
3. `feedchecker/load.py`: reads each file into the `records` table.
4. `sql/`: the five checks. Start with `missing_patient_id.sql`.
5. `feedchecker/checks.py`: runs the checks and keeps past decisions.
6. `feedchecker/explain.py`: the Claude step and its fallback.
7. `feedchecker/review.py`: saves a person's decision.
8. `app.py`: the web page.

## Questions to answer without help

- What happens if a vendor renames a column?
- Why does an approved issue go back to waiting when its facts change?
- What does `HAVING` do in `duplicate_prescriber.sql`, and why not `WHERE`?
- What is sent to Claude, and what is not?
- What happens if Claude's reply is not valid JSON?

## Practice tasks

**1. Missing NPI check.** Copy `missing_patient_id.sql` to `missing_npi.sql` and change it to look at
`prescriber_npi`. Blank one NPI in a sample file to test it. Then add its text to `TEMPLATES` in
`explain.py`, its label to `app.py`, and a test.

**2. Issues by vendor.** Write a query that counts current issues for each vendor. Show it on the
page with `st.dataframe`.

**3. A third vendor.** Invent one with new column names. Add it to `vendors.json`, then to the sample
data. The test that expects exactly 101 records will fail. Work out why, and update it.
