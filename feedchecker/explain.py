"""Explain an issue in plain English, with Claude or with a fixed template.

Claude only writes text. It cannot change data or approve anything.
"""
import json
import os

TEMPLATES = {
    "missing_npi": (
        "A missing NPI may prevent reliable prescriber identification.",
        "Ask the vendor to resend the affected records with verified prescriber NPIs. Do not guess the NPI."),
    "missing_patient_id": (
        "These records cannot be matched to a patient, so their case may stall.",
        "Ask the vendor to resend the listed lines with patient IDs. Do not guess the ID."),
    "duplicate_prescriber": (
        "One prescriber seems to be set up more than once, which can split their patients' history.",
        "Ask the data owner which ID to keep, then merge the others into it."),
    "repeated_record": (
        "The vendor sent the same record more than once, so counts may be too high.",
        "Confirm the copies match, keep one, and tell the vendor."),
    "late_file": (
        "Staff may be working from old information until this file is in.",
        "Contact the vendor for a cause and a new arrival time."),
    "unreadable_file": (
        "Nothing from this file was loaded, so its records are missing from every check.",
        "Compare the file's columns with vendors.json, then fix the mapping or ask for a new file."),
}

PROMPT = """You help an operations team at a patient support program understand data problems.

Check that found it: {check}
What was found: {summary}

Reply with only a JSON object with two text fields:
"explanation": why this matters to the team, in one or two plain sentences.
"suggested_fix": one next step for a person to take.
Use only the facts above. Do not guess the cause or any missing ID."""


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
    except Exception as error:  # the page must keep working if the AI step fails
        print(f"Claude step skipped: {error}")
        return False
    with db:
        db.execute("""UPDATE issues SET explanation = ?, suggested_fix = ?, written_by = 'Claude'
                      WHERE issue_key = ?""", (explanation, fix, issue_key))
    return True
