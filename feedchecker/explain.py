"""Explain an issue in plain English, with Claude or with a fixed template.

Claude only writes text. It cannot change data or approve anything.
"""
import json
import os
import re

TEMPLATES = {
    "missing_npi": (
        "A missing NPI may prevent reliable prescriber identification.",
        "Ask the vendor to resend the affected records with verified prescriber NPIs. Do not guess the NPI."),
    "missing_patient_id": (
        "These records cannot be matched to a patient, so their case may stall.",
        "Ask the vendor to resend the listed lines with verified patient IDs. Do not guess the ID."),
    "duplicate_prescriber": (
        "One prescriber seems to be set up more than once, which can split their patients' history.",
        "Ask the vendor to confirm the correct prescriber ID and resend the affected records. "
        "Do not merge or edit source records directly."),
    "repeated_record": (
        "The vendor sent the same record more than once, so counts may be too high.",
        "Ask the vendor to verify which record is correct and send a corrected file. "
        "Do not delete or edit source records directly."),
    "late_file": (
        "Staff may be working from old information until this file is in.",
        "Ask the vendor to confirm the cause and when the complete file will arrive or did arrive."),
    "unreadable_file": (
        "Nothing from this file was loaded, so its records are missing from every check.",
        "Ask the vendor to confirm the file's format. Then update the mapping in vendors.json or "
        "request a corrected file. Do not edit the vendor's file directly."),
}
DEFAULT = (
    "This check found a problem.",
    "Ask the vendor to verify the affected records. Do not edit source records directly.")

PROMPT = """You help an operations team at a patient support program understand data problems.

Check that found it: {check}
What was found: {summary}

Reply with only a JSON object with two text fields:
"explanation": why this matters to the team, in one or two plain sentences.
"suggested_fix": one next step for a person to take to get a verified correction from the vendor.

Rules:
- Use only the facts above. Do not guess the cause.
- Recommend that the vendor confirm the problem and send a corrected file or record.
- Never recommend editing, merging or deleting source records directly.
- This is only a suggestion. A person must approve it, so never say it is approved or done.
- Never guess, infer or make up a patient ID or prescriber NPI, or suggest that anyone else do so."""


def invented_ids(text, facts):
    """IDs in the text, such as P1234 or a 10-digit NPI, that are not in the facts."""
    pattern = r"\b(?:\d{10}|[A-Z]{1,3}\d{3,})\b"
    return set(re.findall(pattern, text)) - set(re.findall(pattern, facts))


def explain_with_claude(db, issue_key, client=None):
    """Return True if Claude's text was saved. Otherwise the template text stays."""
    issue = db.execute("SELECT * FROM issues WHERE issue_key = ?", (issue_key,)).fetchone()
    try:
        if client is None:
            import anthropic
            client = anthropic.Anthropic(timeout=30)
        reply = client.messages.create(
            model=os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"),
            max_tokens=1000,
            messages=[{"role": "user", "content": PROMPT.format(
                check=issue["check_name"], summary=issue["summary"])}])
        text = "".join(part.text for part in reply.content if part.type == "text")
        answer = json.loads(text[text.index("{"):text.rindex("}") + 1])
        explanation, fix = answer["explanation"], answer["suggested_fix"]
        if not all(isinstance(x, str) and x.strip() for x in (explanation, fix)):
            raise ValueError("Claude's reply was missing text")
        if invented_ids(explanation + " " + fix, issue["summary"]):
            raise ValueError("Claude's reply included an ID that was not in the issue")
    except Exception as error:  # the page must keep working if the AI step fails
        print(f"Claude step skipped: {error}")
        return False
    with db:
        db.execute("""UPDATE issues SET explanation = ?, suggested_fix = ?, written_by = 'Claude'
                      WHERE issue_key = ?""", (explanation, fix, issue_key))
    return True
