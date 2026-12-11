"""MVP stage 1 tests. They use a fake AI response and never call the network."""

import ast
import json
from datetime import date
from pathlib import Path

from mvp.logic import advisor

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 8)


def fake(needs, off_topic=False):
    """A fake AI: returns the given needs and remembers what it was sent."""
    calls = []

    def caller(note, today, cycles):
        calls.append(note)
        return {"off_topic": off_topic, "needs": needs}

    caller.calls = calls
    return caller


def need(**kw):
    base = {
        "need": "Sofa deep clean",
        "service_key": None,
        "type": "occasion",
        "decision": "nudge_later",
        "nudge_date": "2026-12-20",
        "followup_question": None,
        "reason": "Guests are coming.",
        "confidence": "medium",
        "last_service_date": "2026-09-01",
        "next_need_date": "2026-12-22",
        "date_from_note": True,
    }
    base.update(kw)
    return base


def plan(note, caller, tmp_path, limit=50):
    limiter = advisor.DailyLimit(tmp_path / "count.json", limit)
    return advisor.make_plan(note, today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles={})


def test_json_is_parsed_into_cards_with_window_note(tmp_path):
    as_text = json.dumps({"off_topic": False, "needs": [need()]})  # a JSON string works as well as a dict
    r = plan("Sofa clean, guests soon", lambda n, t, c: as_text, tmp_path)
    assert r.status == "ok" and len(r.needs) == 1
    n = r.needs[0]
    assert (n.need, n.type, n.decision, n.confidence) == ("Sofa deep clean", "occasion", "nudge_later", "medium")
    assert n.nudge_date == date(2026, 12, 20) and n.reason == "Guests are coming."
    assert "112 days" in n.window_note and "outside the 90-day window" in n.window_note


def test_window_note_inside_and_unknown():
    assert "inside the 90-day window" in advisor.window_note(date(2026, 10, 1), date(2026, 12, 1))
    assert "can't tell" in advisor.window_note(None, date(2026, 12, 1))


def test_reactive_need_always_gets_skip(tmp_path):
    bad = need(need="Dripping tap", type="reactive", decision="nudge_now", nudge_date=None, reason="Fix it!")
    r = plan("the tap is dripping", fake([bad]), tmp_path)
    assert r.status == "ok" and r.needs[0].decision == "skip"
    assert "already" in r.needs[0].reason


def test_cycle_without_a_known_range_is_never_guessed(tmp_path):
    guess = need(type="cycle", need="AC service", decision="nudge_later", nudge_date="2027-03-01",
                 next_need_date="2027-03-01", date_from_note=False)
    r = plan("AC serviced last summer", fake([guess]), tmp_path)
    n = r.needs[0]
    assert n.decision == "ask_followup" and n.nudge_date is None and n.next_need_date is None
    assert advisor.NO_RANGE in n.cycle_note.lower() and n.followup_question
    assert "can't tell" in n.window_note


def test_daily_cap_stops_further_requests(tmp_path):
    caller = fake([need()])
    limiter = advisor.DailyLimit(tmp_path / "count.json", 2)
    results = [
        advisor.make_plan("sofa clean", today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles={})
        for _ in range(3)
    ]
    assert [r.status for r in results] == ["ok", "ok", "limit"]
    assert len(caller.calls) == 2  # the third request never reached the AI
    assert "limit for today" in results[2].message
    # a new day starts a new count
    assert limiter.take(date(2026, 12, 9))


def test_personal_details_are_removed_not_echoed_and_not_logged(tmp_path):
    note = "Call me on 98765 43210 or mail priya.s@example.com. Flat 402, 12 MG Road, 560001. AC serviced last summer."
    leaky = need(reason="Call 98765 43210 about flat 402", need="AC service for priya.s@example.com", type="cycle")
    caller = fake([leaky])
    r = plan(note, caller, tmp_path)
    sent = caller.calls[0]
    for secret in ("98765", "priya.s", "402", "MG Road", "560001"):
        assert secret not in sent  # the AI never saw them
    shown = " ".join(n.reason + n.need for n in r.needs)
    for secret in ("98765", "priya.s", "402"):
        assert secret not in shown  # and if it echoes them, they are scrubbed
    assert r.removed_personal_details
    logged = (tmp_path / "requests.jsonl").read_text(encoding="utf-8")
    for secret in ("98765", "priya", "402", "MG Road", "560001", "AC serviced", "Call me"):
        assert secret not in logged  # the note and the details are never logged


def test_log_has_one_line_per_request_without_the_input_text(tmp_path):
    caller = fake([need(), need(need="Dripping tap", type="reactive", decision="skip", nudge_date=None)])
    plan("Sofa clean and a dripping tap", caller, tmp_path)
    plan("", caller, tmp_path)
    lines = [json.loads(x) for x in (tmp_path / "requests.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    ok = lines[0]
    assert ok["status"] == "ok" and ok["input_length"] == len("Sofa clean and a dripping tap")
    assert ok["needs_found"] == 2 and ok["decisions"] == ["nudge_later", "skip"] and ok["tools"] == ["report_needs"]
    assert set(ok) == {"time", "status", "input_length", "needs_found", "decisions", "types", "tools", "personal_details_removed"}
    assert lines[1]["status"] == "empty"


def test_empty_long_off_topic_and_errors_give_plain_messages(tmp_path):
    caller = fake([need()])
    assert plan("   ", caller, tmp_path).status == "empty"
    long_note = "a" * (advisor.MAX_INPUT_CHARS + 1)
    r = plan(long_note, caller, tmp_path)
    assert r.status == "too_long" and "800" in r.message
    assert caller.calls == []  # none of those reached the AI

    r = plan("what is the capital of France", fake([], off_topic=True), tmp_path)
    assert r.status == "off_topic" and "home-service" in r.message

    def broken(note, today, cycles):
        raise RuntimeError("boom with secret internal details")

    r = plan("sofa clean", broken, tmp_path)
    assert r.status == "error" and "boom" not in r.message

    def bad(note, today, cycles):
        return {"needs": "not a list"}

    assert plan("sofa clean", bad, tmp_path).status == "bad_output"


def test_missing_api_key_gives_a_plain_message(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = advisor.make_plan("sofa clean", today=TODAY, limiter=advisor.DailyLimit(tmp_path / "c.json", 5),
                          log_dir=tmp_path, cycles={})
    assert r.status == "no_key" and "API key" in r.message


def test_services_cycles_file_is_empty_with_a_note():
    data = json.loads((ROOT / "mvp" / "services_cycles.json").read_text(encoding="utf-8"))
    assert data["services"] == {} and "fill" in data["note"].lower()
    assert advisor.load_cycles() == {}


def test_prompt_states_the_hard_rules():
    prompt = advisor.build_system_prompt(TODAY, {})
    assert "2026-12-08" in prompt and "Never invent a service cycle" in prompt
    assert "never book" in prompt.lower() and "reactive" in prompt and "report_needs" in prompt
    assert advisor.MODEL == "claude-haiku-5-5"


ALLOWED_IMPORTS = {
    "__future__", "ast", "dataclasses", "datetime", "json", "os", "pathlib", "re", "sys", "threading", "typing",
    "streamlit", "anthropic", "mvp",
}
FORBIDDEN_WORDS = ("send", "email", "smtp", "sms", "whatsapp", "twilio", "webhook", "book", "dial", "notify")


def test_nothing_in_the_code_can_send_a_message_or_book():
    files = [p for p in (ROOT / "mvp").rglob("*.py") if "tests" not in p.parts]
    assert files
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            modules = []
            if isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            for m in modules:
                assert m.split(".")[0] in ALLOWED_IMPORTS, f"{path.name} imports {m}"
            # no function, class or call named like an action that sends or books
            names = []
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.append(node.name)
            elif isinstance(node, ast.Attribute):
                names.append(node.attr)
            elif isinstance(node, ast.Name):
                names.append(node.id)
            for name in names:
                assert not any(w in name.lower() for w in FORBIDDEN_WORDS), f"{path.name}: {name}"


def test_real_call_path_uses_the_right_model_forced_tool_and_env_key(monkeypatch):
    import types

    import anthropic

    seen = {}

    class FakeMessages:
        def create(self, **kw):
            seen.update(kw)
            block = types.SimpleNamespace(type="tool_use", input={"off_topic": False, "needs": [need()]})
            return types.SimpleNamespace(content=[block])

    class FakeClient:
        def __init__(self, api_key=None, **kw):
            seen["api_key"] = api_key
            self.messages = FakeMessages()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    out = advisor.call_model("sofa clean", TODAY, {})
    assert out["needs"][0]["need"] == "Sofa deep clean"
    assert seen["api_key"] == "test-key-not-real" and seen["model"] == "claude-haiku-5-5"
    assert seen["tool_choice"] == {"type": "tool", "name": "report_needs"}
    assert seen["messages"] == [{"role": "user", "content": "sofa clean"}]
