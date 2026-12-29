"""Check what a reviewer sees on the page. No real API key or network is used."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import make_sample_data
from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.explain import TEMPLATES

ROOT = Path(__file__).parent.parent
FAKE_KEY = "not-a-real-key"


@pytest.fixture
def page(tmp_path, monkeypatch):
    """The page with freshly generated sample data, and its database path."""
    feeds = tmp_path / "feeds"
    make_sample_data.main(feeds)
    monkeypatch.setenv("FEED_FOLDER", str(feeds))
    monkeypatch.setenv("FEED_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("AI_USAGE_DB", str(tmp_path / "usage.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30), tmp_path / "test.db"


def use_fake_claude(monkeypatch, create):
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr("anthropic.Anthropic", lambda **_: SimpleNamespace(
        messages=SimpleNamespace(create=create)))


def words(app):
    parts = [*app.markdown, *app.text, *app.caption, *app.warning]
    return "\n".join(p.value for p in parts)


def buttons(app, label):
    return [b for b in app.button if b.label == label]


def test_rule_based_wording_and_no_ai_button_without_a_key(page):
    app = page[0].run()
    assert not app.exception
    assert "Explanation source: Rule-based" in words(app)
    assert "Written by" not in words(app)
    assert not buttons(app, "Generate AI analysis")


def test_missing_npi_has_a_readable_name_but_keeps_its_identifier(page):
    app = page[0].run()
    assert "Missing Prescriber NPI" in words(app)
    assert "missing_npi" not in words(app)
    row = connect(page[1]).execute(
        "SELECT issue_key FROM issues WHERE check_name = 'missing_npi'").fetchone()
    assert row["issue_key"] == "missing_npi:medaccess_2026-12-01.csv"


def test_ai_analysis_is_labelled_and_still_needs_approval(page, monkeypatch):
    sent = {}

    def create(**request):
        sent.update(request)
        text = json.dumps({"explanation": "Why.", "suggested_fix": "Ask the vendor."})
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])

    use_fake_claude(monkeypatch, create)
    app = page[0].run()
    buttons(app, "Generate AI analysis")[0].click().run()
    assert "Explanation source: AI-assisted · Decision: waiting" in words(app)
    assert FAKE_KEY not in words(app)

    prompt = sent["messages"][0]["content"]
    assert "verified correction from the vendor" in prompt
    assert "Never recommend editing, merging or deleting source records" in prompt
    assert "Never guess, infer or make up a patient ID or prescriber NPI" in prompt


def test_rule_based_text_stays_when_the_ai_call_fails(page, monkeypatch):
    def create(**_):
        raise RuntimeError("service unavailable")

    use_fake_claude(monkeypatch, create)
    app = page[0].run()
    buttons(app, "Generate AI analysis")[0].click().run()
    assert app.warning
    assert "AI-assisted" not in words(app)


def test_approval_and_history_still_work(page):
    app = page[0].run()
    assert all(b.disabled for b in buttons(app, "Approve next step"))
    app.text_input[0].set_value("Test Reviewer").run()
    buttons(app, "Approve next step")[0].click().run()
    rows = connect(page[1]).execute("SELECT decision, reviewer FROM decisions").fetchall()
    assert [tuple(r) for r in rows] == [("approved", "Test Reviewer")]


def test_vendor_counts_still_show(page):
    app = page[0].run()
    assert "Issues by vendor" in [h.value for h in app.subheader]
    table = app.dataframe[0].value
    issues = connect(page[1]).execute(
        "SELECT COUNT(*) FROM issues WHERE still_present = 1").fetchone()[0]
    assert table["issue_count"].sum() == issues


def test_new_wording_reaches_waiting_issues_but_not_ai_or_reviewed_ones(page):
    page[0].run()
    db = connect(page[1])
    keys = [r[0] for r in db.execute("SELECT issue_key FROM issues ORDER BY issue_key LIMIT 3")]
    db.execute("UPDATE issues SET suggested_fix = 'old text'")
    db.execute("UPDATE issues SET written_by = 'Claude' WHERE issue_key = ?", (keys[1],))
    db.execute("UPDATE issues SET decision = 'approved' WHERE issue_key = ?", (keys[2],))
    db.commit()
    run_checks(db)
    fixes = dict(db.execute("SELECT issue_key, suggested_fix FROM issues").fetchall())
    assert fixes[keys[0]] == TEMPLATES[keys[0].split(":")[0]][1]
    assert fixes[keys[1]] == fixes[keys[2]] == "old text"


def test_page_states_the_approval_and_data_rules(page):
    text = words(page[0].run())
    assert "a person must approve" in text
    assert "Never edit source records or guess an ID" in text
