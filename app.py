"""The web page: streamlit run app.py"""
import os
from pathlib import Path

import streamlit as st

from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.explain import explain_with_claude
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

db = connect(os.environ.get("FEED_DB", "feedchecker.db"))


def check_files():
    load_folder(db, FOLDER)
    run_checks(db)


if "checked" not in st.session_state:
    check_files()
    st.session_state.checked = True
if st.button("Check files again"):
    check_files()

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

reviewer = st.text_input("Your name (needed to approve or reject)")
show = st.radio("Show", ["Waiting", "Reviewed", "All"], horizontal=True)
shown = [i for i in issues
         if show == "All" or (i["decision"] == "waiting") == (show == "Waiting")]
st.caption("Every next step is a suggestion that a person must approve. Corrections come from the "
           "vendor. Never edit source records or guess an ID.")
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
        note = st.text_input("Note (optional)", key="note" + key)
        yes, no, ai = st.columns(3)
        no_name = not reviewer.strip()
        if yes.button("Approve next step", key="yes" + key, disabled=no_name):
            decide(db, key, "approved", reviewer, note)
            st.rerun()
        if no.button("Reject", key="no" + key, disabled=no_name):
            decide(db, key, "rejected", reviewer, note)
            st.rerun()
        if os.environ.get("ANTHROPIC_API_KEY") and issue["written_by"] != "Claude":
            if ai.button("Generate AI analysis", key="ai" + key):
                if explain_with_claude(db, key):
                    st.rerun()
                st.warning("Claude could not answer, so the standard text is still shown.")

with st.expander("Decision history"):
    history = db.execute("SELECT * FROM decisions ORDER BY decided_at DESC").fetchall()
    st.dataframe([dict(row) for row in history])
