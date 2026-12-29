"""The web page: streamlit run app.py"""
import os
import secrets
import sqlite3
from pathlib import Path

import streamlit as st

from feedchecker.ai_limits import Usage, analyze
from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.load import load_folder
from feedchecker.review import decide

LABELS = {
    "missing_patient_id": "Missing patient ID",
    "missing_npi": "Missing Prescriber NPI",
    "duplicate_prescriber": "Duplicate prescriber",
    "repeated_record": "Repeated record",
    "late_file": "Late or missing file",
    "unreadable_file": "Unreadable file",
}
SOURCES = {"template": "Rule-based", "Claude": "AI-assisted"}
FOLDER = os.environ.get("FEED_FOLDER", Path(__file__).parent / "sample_data")

st.set_page_config(page_title="Healthcare Data Quality Engine")
st.title("Healthcare Data Quality Engine")
st.caption("Demo with made-up data. Do not load real patient information.")

state = st.session_state
state.setdefault("ai_session", secrets.token_hex(16))  # reset_demo keeps this, so limits still apply
state.setdefault("round", 0)  # part of each input's key, so a reset gives empty inputs

# Each visitor gets a private database in memory, so nobody sees anyone else's decisions.
# Setting FEED_DB keeps decisions in one file instead, shared by everyone who opens the page.
SHARED_DB = os.environ.get("FEED_DB")
if SHARED_DB:
    db = connect(SHARED_DB)
else:
    if "db" not in state:
        state.db = connect(":memory:", any_thread=True)
    db = state.db
usage = Usage(os.environ.get("AI_USAGE_DB", Path(__file__).parent / "ai_usage.db"))


def check_files():
    load_folder(db, FOLDER)
    run_checks(db)


def reset_demo():
    """Start this visitor again with the original sample data. Nobody else is affected."""
    state.pop("db").close()
    del state["checked"]
    state.round += 1


if "checked" not in state:
    check_files()
    state.checked = True
if st.button("Check files again"):
    check_files()
if not SHARED_DB:
    st.button("Reset Demo", on_click=reset_demo)
    st.caption("Your decisions and notes are private to this visit. "
               "Refreshing the page or selecting Reset Demo clears them.")

issues = db.execute(
    "SELECT * FROM issues WHERE still_present = 1 ORDER BY check_name, issue_key").fetchall()
waiting = [i for i in issues if i["decision"] == "waiting"]
records = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]

a, b, c = st.columns(3)
a.metric("Records checked", records)
b.metric("Issues found", len(issues))
c.metric("Waiting for review", len(waiting))

st.subheader("Issues by vendor")

vendor_counts = db.execute("""
    SELECT vendor, COUNT(*) AS issue_count
    FROM issues
    WHERE still_present = 1
    GROUP BY vendor
    ORDER BY issue_count DESC
""").fetchall()

st.dataframe([dict(row) for row in vendor_counts])

reviewer = st.text_input("Your name (needed to approve or reject)", key=f"reviewer{state.round}")
show = st.radio("Show", ["Waiting", "Reviewed", "All"], horizontal=True,
                key=f"show{state.round}")
shown = [i for i in issues
         if show == "All" or (i["decision"] == "waiting") == (show == "Waiting")]
st.caption("Every next step is a suggestion that a person must approve. Corrections come from the "
           "vendor. Never edit source records or guess an ID.")
ai_left = st.empty()


def show_ai_left():
    ai_left.caption(f"New AI requests left this session: {usage.left_in_session(state.ai_session)}. "
                    "Saved AI answers do not count.")


AI_ON = bool(os.environ.get("ANTHROPIC_API_KEY"))
if AI_ON:
    try:
        show_ai_left()
    except sqlite3.Error:
        AI_ON = False  # usage cannot be counted, so AI stays off
if not shown:
    st.info("Nothing to show here.")

for issue in shown:
    key = issue["issue_key"]
    with st.container(border=True):
        st.markdown(f"**{LABELS.get(issue['check_name'], issue['check_name'])}** · {issue['vendor']}")
        st.text(issue["summary"])
        st.text("Why it matters: " + issue["explanation"])
        st.text("Suggested next step: " + issue["suggested_fix"])
        source = SOURCES.get(issue["written_by"], issue["written_by"])
        st.caption(f"Explanation source: {source} · Decision: {issue['decision']}")
        if issue["decision"] != "waiting":
            continue
        note = st.text_input("Note (optional)", key=f"note{state.round}{key}")
        yes, no, ai = st.columns(3)
        no_name = not reviewer.strip()
        if yes.button("Approve next step", key="yes" + key, disabled=no_name):
            decide(db, key, "approved", reviewer, note)
            st.rerun()
        if no.button("Reject", key="no" + key, disabled=no_name):
            decide(db, key, "rejected", reviewer, note)
            st.rerun()
        if AI_ON and issue["written_by"] != "Claude":
            if ai.button("Generate AI analysis", key="ai" + key):
                problem = analyze(db, key, usage, state.ai_session)
                if not problem:
                    st.rerun()
                st.warning(problem)
                show_ai_left()  # a failed request counts too

with st.expander("Decision history"):
    history = db.execute("SELECT * FROM decisions ORDER BY decided_at DESC").fetchall()
    st.dataframe([dict(row) for row in history])
