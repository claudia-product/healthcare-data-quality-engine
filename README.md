# Healthcare Data Quality Engine

A small tool that checks daily vendor files for a patient support program. It finds missing
patient IDs, missing prescriber NPIs, duplicate prescribers, repeated records and late files, explains each one in
plain English, and lets a person approve or reject the next step.

This is a personal learning project. The customer, vendors and data are all made up.

Built with Python, SQL (SQLite), Streamlit and the Claude API.

## Who built what

Claude wrote this first version: the code, tests, sample data and documents.

I am building these features on top of it myself:

- [x] A SQL check for records with no prescriber NPI
- [x] Issue counts by vendor on the web page
- [x] A third vendor with its own column names
- [x] MedAccess integration using configurable schema mapping without modifying core ingestion logic

Claude also wrote the public demo safeguards described below, from my requirements and with my
approval of the plan.

All 74 automated tests pass.

## How it works

1. **Load.** Each vendor names its columns differently. `vendors.json` maps them to one format.
2. **Check.** Each file in `sql/` is one check. Adding a check means adding a file.
3. **Explain.** Every issue starts with a standard explanation. Claude can write a more specific one.
4. **Review.** A person approves or rejects the next step. Each decision is saved with a name and time.

## Where the AI stops

- Claude only writes text. It cannot change data or approve anything.
- It is sent the issue summary only: file names, line numbers, record IDs, and prescriber IDs
  and NPIs. It is never sent patient IDs.
- If Claude is unavailable or replies badly, the standard explanation stays.
- A reply containing a patient ID, prescriber ID or NPI that is not in the issue is not used.
- Every recommendation asks for a verified correction from the vendor, and a person must approve it.
- Approving records a decision. The tool never edits vendor files.

## Public demo safeguards

**Private visits.** Each visitor gets a private copy of the sample data in memory. Approvals,
rejections and notes are never shown to other visitors. **Reset Demo** restores the original data
and review status for that visitor only. Refreshing the page also starts again.

**AI limits.** These cover requests to Claude, including ones that fail:

| Limit | Default | Setting |
|---|---|---|
| Each session | 3 | `AI_LIMIT_PER_SESSION` |
| All visitors, any 60 minutes | 10 | `AI_LIMIT_PER_HOUR` |
| All visitors, any 24 hours | 25 | `AI_LIMIT_PER_DAY` |

- An answer that passes the safety checks is saved and reused for every visitor, at no extra cost.
- After a failed request, that issue waits 10 minutes before anyone can try it again.
- At a limit, or if Claude is unavailable, the rule-based explanation stays.
- Reset Demo does not restore AI requests. Setting a limit to 0 stops new requests.
- The API key stays on the server. It is not shown on the page or written to the app's log.

## Run it

You need Python 3.10 or newer. In a terminal, from this folder:

Mac or Linux:

    python3 -m venv .venv
    source .venv/bin/activate

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\Activate.ps1

Then, on any system:

    pip install -r requirements.txt
    pytest
    streamlit run app.py

For a quick list in the terminal instead, use `python run.py`.

The Claude step is optional. To turn it on, set `ANTHROPIC_API_KEY` before starting the page.
Never commit the key. On Streamlit Community Cloud, save it in the app's Secrets settings. API use
is billed separately.

To keep decisions between visits when running it yourself, set `FEED_DB` to a file name such as
`feedchecker.db`. Everyone who opens that copy then shares the same decisions, and Reset Demo is
hidden. Do not set it for a public demo.

## Known limits

- There is no login, and reviewer names are typed in, not verified. Use it with made-up data only.
- In the public demo, decisions last only for the visit.
- AI usage is counted in a local file (`ai_usage.db`). Many free hosts erase it when the app
  restarts, which resets the limits. Set a spending limit in the Anthropic account as well.
- If a fixed issue comes back exactly as before, it keeps its earlier decision.
- It checks data quality only. It makes no clinical decisions.

## Documents

- [Customer brief](docs/customer_brief.md)
- [Handoff guide](docs/handoff_guide.md)
- [Two-minute demo script](docs/demo_script.md)
- [Code walkthrough and practice tasks](docs/walkthrough.md)
