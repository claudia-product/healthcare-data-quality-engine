"""Check the public demo safeguards. No real API key or network is used."""
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import make_sample_data
from feedchecker.ai_limits import DAY, FAILED_WAIT, HOUR, MESSAGES, RUNNING_WAIT, Usage, analyze
from feedchecker.checks import run_checks
from feedchecker.database import connect
from feedchecker.explain import TEMPLATES
from feedchecker.load import load_folder
from feedchecker.review import decide

ROOT = Path(__file__).parent.parent
FAKE_KEY = "not-a-real-key"
GOOD = json.dumps({"explanation": "AI reason.", "suggested_fix": "Ask the vendor."})


class FakeClaude:
    """Stands in for the Claude API and counts the requests it gets."""

    def __init__(self, reply=GOOD):
        self.reply, self.calls, self.options = reply, 0, None
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **_):
        self.calls += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.reply)])

    def __call__(self, **options):  # stands in for anthropic.Anthropic(...)
        self.options = options
        return self


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    make_sample_data.main(tmp_path / "feeds")
    monkeypatch.setenv("FEED_FOLDER", str(tmp_path / "feeds"))
    monkeypatch.setenv("AI_USAGE_DB", str(tmp_path / "usage.db"))
    for name in ("FEED_DB", "ANTHROPIC_API_KEY", "CLAUDE_MODEL", "AI_LIMIT_PER_SESSION",
                 "AI_LIMIT_PER_HOUR", "AI_LIMIT_PER_DAY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def usage(tmp_path):
    return Usage(tmp_path / "usage.db")


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setattr("anthropic.Anthropic", fake)
    return fake


def visit():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not app.exception
    return app


def click(app, label, n=0):
    [b for b in app.button if b.label == label][n].click().run()
    assert not app.exception


def words(app):
    return "\n".join(p.value for p in [*app.markdown, *app.text, *app.caption, *app.warning])


def waiting(app):
    return app.metric[2].value


def history(app):
    return app.dataframe[-1].value


def new_db(tmp_path):
    db = connect(":memory:")
    load_folder(db, tmp_path / "feeds")
    run_checks(db, "2026-12-04 09:00")
    return db


def issue_keys(db):
    return [r[0] for r in db.execute("SELECT issue_key FROM issues ORDER BY issue_key")]


# Visitor sessions

def test_one_visitors_decisions_and_notes_do_not_reach_another():
    first, second = visit(), visit()
    first.text_input[0].set_value("Visitor One").run()
    first.text_input[1].set_value("Private note").run()
    click(first, "Approve next step")
    click(first, "Reject")
    assert waiting(first) == "6"
    assert sorted(history(first)["decision"]) == ["approved", "rejected"]
    assert "Private note" in list(history(first)["note"])

    second.run()
    for other in (second, visit()):  # one already open, and one opened afterwards
        assert waiting(other) == "8"
        assert history(other).empty
        assert other.text_input[0].value == ""


def test_checking_files_again_keeps_this_visitors_decisions():
    app = visit()
    app.text_input[0].set_value("Visitor").run()
    click(app, "Approve next step")
    click(app, "Check files again")
    assert waiting(app) == "7"
    assert len(history(app)) == 1


def test_reset_restores_this_visitor_only():
    first, second = visit(), visit()
    for app in (first, second):
        app.text_input[0].set_value("Visitor").run()
        click(app, "Approve next step")
    first.text_input[1].set_value("Unsaved note").run()
    first.radio[0].set_value("All").run()
    click(first, "Reset Demo")
    assert [m.value for m in first.metric] == ["104", "8", "8"]
    assert history(first).empty
    assert all(t.value == "" for t in first.text_input)
    assert first.radio[0].value == "Waiting"

    second.run()
    assert waiting(second) == "7"
    assert len(history(second)) == 1


def test_reset_removes_ai_text_but_does_not_restore_ai_requests(claude):
    app = visit()
    assert "left this session: 3" in words(app)
    click(app, "Generate AI analysis")
    assert "AI-assisted" in words(app)
    click(app, "Reset Demo")
    assert "AI-assisted" not in words(app)
    assert "left this session: 2" in words(app)


def test_a_shared_file_can_still_be_used_and_has_no_reset(tmp_path, monkeypatch):
    monkeypatch.setenv("FEED_DB", str(tmp_path / "shared.db"))
    app = visit()
    app.text_input[0].set_value("Analyst").run()
    click(app, "Approve next step")
    assert waiting(visit()) == "7"
    assert "Reset Demo" not in [b.label for b in app.button]


# AI limits

def test_default_limits(usage):
    assert (usage.per_session, usage.per_hour, usage.per_day) == (3, 10, 25)


@pytest.mark.parametrize("value, expected", [("7", 7), ("0", 0), ("-4", 0), ("lots", 3), ("", 3)])
def test_limits_can_be_changed_and_bad_values_are_safe(monkeypatch, tmp_path, value, expected):
    monkeypatch.setenv("AI_LIMIT_PER_SESSION", value)
    assert Usage(tmp_path / "x.db").per_session == expected


def test_session_limit(usage):
    assert [usage.reserve("a", f"k{n}", now=0)[0] for n in range(4)] == ["send"] * 3 + ["session"]
    assert usage.left_in_session("a") == 0
    assert usage.reserve("a", "k9", now=DAY * 2)[0] == "session"
    assert usage.reserve("b", "k9", now=0)[0] == "send"


def test_hourly_limit_covers_all_visitors(usage):
    results = [usage.reserve(f"visitor{n}", f"k{n}", now=0)[0] for n in range(11)]
    assert results == ["send"] * 10 + ["hour"]
    assert usage.reserve("later", "k99", now=HOUR + 1)[0] == "send"


def test_daily_limit_covers_all_visitors(usage):
    usage.per_hour = 1000
    results = [usage.reserve(f"visitor{n}", f"k{n}", now=0)[0] for n in range(26)]
    assert results == ["send"] * 25 + ["day"]
    assert usage.reserve("later", "k99", now=DAY - 1)[0] == "day"
    assert usage.reserve("later", "k99", now=DAY + 1)[0] == "send"


def test_limits_are_kept_when_the_app_reopens_the_file(tmp_path):
    for n in range(10):
        Usage(tmp_path / "usage.db").reserve(f"v{n}", f"k{n}", now=0)
    assert Usage(tmp_path / "usage.db").reserve("new", "new", now=0)[0] == "hour"


def test_visitors_clicking_at_once_cannot_pass_the_limit(usage):
    with ThreadPoolExecutor(20) as pool:
        results = list(pool.map(lambda n: usage.reserve(f"v{n}", f"k{n}", now=0)[0], range(20)))
    assert results.count("send") == 10


def test_visitors_clicking_the_same_issue_at_once_send_one_request(usage):
    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(lambda n: usage.reserve(f"v{n}", "same", now=0)[0], range(10)))
    assert results.count("send") == 1
    assert results.count("running") == 9


def test_an_unfinished_request_does_not_block_an_issue_for_ever(usage):
    usage.reserve("a", "k", now=0)
    assert usage.reserve("b", "k", now=RUNNING_WAIT - 1)[0] == "running"
    assert usage.reserve("b", "k", now=RUNNING_WAIT + 1)[0] == "failed"
    assert usage.reserve("b", "k", now=FAILED_WAIT + 1)[0] == "send"


# Reuse and fallback

def test_a_saved_answer_is_reused_for_other_visitors_at_no_cost(claude):
    first, second = visit(), visit()
    click(first, "Generate AI analysis")
    second.run()
    assert "AI-assisted" not in words(second)  # only shown to visitors who ask
    click(second, "Generate AI analysis")
    assert "AI-assisted" in words(second)
    assert "left this session: 3" in words(second)
    assert claude.calls == 1


def test_saved_answers_still_work_when_the_limit_is_reached(usage, tmp_path):
    fake = FakeClaude()
    key = issue_keys(new_db(tmp_path))[0]
    assert analyze(new_db(tmp_path), key, usage, "a", fake) is None
    usage.per_session = usage.per_hour = usage.per_day = 0
    assert analyze(new_db(tmp_path), key, usage, "b", fake) is None
    assert fake.calls == 1


def test_changed_facts_get_a_new_answer(usage, tmp_path):
    fake, db = FakeClaude(), new_db(tmp_path)
    key = issue_keys(db)[0]
    analyze(db, key, usage, "a", fake)
    db.execute("UPDATE issues SET summary = 'Different facts', written_by = 'template'")
    analyze(db, key, usage, "a", fake)
    assert fake.calls == 2


@pytest.mark.parametrize("reply", [
    RuntimeError("down"), "not json",
    json.dumps({"explanation": "Why.", "suggested_fix": "Use P9999."})])
def test_failures_count_wait_and_keep_rule_based_text(usage, tmp_path, reply):
    fake, db = FakeClaude(reply), new_db(tmp_path)
    key = issue_keys(db)[0]
    assert analyze(db, key, usage, "a", fake) == MESSAGES["unavailable"]
    assert analyze(db, key, usage, "b", fake) == MESSAGES["failed"]
    assert fake.calls == 1
    assert usage.left_in_session("a") == 2
    row = db.execute("SELECT * FROM issues WHERE issue_key = ?", (key,)).fetchone()
    assert (row["explanation"], row["suggested_fix"]) == TEMPLATES[row["check_name"]]
    assert row["written_by"] == "template"


def test_page_keeps_rule_based_text_at_the_limit_and_reviews_still_work(claude, monkeypatch):
    monkeypatch.setenv("AI_LIMIT_PER_SESSION", "1")
    app = visit()
    click(app, "Generate AI analysis")
    click(app, "Generate AI analysis")  # the next issue
    assert MESSAGES["session"] in words(app)
    assert claude.calls == 1
    assert words(app).count("Explanation source: Rule-based") == 7
    app.text_input[0].set_value("Visitor").run()
    click(app, "Approve next step")
    assert waiting(app) == "7"


def test_nothing_is_sent_for_a_reviewed_issue(usage, tmp_path):
    fake, db = FakeClaude(), new_db(tmp_path)
    key = issue_keys(db)[0]
    decide(db, key, "approved", "Reviewer")
    analyze(db, key, usage, "a", fake)
    assert fake.calls == 0


def test_nothing_is_sent_if_usage_cannot_be_counted(claude, monkeypatch, tmp_path):
    broken = tmp_path / "no_such_folder" / "usage.db"
    fake, db = FakeClaude(), new_db(tmp_path)
    assert analyze(db, issue_keys(db)[0], Usage(broken), "a", fake) == MESSAGES["unavailable"]
    assert fake.calls == 0
    monkeypatch.setenv("AI_USAGE_DB", str(broken))
    app = visit()  # the page still opens, without the AI button
    assert "Generate AI analysis" not in [b.label for b in app.button]


# Credentials and privacy

def test_one_click_sends_one_request(claude):
    click(visit(), "Generate AI analysis")
    assert claude.options["max_retries"] == 0


def test_key_is_never_shown_or_logged(claude, capfd):
    claude.reply = RuntimeError(f"rejected key {FAKE_KEY}")
    app = visit()
    click(app, "Generate AI analysis")
    assert claude.calls == 1
    assert "left this session: 2" in words(app)
    assert FAKE_KEY not in words(app)
    assert FAKE_KEY not in "".join(capfd.readouterr())


def test_usage_file_holds_no_names_notes_or_key(claude, tmp_path):
    app = visit()
    app.text_input[0].set_value("Visitor Name").run()
    app.text_input[1].set_value("Private note").run()
    click(app, "Generate AI analysis")
    saved = (tmp_path / "usage.db").read_bytes()
    assert b"AI reason." in saved
    for private in ("Visitor Name", "Private note", FAKE_KEY):
        assert private.encode() not in saved


def test_error_details_are_hidden_from_visitors():
    assert 'showErrorDetails = "none"' in (ROOT / ".streamlit" / "config.toml").read_text()


def git(*args):
    if not (ROOT / ".git").exists():
        pytest.skip("needs the git repository")
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def test_no_key_in_files_that_git_would_commit():
    files = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    assert "app.py" in files
    for name in files:
        if (ROOT / name).is_file():
            text = (ROOT / name).read_text(errors="ignore")
            assert not re.search(r"sk-ant-[A-Za-z0-9_-]{10,}", text), f"Possible API key in {name}"


@pytest.mark.parametrize("name", [".env", ".streamlit/secrets.toml", "ai_usage.db", "feedchecker.db"])
def test_git_ignores_secrets_and_databases(name):
    assert git("check-ignore", name).strip() == name
