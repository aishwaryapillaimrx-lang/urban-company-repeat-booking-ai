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
        "type": "cycle",
        "decision": "nudge_later",
        "nudge_date": "2027-01-20",
        "followup_question": None,
        "reason": "Guests are coming.",
        "confidence": "medium",
        "last_service_date": "2026-09-01",
        "next_need_date": "2026-12-22",
        "date_from_note": True,
    }
    base.update(kw)
    return base


# The tests below use short placeholder notes. A need the note never names is now dropped (D31), so the helpers
# add a line that names every service used in these tests. The name check has its own tests in test_mvp_rules.py.
NAMED = (" Sofa deep clean. AC service. Pest control. Guests visiting. Dripping tap. Cabinet door. Organising help."
         " Bathroom deep clean. Kitchen deep clean. Whole home deep clean."
         # the placeholder notes also name the months the test dates use (a last-done date must come from the note, D49)
         " Months mentioned: January, February, March, April, May 2026, June, July, August, September, October, November, December.")


def plan(note, caller, tmp_path, limit=50, named=True):
    limiter = advisor.DailyLimit(tmp_path / "count.json", limit)
    return advisor.make_plan(note + (NAMED if named else ""), today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles={})


def test_json_is_parsed_into_cards_with_window_note(tmp_path):
    as_text = json.dumps({"off_topic": False, "needs": [need()]})  # a JSON string works as well as a dict
    as_text = json.dumps({"off_topic": False, "needs": [need(type="cycle")]})
    r = plan("Sofa clean, guests soon", lambda n, t, c: as_text, tmp_path)
    assert r.status == "ok" and len(r.needs) == 1
    n = r.needs[0]
    assert (n.need, n.type, n.decision, n.confidence) == ("Sofa deep clean", "cycle", "nudge_later", "medium")
    assert n.nudge_date == date(2027, 1, 20) and n.reason == "Guests are coming."
    assert "112 days" in n.window_note and "outside the 90-day window" in n.window_note


def test_window_note_inside_and_unknown():
    assert "inside the 90-day window" in advisor.window_note(date(2026, 10, 1), date(2026, 12, 1))
    assert advisor.window_note(None, date(2026, 12, 1)) == ""  # not enough dates: no line at all
    assert advisor.window_note(date(2026, 12, 1), date(2026, 10, 1)) == ""


def test_an_urgent_breakdown_is_now_with_the_urgent_flag_and_never_called_already_happening(tmp_path):
    bad = need(need="Dripping tap", type="reactive", decision="skip", nudge_date=None, reason="Already happening!", urgent=True,
               evidence="the tap is leaking water everywhere")
    r = plan("the tap is leaking water everywhere", fake([bad]), tmp_path)
    n = r.needs[0]
    assert r.status == "ok" and n.decision == "nudge_now" and n.urgent
    assert "already happening" not in n.reason and "adds nothing" not in n.reason and n.window_note == ""


def test_cycle_without_a_known_range_is_never_guessed(tmp_path):
    guess = need(type="cycle", need="AC service", decision="nudge_later", nudge_date="2027-03-01",
                 next_need_date="2027-03-01", date_from_note=False)
    r = plan("AC serviced last summer", fake([guess]), tmp_path)
    n = r.needs[0]
    assert n.decision == "ask_followup" and n.nudge_date is None and n.next_need_date is None
    assert advisor.NO_RANGE in n.cycle_note.lower() and n.followup_question
    assert n.window_note == ""  # no dates, so no window line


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
    plan("Sofa clean in September and a dripping tap", caller, tmp_path, named=False)
    plan("", caller, tmp_path, named=False)
    lines = [json.loads(x) for x in (tmp_path / "requests.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    ok = lines[0]
    assert ok["status"] == "ok" and ok["input_length"] == len("Sofa clean in September and a dripping tap")
    assert ok["needs_found"] == 2 and ok["decisions"] == ["nudge_later", "nudge_now"] and ok["tools"] == ["report_needs"]
    assert set(ok) == {"time", "status", "input_length", "needs_found", "decisions", "types", "tools", "personal_details_removed",
                       "answers_used", "model"}
    assert lines[1]["status"] == "empty"


def test_empty_long_off_topic_and_errors_give_plain_messages(tmp_path):
    caller = fake([need()])
    assert plan("   ", caller, tmp_path, named=False).status == "empty"
    long_note = "a" * (advisor.MAX_INPUT_CHARS + 1)
    r = plan(long_note, caller, tmp_path, named=False)
    assert r.status == "too_long" and "800" in r.message
    assert caller.calls == []  # none of those reached the AI

    r = plan("what is the capital of France", fake([], off_topic=True), tmp_path, named=False)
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


def test_services_cycles_entries_are_well_formed_and_sourced():
    data = json.loads((ROOT / "mvp" / "services_cycles.json").read_text(encoding="utf-8"))
    assert "never fetches pages at runtime" in data["note"] and "no typical range known" in data["note"]
    cycles = advisor.load_cycles()
    assert cycles == data["services"] and cycles  # whatever is listed is what the app may use
    for key, entry in cycles.items():
        low, high = entry["typical_range_days"]
        assert 0 < low <= high, key
        assert entry["label"] and entry["source_url"].startswith("https://"), key  # every range names its source


def test_prompt_states_the_hard_rules():
    prompt = advisor.build_system_prompt(TODAY, {})
    assert "2026-12-08" in prompt and "Never invent a service cycle" in prompt
    assert "never book" in prompt.lower() and "reactive" in prompt and "report_needs" in prompt
    assert advisor.MODEL == "claude-haiku-5-5"


ALLOWED_IMPORTS = {
    "__future__", "ast", "dataclasses", "datetime", "json", "os", "pathlib", "re", "sys", "threading", "typing",
    "streamlit", "anthropic", "mvp",
    "argparse", "tempfile", "collections", "time", "csv", "difflib", "unicodedata",  # time: only the short wait before the one retry
     # the consistency script: counting and a temporary folder, nothing else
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
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    out = advisor.call_model("sofa clean", TODAY, {})
    assert out["needs"][0]["need"] == "Sofa deep clean"
    assert seen["api_key"] == "test-key-not-real" and seen["model"] == "claude-haiku-5-5"
    assert seen["tool_choice"] == {"type": "tool", "name": "report_needs"}
    assert seen["messages"] == [{"role": "user", "content": "sofa clean"}]


# ---------------------------------------------------------------- the usefulness changes
def occasion_need(**kw):
    base = need(need="Guests visiting", type="occasion", decision="nudge_later", nudge_date="2026-12-15",
                next_need_date="2026-12-22", last_service_date=None, reason="They arrive on the 22nd.")
    base.update(kw)
    return base


def service(name, **kw):
    base = need(need=name, type="cycle", decision="skip", nudge_date=None, next_need_date=None,
                last_service_date=None, date_from_note=False, before_occasion=True, occasion_name="Guests visiting",
                do_by="2026-12-18", reason="Worth having done before guests arrive.")
    base.update(kw)
    return base


def test_services_are_linked_to_the_occasion_without_inventing_a_cycle(tmp_path):
    needs = [occasion_need(), service("Sofa deep clean"), service("Pest control", do_by="2026-12-20"),
             service("AC service", before_occasion=False, decision="skip")]
    r = plan("guests on 22 Dec, sofa, pest control, AC", fake(needs), tmp_path)
    by_name = {n.need: n for n in r.needs}
    sofa, pest, ac = by_name["Sofa deep clean"], by_name["Pest control"], by_name["AC service"]
    for n in (sofa, pest):
        assert n.occasion == "Guests visiting" and n.occasion_date == date(2026, 12, 22)
        assert n.decision == "nudge_now" and n.followup_question is None  # no question: the occasion sets the timing
        assert "no typical range known" in n.cycle_note.lower() and "occasion date" in n.cycle_note
    assert sofa.do_by == date(2026, 12, 18) and pest.do_by == date(2026, 12, 20)
    assert ac.occasion is None  # the AI did not link it, and code does not link it for the AI
    groups = advisor.occasion_groups(r.needs)
    assert len(groups) == 1 and groups[0][0] == "Guests visiting"
    assert {n.need for n in groups[0][2]} == {"Sofa deep clean", "Pest control"}


def test_link_dates_are_kept_inside_the_occasion_and_need_a_real_occasion(tmp_path):
    late = service("Sofa deep clean", do_by="2027-02-01")  # after the occasion: not allowed
    r = plan("guests", fake([occasion_need(), late]), tmp_path)
    assert [n for n in r.needs if n.need == "Sofa deep clean"][0].do_by == date(2026, 12, 22)  # falls back to the occasion date itself
    # no occasion in the note: a link cannot be made up
    r = plan("sofa", fake([service("Sofa deep clean")]), tmp_path)
    n = r.needs[0]
    assert n.occasion is None and n.do_by is None and n.decision == "ask_followup"  # no cycle, no date: asked (D44)
    # a reminder date for a linked service must fall on or before do_by
    later = service("Sofa deep clean", decision="nudge_later", nudge_date="2026-12-30")
    assert plan("guests", fake([occasion_need(), later]), tmp_path).needs[0].decision == "nudge_now"
    far = occasion_need(next_need_date="2027-03-01")
    ok = service("Sofa deep clean", decision="nudge_later", nudge_date="2027-02-05", do_by="2027-02-20")
    n = plan("guests", fake([far, ok]), tmp_path).needs[0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 2, 5)


def test_a_question_always_comes_with_an_assumed_best_effort_plan(tmp_path):
    q1 = need(need="Sofa deep clean", type="cycle", decision="ask_followup", nudge_date=None,
              followup_question="Which month do you mean?", assumed_decision="nudge_later",
              assumed_date="2027-01-10", assumption="Assuming you mean next month.")
    q2 = need(need="Pest control", type="cycle", decision="ask_followup", nudge_date=None,
              followup_question="Is it for the kitchen?", assumed_decision="nudge_now",
              assumption="Assuming it is for the kitchen.")
    r = plan("sofa and pest control", fake([q1, q2]), tmp_path)
    assert [n.decision for n in r.needs] == ["ask_followup", "ask_followup"]
    assert all(n.assumed and n.assumption and n.followup_question for n in r.needs)  # never only bare questions
    sofa, pest = {n.need: n for n in r.needs}["Sofa deep clean"], {n.need: n for n in r.needs}["Pest control"]
    assert sofa.assumed_decision == "nudge_later" and sofa.assumed_date == date(2027, 1, 10)
    assert pest.assumed_decision == "nudge_now" and pest.assumed_date is None


def test_an_assumed_plan_cannot_guess_a_cycle_date(tmp_path):
    q = need(need="AC service", type="cycle", decision="ask_followup", nudge_date=None, date_from_note=False,
             followup_question="When was it last done?", assumed_decision="nudge_later",
             assumed_date="2027-03-01", assumption="Assuming it is due in March.")
    n = plan("AC serviced", fake([q]), tmp_path).needs[0]
    assert n.assumed_decision == "skip" and n.assumed_date is None
    assert "no typical range is known" in n.assumption and "March" not in n.assumption
    # an "assumed" plan with no plainly stated assumption is dropped rather than shown
    bare = need(type="cycle", decision="ask_followup", nudge_date=None, followup_question="Which one?",
                assumed_decision="nudge_now", assumption="")
    n = plan("x", fake([bare]), tmp_path).needs[0]
    assert n.assumed_decision is None and not n.assumed and n.followup_question == "Which one?"


def test_questions_that_would_not_change_the_plan_are_not_asked(tmp_path):
    useless = need(need="Sofa deep clean", type="cycle", decision="ask_followup", nudge_date=None,
                   followup_question="Is the sofa fabric or leather?", answer_changes_plan=False,
                   assumed_decision="nudge_now", assumption="Assuming either kind needs the same visit.")
    n = plan("sofa", fake([useless]), tmp_path).needs[0]
    assert n.decision == "nudge_now" and n.followup_question is None and n.assumed
    assert "Assuming either kind" in n.assumption
    no_plan = need(type="cycle", decision="ask_followup", nudge_date=None, followup_question="Anything else?",
                   answer_changes_plan=False)
    n = plan("x", fake([no_plan]), tmp_path).needs[0]
    assert n.decision == "skip" and n.followup_question is None
    # when the field is missing, the question is kept (the safe default)
    kept = need(type="cycle", decision="ask_followup", nudge_date=None, followup_question="Which month?")
    assert plan("x", fake([kept]), tmp_path).needs[0].followup_question == "Which month?"


def test_window_line_only_for_repeating_needs_with_enough_dates(tmp_path):
    full = need(need="AC service", type="cycle", decision="nudge_now", nudge_date=None,
                last_service_date="2026-09-01", next_need_date="2026-10-15", date_from_note=True)
    one_date = need(need="Sofa", type="cycle", decision="nudge_now", nudge_date=None,
                    last_service_date="2026-09-01", next_need_date=None, date_from_note=True)
    occ = occasion_need(last_service_date="2026-09-01")
    reactive = need(need="Tap", type="reactive", decision="skip", nudge_date=None,
                    last_service_date="2026-09-01", next_need_date="2026-10-01")
    r = plan("x", fake([full, one_date, occ, reactive]), tmp_path)
    notes = {n.need: n.window_note for n in r.needs}
    assert "44 days after the last service, inside the 90-day window" in notes["AC service"]
    assert notes["Sofa"] == "" and notes["Guests visiting"] == "" and notes["Tap"] == ""


def test_follow_up_answers_are_added_cleaned_capped_and_not_logged(tmp_path):
    caller = fake([need(type="cycle")])
    limiter = advisor.DailyLimit(tmp_path / "count.json", 50)
    answers = [("When was the AC last serviced?", "Around June, call me on 98765 43210"), ("Empty one", "  "),
               ("Long", "x" * 500)]
    r = advisor.make_plan("AC serviced last summer. Sofa deep clean too.", today=TODAY, caller=caller, limiter=limiter,
                          log_dir=tmp_path, cycles={}, answers=answers)
    sent = caller.calls[0]
    assert "Follow-up answers" in sent and "Around June" in sent and "98765" not in sent
    assert "x" * 201 not in sent and "Empty one" not in sent  # each answer capped; blank answers skipped
    assert r.answers_used == 2 and r.removed_personal_details
    logged = (tmp_path / "requests.jsonl").read_text(encoding="utf-8")
    assert "Around June" not in logged and "98765" not in logged and '"answers_used": 2' in logged
    # the 800-character cap is about the note; a note at the cap plus answers is accepted
    note = "sofa " + "a" * (advisor.MAX_INPUT_CHARS - 5)
    r = advisor.make_plan(note, today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles={},
                          answers=[("q", "short answer")])
    assert r.status == "ok"


# ---------------------------------------------------------------- reminder dates, badges and questions
TODAY2 = date(2026, 12, 11)
SOFA = {"label": "Sofa deep clean", "typical_range_days": [180, 365], "source_url": "https://example.org/sofa"}
AC = {"label": "AC servicing", "typical_range_days": [180, 365], "source_url": "https://example.org/ac",
      "seasonal_target_month": 3}
CYCLES = {"sofa_deep_clean": SOFA, "ac_servicing": AC}


def plan2(raw_needs, tmp_path, today=TODAY2, note="a note", cycles=None):
    limiter = advisor.DailyLimit(tmp_path / "count.json", 50)
    return advisor.make_plan(note + NAMED, today=today, caller=fake(raw_needs), limiter=limiter, log_dir=tmp_path,
                             cycles=CYCLES if cycles is None else cycles)


def sofa_need(**kw):
    base = need(need="Sofa deep clean", type="cycle", service_key="sofa_deep_clean", decision="nudge_now",
                nudge_date=None, last_service_date="2026-09-15", next_need_date=None, date_from_note=False,
                reason="Worth doing soon.")
    base.update(kw)
    return base


def test_badge_comes_from_the_date_not_the_ai_wording(tmp_path):
    t = TODAY2
    cases = [  # (AI's decision, date it gave, expected badge)
        ("nudge_later", "2026-12-20", "nudge_now"),  # 9 days away
        ("nudge_later", "2026-12-25", "nudge_now"),  # exactly 14 days away is still "now"
        ("nudge_now", "2026-12-26", "nudge_later"),  # 15 days away, although the AI said "now"
        ("nudge_later", "2027-03-14", "nudge_later"),
        ("nudge_later", "2026-12-01", "nudge_now"),  # in the past
    ]
    for decision, when, expected in cases:
        n = plan2([need(type="cycle", decision=decision, nudge_date=when)], tmp_path, t).needs[0]
        assert n.decision == expected, (decision, when)
        assert (n.nudge_date == date.fromisoformat(when)) == (expected == "nudge_later")  # a date on every "later"
    # the assumed "if you don't answer" plan follows the same rule
    ask = need(type="cycle", decision="ask_followup", nudge_date=None, followup_question="Which one?",
               assumed_decision="nudge_now", assumed_date="2027-03-14", assumption="Assuming it is for March.")
    n = plan2([ask], tmp_path, t).needs[0]
    assert n.assumed_decision == "nudge_later" and n.assumed_date == date(2027, 3, 14)
    near = dict(ask, assumed_decision="nudge_later", assumed_date="2026-12-20")
    n = plan2([near], tmp_path, t).needs[0]
    assert n.assumed_decision == "nudge_now" and n.assumed_date is None


def test_sofa_cleaned_in_september_gets_a_later_badge_around_march(tmp_path):
    # The AI wrongly says "now"; today is 2026-12-11 and the sofa was cleaned in September 2026.
    n = plan2([sofa_need()], tmp_path, note="sofa deep clean in September").needs[0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 3, 14)  # 15 Sep 2026 + 180 days
    assert date(2027, 2, 20) <= n.nudge_date <= date(2027, 3, 31)
    assert advisor.format_date(n.nudge_date) == "14 Mar 2027"


def test_seasonal_service_is_reminded_four_weeks_before_its_month(tmp_path):
    ac = sofa_need(need="AC service", service_key="ac_servicing", last_service_date="2026-06-15",
                   decision="nudge_now", reason="Summer is coming.")
    n = plan2([ac], tmp_path, note="AC serviced last summer").needs[0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 2, 1)  # four weeks before 1 Mar 2027
    assert advisor.format_date(n.nudge_date) == "1 Feb 2027"  # not "now", and not June
    # a date the AI made up for June is ignored
    guess = dict(ac, decision="nudge_later", nudge_date="2027-06-01")
    assert plan2([guess], tmp_path).needs[0].nudge_date == date(2027, 2, 1)
    # close to the season, the same service is "now"
    n = plan2([ac], tmp_path, today=date(2027, 2, 20)).needs[0]
    assert n.decision == "nudge_now" and n.nudge_date is None
    # serviced just before the season: the next one is the following year
    recent = dict(ac, last_service_date="2027-02-10")
    assert plan2([recent], tmp_path, today=date(2027, 2, 20)).needs[0].nudge_date == date(2028, 2, 2)  # 2028 is a leap year


def test_the_real_cycles_file_gives_the_ac_a_february_date(tmp_path):
    cycles = advisor.load_cycles()
    assert cycles["ac_servicing"]["seasonal_target_month"] == 3
    ac = sofa_need(need="AC service", service_key="ac_servicing", last_service_date="2026-06-15")
    n = plan2([ac], tmp_path, cycles=cycles).needs[0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 2, 1)


def test_no_question_when_every_possible_answer_gives_the_same_plan(tmp_path):
    # "Sofa in September": the AI asks which day, but 1 Sep and 30 Sep both give "later", about a month apart.
    ask = sofa_need(decision="ask_followup", followup_question="Which day in September was it?",
                    last_service_date=None, last_service_earliest="2026-09-01", last_service_latest="2026-09-30",
                    assumed_decision="nudge_now", assumption="Assuming early September.")
    n = plan2([ask], tmp_path, note="sofa deep clean in September").needs[0]
    assert n.followup_question is None and n.decision == "nudge_later"
    assert date(2027, 3, 1) <= n.nudge_date <= date(2027, 3, 31)
    assert n.assumed and "15 Sep 2026" in n.assumption  # the assumption is shown, plainly
    # "last summer" for a seasonal AC: June, July or August all lead to the same February date
    ac = sofa_need(need="AC service", service_key="ac_servicing", decision="ask_followup", last_service_date=None,
                   followup_question="Which month last summer?", last_service_earliest="2026-06-01",
                   last_service_latest="2026-08-31")
    n = plan2([ac], tmp_path).needs[0]
    assert n.followup_question is None and n.nudge_date == date(2027, 2, 1)


def test_question_is_kept_when_the_answers_would_lead_to_different_plans(tmp_path):
    # Last serviced "sometime between March and December": the earliest answer gives "now", the latest "later".
    ask = sofa_need(decision="ask_followup", followup_question="Roughly when was it cleaned?",
                    last_service_date=None, last_service_earliest="2026-03-01", last_service_latest="2026-12-01")
    n = plan2([ask], tmp_path).needs[0]
    assert n.decision == "ask_followup" and n.followup_question
    assert n.assumed and n.assumed_decision == "nudge_later" and n.assumed_date is not None
    assert "Assuming the last service was around" in n.assumption
    # the last service is completely unknown for a seasonal service: the answer matters, so ask
    unknown = sofa_need(need="AC service", service_key="ac_servicing", decision="ask_followup", last_service_date=None,
                        followup_question="When was it last serviced?")
    assert plan2([unknown], tmp_path).needs[0].followup_question == "When was it last serviced?"


def test_every_later_badge_has_a_date_and_dates_are_never_iso():
    import re

    iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    assert not iso.search(advisor.format_date(date(2027, 2, 1))) and advisor.format_date(date(2027, 2, 1)) == "1 Feb 2027"
    assert advisor.format_date(date(2026, 12, 9)) == "9 Dec 2026"  # day, month name, year; no zero padding


# ---------------------------------------------------------------- relative time words, reasons, occasion cards
from mvp.logic import timewords  # noqa: E402


def test_relative_time_words_are_resolved_in_code():
    t = date(2026, 12, 11)
    summer = timewords.resolve_time_phrases("AC serviced last summer", t)[0]
    assert summer.label == "summer 2026" and (summer.start, summer.end) == (date(2026, 3, 1), date(2026, 6, 30))
    # "last summer" is the most recent summer that has already passed: mid-summer, that is the year before
    in_summer = timewords.resolve_time_phrases("AC serviced last summer", date(2026, 5, 10))[0]
    assert in_summer.label == "summer 2025"
    assert timewords.resolve_time_phrases("last year", t)[0].label == "2025"
    assert timewords.resolve_time_phrases("last month", t)[0].label == "November 2026"
    assert timewords.resolve_time_phrases("last month", date(2027, 1, 5))[0].label == "December 2026"
    two_weeks = timewords.resolve_time_phrases("Guests in two weeks", t)[0]
    assert two_weeks.kind == "future" and two_weeks.start == date(2026, 12, 25)
    ago = timewords.resolve_time_phrases("cleaned 3 months ago", t)[0]
    assert ago.kind == "past" and date(2026, 8, 25) <= ago.start <= ago.end <= date(2026, 9, 30)
    # an unqualified month has two readings; "last September" has one
    both = timewords.resolve_time_phrases("sofa in September", t)[0]
    assert both.label == "September 2026" and both.alt.label == "September 2027"
    assert timewords.resolve_time_phrases("last September", t)[0].alt is None
    assert timewords.resolve_time_phrases("the tap is dripping", t) == []  # no time word, nothing invented


def test_ac_serviced_last_summer_resolves_to_summer_2026_and_gives_a_february_reminder(tmp_path):
    # The AI gets the year wrong (2025) and says "now"; the app's reading of "last summer" wins.
    ac = sofa_need(need="AC service", service_key="ac_servicing", decision="nudge_now", last_service_date="2025-06-15",
                   time_phrase="last summer")
    caller = fake([ac])
    limiter = advisor.DailyLimit(tmp_path / "count.json", 50)
    r = advisor.make_plan("AC serviced last summer", today=TODAY2, caller=caller, limiter=limiter,
                          log_dir=tmp_path, cycles=CYCLES)
    sent = caller.calls[0]
    assert '"last summer" = summer 2026 (1 Mar 2026 to 30 Jun 2026)' in sent  # the AI is told the resolved year
    n = r.needs[0]
    assert n.time_note == 'Assuming "last summer" means summer 2026.'  # shown on the card
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 2, 1)
    assert advisor.format_date(n.nudge_date) == "1 Feb 2027"


def test_guests_in_two_weeks_gets_its_own_card_with_a_question_about_services(tmp_path):
    guests = need(need="Guests visiting", type="occasion", decision="nudge_now", nudge_date=None,
                  next_need_date="2027-01-01", last_service_date=None, date_from_note=True,
                  time_phrase="in two weeks", reason="Guests arrive soon.")
    sofa = sofa_need(decision="nudge_now", last_service_date=None, before_occasion=True,
                     occasion_name="Guests visiting", do_by="2026-12-23", time_phrase=None)
    r = plan2([guests, sofa], tmp_path, note="Guests in two weeks. Sofa deep clean.")
    occasion = [n for n in r.needs if n.type == "occasion"]
    assert len(occasion) == 1 and occasion[0].need == "Guests visiting"  # its own card, not folded into the sofa
    assert occasion[0].next_need_date == date(2026, 12, 25)  # two weeks from 11 Dec, worked out in code
    assert occasion[0].time_note == 'Assuming "in two weeks" means 25 Dec 2026.'
    assert occasion[0].decision == "skip" and occasion[0].nudge_date is None  # an occasion never carries a "now"
    assert advisor.occasion_questions(occasion[0], r.needs) == []  # the sofa is in the plan: no question about it
    service = [n for n in r.needs if n.type == "cycle"][0]
    assert service.occasion == "Guests visiting" and service.need == "Sofa deep clean"  # still its own card too


def test_month_with_two_readings_asks_only_when_they_lead_to_different_plans(tmp_path):
    # "in September": 2026 gives a March 2027 reminder (later), 2027 is later too: same decision, no question.
    same = sofa_need(decision="nudge_now", last_service_date=None, time_phrase="in september")
    n = plan2([same], tmp_path, note="sofa deep clean in September").needs[0]
    assert n.followup_question is None and n.decision == "nudge_later" and n.nudge_date == date(2027, 3, 14)
    assert n.time_note == 'Assuming "in september" means September 2026.'
    # "in June": June 2026 means the sofa is already due (now); June 2027 means later: different, so ask one question
    differ = sofa_need(decision="nudge_now", last_service_date=None, time_phrase="in june")
    n = plan2([differ], tmp_path, note="sofa deep clean in June").needs[0]
    assert n.decision == "ask_followup" and n.followup_question == "Do you mean June 2026 or June 2027?"
    assert n.assumed and n.assumed_decision == "nudge_now" and "June 2026" in n.assumption


def reason_for(decision, reason, nudge_date=None, tmp_path=None):
    n = need(type="cycle", decision=decision, nudge_date=nudge_date, reason=reason)
    return plan2([n], tmp_path).needs[0]


def test_reason_never_contradicts_the_badge_date(tmp_path):
    later = lambda reason: reason_for("nudge_later", reason, "2027-03-14", tmp_path)  # noqa: E731
    # a different month, day or year is rebuilt from the badge date
    n = later("Due again in September 2026.")
    assert n.decision == "nudge_later" and n.reason == "Based on the date in your note, the reminder is set for 14 Mar 2027."
    assert later("Due on 20 March 2027.").reason == "Based on the date in your note, the reminder is set for 14 Mar 2027."
    assert later("Due in March 2028.").reason == "Based on the date in your note, the reminder is set for 14 Mar 2027."
    # a matching month or date is kept
    assert later("Due around March 2027.").reason == "Due around March 2027."
    assert later("Due on 14 March 2027.").reason == "Due on 14 March 2027."
    # "overdue" is only allowed with a "Remind you now" badge
    assert "overdue" not in later("Overdue since June.").reason.lower()
    now = lambda reason: reason_for("nudge_now", reason, None, tmp_path)  # noqa: E731
    assert now("Overdue since August.").reason == "Overdue since August."
    assert now("Serviced in June, so check it now.").reason == "Serviced in June, so check it now."
    assert now("Due in March 2027.").reason == "Worth doing soon."  # a "now" badge cannot say it is due later
    assert now("Next one is due in September.").reason == "Worth doing soon."
    for decision in ("skip", "ask_followup"):
        n = reason_for(decision, "This is overdue.", None, tmp_path)
        assert "overdue" not in n.reason.lower()
    # "may" the verb and bare abbreviations are not read as months
    assert later("It may need a clean; the mar on the wall is small.").reason.startswith("It may need")


# ---------------------------------------------------------------- rebuilt reasons keep their context
AC_SEASONAL = dict(AC, seasonal_anchor="before summer (about March); some sources add a second service after the "
                                       "monsoon (about October)")
CYCLES_CTX = {"sofa_deep_clean": SOFA, "ac_servicing": AC_SEASONAL}


def reason_of(raw_need, tmp_path, today=TODAY2):
    return plan2([raw_need], tmp_path, today=today, cycles=CYCLES_CTX).needs[0]


def test_rebuilt_reason_for_a_range_service_names_last_service_range_and_reminder(tmp_path):
    # the AI's reason contradicts the badge ("overdue" with a "later" badge), so it is rebuilt with context
    rough = sofa_need(decision="nudge_now", last_service_date=None, last_service_earliest="2026-09-01",
                      last_service_latest="2026-09-30", reason="Overdue since June.")
    n = reason_of(rough, tmp_path)
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 3, 14)
    assert n.reason == ("Last done in September 2026, typical range 180 to 365 days, "
                        "so the first useful reminder is mid-March 2027.")


def test_rebuilt_reason_for_a_seasonal_service_includes_the_seasonal_reason(tmp_path):
    ac = sofa_need(need="AC service", service_key="ac_servicing", decision="nudge_now", last_service_date="2026-06-15",
                   reason="Overdue since last year.")
    n = reason_of(ac, tmp_path)
    assert n.nudge_date == date(2027, 2, 1)
    assert n.reason == ("Last done in June 2026, typical range 180 to 365 days. It is best done before summer "
                        "(about March), so the first useful reminder is early February 2027.")
    # with no anchor text in the file, the target month is named instead
    plain = dict(CYCLES_CTX, ac_servicing=AC)
    n = plan2([ac], tmp_path, cycles=plain).needs[0]
    assert "It is best done before March, so the first useful reminder is early February 2027." in n.reason
    # nothing known about the last service: say what is being assumed
    unknown = sofa_need(need="AC service", service_key="ac_servicing", decision="nudge_now", last_service_date=None,
                        reason="Overdue since 2024.")
    n = reason_of(unknown, tmp_path)
    assert n.reason == ("No last service was mentioned, so I'm assuming it hasn't been serviced recently. "
                        "Typical range 180 to 365 days. It is best done before summer (about March), "
                        "so the first useful reminder is early February 2027.")


def test_rebuilt_reason_for_a_now_badge_says_due_now_or_overdue_with_context(tmp_path):
    due = sofa_need(decision="nudge_later", nudge_date="2027-09-01", last_service_date="2026-03-15",
                    reason="Due in March 2027.")  # a "now" badge cannot say it is due later
    n = reason_of(due, tmp_path)
    assert n.decision == "nudge_now"
    assert n.reason == "Last done in March 2026, typical range 180 to 365 days, so it is overdue."
    ac_close = sofa_need(need="AC service", service_key="ac_servicing", last_service_date="2026-06-15",
                         reason="Next one is due in September.")
    n = reason_of(ac_close, tmp_path, today=date(2027, 2, 20))
    assert n.decision == "nudge_now"
    assert n.reason == ("Last done in June 2026, typical range 180 to 365 days. It is best done before summer "
                        "(about March), which is close, so now is a good time.")  # seasonal: not called overdue


def test_rebuilt_reason_without_a_range_still_says_where_the_date_comes_from(tmp_path):
    far = occasion_need(need="Guests visiting", next_need_date="2027-03-01")
    linked = service("Sofa deep clean", decision="nudge_later", nudge_date="2027-02-05", do_by="2027-02-20",
                     reason="Due in September 2026.")
    n = plan2([far, linked], tmp_path).needs[0]
    assert n.reason == "Worth doing before the guests visit on 1 Mar 2027, so the reminder is set for 5 Feb 2027."
    dated = need(type="cycle", decision="nudge_later", nudge_date="2027-03-14", reason="Overdue.")
    n = plan2([dated], tmp_path).needs[0]
    assert n.reason == "Based on the date in your note, the reminder is set for 14 Mar 2027."


def test_a_rebuilt_reason_is_never_just_a_reminder_date(tmp_path):
    import re

    cases = [
        sofa_need(decision="nudge_now", last_service_date=None, last_service_earliest="2026-09-01",
                  last_service_latest="2026-09-30", reason="Overdue since June."),
        sofa_need(need="AC service", service_key="ac_servicing", last_service_date="2026-06-15", reason="Overdue."),
        need(type="cycle", decision="nudge_later", nudge_date="2027-03-14", reason="Due in May 2030."),
    ]
    for raw in cases:
        reason = reason_of(raw, tmp_path).reason
        assert not re.fullmatch(r"Reminder set for [^.]*\.", reason), reason
        assert len(reason.split()) >= 8, reason  # a real sentence with context, not a bare date


# ---------------------------------------------------------------- one-off wants
def one_off(name, **kw):
    base = need(need=name, type="one_off", decision="skip", nudge_date=None, next_need_date=None,
                last_service_date=None, date_from_note=False, reason="Something the person wants done.")
    base.update(kw)
    return base


HINGLISH = "Guests aa rahe hain 22 Dec ko. Sofa clean karwana hai, cabinet ka door kaafi time se toota hai, organising help bhi chahiye. Tap leak ho raha hai."


def test_hinglish_note_one_offs_and_sofa_with_a_deadline_are_remind_now(tmp_path):
    raws = [occasion_need(next_need_date="2026-12-22", date_from_note=True),
            service("Sofa deep clean"),
            one_off("Fix cabinet door", before_occasion=True, occasion_name="Guests visiting", do_by="2026-12-20"),
            one_off("Organising help", before_occasion=True, occasion_name="Guests visiting"),
            need(need="Leaking tap", type="reactive", decision="nudge_now", nudge_date=None, reason="Fix it", urgent=True)]
    r = plan(HINGLISH, fake(raws), tmp_path)
    by = {n.need: n for n in r.needs}
    for name in ("Fix cabinet door", "Organising help"):
        n = by[name]
        assert n.decision == "nudge_now" and n.type == "one_off"
        assert n.reason == "You want this done before the guests visit on 22 Dec 2026, so book soon."
        assert "already happening" not in n.reason
        assert n.cycle_note is None and n.window_note == "" and n.followup_question is None
    assert by["Sofa deep clean"].decision == "nudge_now"
    tap = by["Leaking tap"]
    assert tap.decision == "nudge_now" and tap.urgent and "already happening" not in tap.reason


def test_one_off_without_a_deadline_is_nothing_to_schedule_and_has_no_cycle(tmp_path):
    cyc = {"cabinet": {"label": "x", "typical_range_days": [10, 20], "source_url": "u"}}
    raws = [one_off("Fix cabinet door", decision="nudge_now", nudge_date="2027-01-05", service_key="cabinet",
                    next_need_date="2027-01-05", reason="Overdue since March")]
    r = plan2(raws, tmp_path, cycles=cyc)
    n = r.needs[0]
    assert n.decision == "skip" and n.reason == "No repeat cycle. Book it when you're ready."
    assert n.nudge_date is None and n.next_need_date is None and n.service_key is None and n.cycle_note is None


def test_one_off_with_a_stated_date_is_remind_now_and_an_urgent_tap_is_now_too(tmp_path):
    raws = [one_off("Organising help", next_need_date="2027-01-10", date_from_note=True),
            need(need="Dripping tap", type="reactive", decision="nudge_now", nudge_date=None, reason="x")]
    r = plan2(raws, tmp_path)
    got = {n.need: n for n in r.needs}
    assert got["Organising help"].decision == "nudge_now" and "by 10 Jan 2027, so book soon" in got["Organising help"].reason
    assert got["Dripping tap"].decision == "nudge_now" and "already happening" not in got["Dripping tap"].reason


def test_one_off_is_not_in_the_cycle_file_and_the_prompt_defines_it():
    assert "one_off" in advisor.TYPES and "one_off" in advisor.build_system_prompt(TODAY, {})
    assert "one_off" not in (ROOT / "mvp" / "services_cycles.json").read_text(encoding="utf-8")


# ---------------------------------------------------------------- questions, failures, answers, consistency
def guests_card(**kw):
    return need(need="Guests visiting", type="occasion", decision="nudge_later", nudge_date="2026-12-14",
                next_need_date="2026-12-22", last_service_date=None, date_from_note=True, reason="Guests arrive.", **kw)


def test_occasion_asks_only_about_services_the_note_did_not_mention(tmp_path):
    guests = guests_card(suggested_services=["Sofa deep clean", "Bathroom cleaning", "Fresh paint", "Carpet cleaning"])
    sofa = sofa_need(before_occasion=True, occasion_name="Guests visiting", do_by="2026-12-20")
    limiter = advisor.DailyLimit(tmp_path / "c.json", 50)
    r = advisor.make_plan("Guests on 22 Dec. Sofa clean.", today=TODAY2, caller=fake([guests, sofa]), limiter=limiter,
                          log_dir=tmp_path, cycles=CYCLES)
    occ = [n for n in r.needs if n.type == "occasion"][0]
    qs = advisor.occasion_questions(occ, r.needs)
    assert not any("sofa" in q.lower() for q in qs)  # already in the plan, so never asked
    assert qs == ["Do you want bathroom cleaning before the guests visit?",
                  "Do you want fresh paint before the guests visit?",
                  "Do you want carpet cleaning before the guests visit?"]  # at most three are asked


def test_need_specific_question_sits_on_the_need_and_not_when_it_is_overdue_anyway(tmp_path):
    sofa = sofa_need(before_occasion=True, occasion_name="Guests visiting", do_by="2026-12-20", last_service_date="2026-09-15")
    old = sofa_need(need="Sofa deep clean", before_occasion=True, occasion_name="Guests visiting", last_service_date="2025-01-01")
    unknown = sofa_need(before_occasion=True, occasion_name="Guests visiting", do_by="2026-12-20", last_service_date=None, last_done_unclear=False)
    r0 = plan2([guests_card(), unknown], tmp_path)  # no last date known: the question is still worth asking
    assert [n for n in r0.needs if n.type == "cycle"][0].can_wait_question == "Can sofa deep clean wait until after the guests visit?"
    r1 = plan2([guests_card(), sofa], tmp_path)  # done in September, inside its cycle: not due, so no question and a "later" date (D50)
    assert [n for n in r1.needs if n.type == "cycle"][0].can_wait_question is None
    r2 = plan2([guests_card(), old], tmp_path)
    assert [n for n in r2.needs if n.type == "cycle"][0].can_wait_question is None  # overdue: waiting would not help
    assert [n for n in r1.needs if n.type == "occasion"][0].can_wait_question is None


def deferred(answer, tmp_path, name="Fix cabinet door"):
    raws = [guests_card(), one_off(name, before_occasion=True, occasion_name="Guests visiting")]
    q = f"Can {name[0].lower() + name[1:]} wait until after the guests visit?"
    limiter = advisor.DailyLimit(tmp_path / "c.json", 50)
    sent = []

    def caller(note, today, cycles):
        sent.append(note)
        return {"off_topic": False, "needs": raws}

    r = advisor.make_plan("Guests 22 Dec. Cabinet door.", today=TODAY2, caller=caller, limiter=limiter, log_dir=tmp_path,
                          cycles={}, answers=[(q, answer)])
    return r, sent


def test_answers_reach_the_prompt_and_change_the_decision_and_date_on_that_card(tmp_path):
    r, sent = deferred("after the guests", tmp_path)
    assert "Follow-up answers" in sent[0] and "after the guests" in sent[0] and "wait until after the guests visit" in sent[0]
    n = [x for x in r.needs if x.need == "Fix cabinet door"][0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2026, 12, 23)  # the day after the guests
    assert n.reason == "You said this can wait, so the reminder is set for 23 Dec 2026."
    assert n.occasion is None and n.can_wait_question is None
    r, _ = deferred("not this week", tmp_path)
    n = [x for x in r.needs if x.need == "Fix cabinet door"][0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2026, 12, 14)  # Friday 11 Dec -> Monday 14 Dec
    r, _ = deferred("No, it has to be done before", tmp_path)
    n = [x for x in r.needs if x.need == "Fix cabinet door"][0]
    assert n.decision == "nudge_now" and n.occasion == "Guests visiting"  # a no changes nothing


def test_a_failed_or_timed_out_call_is_not_counted_and_says_so(tmp_path):
    limiter = advisor.DailyLimit(tmp_path / "c.json", 2)

    def timeout(note, today, cycles):
        raise advisor.ModelError("timeout")

    def other(note, today, cycles):
        raise RuntimeError("boom")

    for caller in (timeout, other, timeout, other):  # more failures than the cap: none of them used it up
        r = advisor.make_plan("a note", today=TODAY2, caller=caller, limiter=limiter, log_dir=tmp_path, cycles={})
        assert r.status in ("timeout", "error")
    assert limiter.take(TODAY2) and limiter.take(TODAY2) and not limiter.take(TODAY2)
    r = advisor.make_plan("a note", today=TODAY2, caller=other, limiter=advisor.DailyLimit(tmp_path / "d.json", 5),
                          log_dir=tmp_path, cycles={}, answers=[("Q?", "a")])
    assert r.message == "I couldn't update the plan, please try again."


def test_the_real_call_has_a_time_limit_one_attempt_and_temperature_zero(monkeypatch):
    seen = {}

    class Messages:
        def create(self, **kw):
            seen["create"] = kw
            raise TimeoutError("slow")

    class Client:
        def __init__(self, **kw):
            seen["client"] = kw
            self.messages = Messages()

    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("CLAUDE_API_KEY", "test-key")
    try:
        advisor.call_model("note", TODAY2, {})
        raise AssertionError("should have raised")
    except advisor.ModelError as exc:
        assert exc.kind == "timeout"
    assert seen["client"]["timeout"] <= 30 and seen["client"]["max_retries"] == 0
    assert seen["create"]["extra_body"] == {"temperature": 0} and "temperature" not in seen["create"]


def test_consistency_summary_reports_how_often_each_decision_repeats():
    from mvp.tools.consistency import summarise

    runs = [{"Sofa": "nudge_now", "Tap": "skip"}, {"Sofa": "nudge_now", "Tap": "skip"}, {"Sofa": "nudge_later"}]
    rows = {r["need"]: r for r in summarise(runs)}
    assert rows["Sofa"]["same_pct"] == 67 and rows["Sofa"]["top"] == "nudge_now" and rows["Sofa"]["seen"] == 3
    assert rows["Tap"]["same_pct"] == 100 and rows["Tap"]["seen"] == 2



# ---------------------------------------------------------------- failure diagnosis: log line, messages, one retry
class FakeAPIError(Exception):
    def __init__(self, message="SECRET-MESSAGE sk-ant-xyz the note text", status_code=None):
        super().__init__(message)
        self.status_code = status_code


class RateLimitError(FakeAPIError):
    pass


class APITimeoutError(FakeAPIError):
    pass


class APIStatusError(FakeAPIError):
    pass


def api_with(monkeypatch, outcomes):
    """Swap the Anthropic client for one that gives each outcome in turn: an exception to raise, or "good"."""
    import types

    import anthropic

    calls = []
    good = types.SimpleNamespace(
        content=[types.SimpleNamespace(type="tool_use", input={"off_topic": False, "needs": [need(type="cycle")]})]
    )

    class Messages:
        def create(self, **kw):
            calls.append(kw)
            out = outcomes[min(len(calls), len(outcomes)) - 1]
            if isinstance(out, Exception):
                raise out
            return good

    class Client:
        def __init__(self, **kw):
            self.messages = Messages()

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("CLAUDE_API_KEY", "test-key")
    monkeypatch.setattr(advisor, "RETRY_WAIT_SECONDS", 0)
    return calls


def run_real(tmp_path, answers=None):
    limiter = advisor.DailyLimit(tmp_path / "c.json", 5)
    r = advisor.make_plan("Sofa cleaned in September", today=TODAY2, limiter=limiter, log_dir=tmp_path, cycles={},
                          answers=answers, caller=advisor.call_model)
    return r, limiter


BUSY_MSG = "The AI is busy, please try again in a minute."


def test_each_kind_of_failure_gets_its_own_friendly_message(tmp_path, monkeypatch):
    cases = [
        (RateLimitError(status_code=429), "busy", BUSY_MSG),
        (APIStatusError(status_code=529), "busy", BUSY_MSG),
        (APITimeoutError(), "timeout", BUSY_MSG),
        (APIStatusError("Your credit balance is too low", status_code=400), "quota", "This demo has reached its limit for now."),
        (APIStatusError(status_code=402), "quota", "This demo has reached its limit for now."),
        (APIStatusError(status_code=500), "error", advisor.MESSAGES["error"]),
        (APIStatusError(status_code=401), "error", advisor.MESSAGES["error"]),
    ]
    for exc, status, message in cases:
        api_with(monkeypatch, [exc])
        r, _ = run_real(tmp_path)
        assert (r.status, r.message) == (status, message), (exc, r.status)
        assert "SECRET" not in r.message and "sk-ant" not in r.message
    assert advisor.MESSAGES["error"].startswith("Something went wrong")


def test_busy_rate_limit_and_timeout_are_retried_once_and_other_errors_are_not(tmp_path, monkeypatch):
    for exc in (RateLimitError(status_code=429), APITimeoutError(), APIStatusError(status_code=529)):
        calls = api_with(monkeypatch, [exc, "good"])  # the second attempt works
        r, _ = run_real(tmp_path)
        assert r.status == "ok" and len(calls) == 2, exc
    calls = api_with(monkeypatch, [RateLimitError(status_code=429)])  # busy twice: one retry, then a message
    r, _ = run_real(tmp_path)
    assert r.status == "busy" and len(calls) == 2
    for exc in (APIStatusError(status_code=401), APIStatusError(status_code=500),
                APIStatusError("credit balance", status_code=400)):
        calls = api_with(monkeypatch, [exc])
        r, _ = run_real(tmp_path)
        assert len(calls) == 1 and r.status in ("error", "quota"), exc  # never retried


def test_the_log_gets_the_error_class_and_status_only_and_failures_do_not_count(tmp_path, monkeypatch):
    log = tmp_path / "requests.jsonl"
    for exc, expected in ((RateLimitError(status_code=429), "RateLimitError 429"), (APITimeoutError(), "APITimeoutError"),
                          (APIStatusError(status_code=400), "APIStatusError 400")):
        log.unlink(missing_ok=True)
        (tmp_path / "c.json").unlink(missing_ok=True)
        api_with(monkeypatch, [exc])
        r, limiter = run_real(tmp_path)
        lines = log.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1  # one log line for the request, however many attempts it took
        line = json.loads(lines[0])
        assert line["error"] == expected and line["status"] == r.status
        text = log.read_text(encoding="utf-8")
        for secret in ("SECRET", "sk-ant", "test-key", "Sofa cleaned"):
            assert secret not in text
        assert [limiter.take(TODAY2) for _ in range(6)].count(True) == 5  # the cap of 5 is all still there
    log.unlink(missing_ok=True)
    api_with(monkeypatch, ["good"])
    run_real(tmp_path)
    assert "error" not in json.loads(log.read_text(encoding="utf-8").splitlines()[0])


def test_the_page_shows_the_busy_and_limit_messages(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 50))
    for exc, message in ((RateLimitError(status_code=429), BUSY_MSG),
                         (APIStatusError(status_code=402), "This demo has reached its limit for now.")):
        api_with(monkeypatch, [exc])
        at = AppTest.from_file(str(ROOT / "mvp" / "app" / "mvp_app.py"), default_timeout=60).run()
        [b for b in at.button if b.label == "Make my plan"][0].click().run()
        assert not at.exception and [w.value for w in at.warning] == [message]


def test_a_model_that_refuses_temperature_is_called_again_without_it_and_remembered(monkeypatch):
    import types

    import anthropic

    class BadRequestError(anthropic.BadRequestError):
        def __init__(self):
            Exception.__init__(self, "temperature is not supported for this model")

    calls = []
    good = types.SimpleNamespace(content=[types.SimpleNamespace(type="tool_use", input={"off_topic": True, "needs": []})])

    class Messages:
        def create(self, **kw):
            calls.append(kw)
            if "extra_body" in kw:
                raise BadRequestError()
            return good

    class Client:
        def __init__(self, **kw):
            self.messages = Messages()

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("CLAUDE_API_KEY", "k")
    monkeypatch.setattr(advisor, "_DROPPED_PARAMS", {})
    assert advisor.call_model("n", TODAY2, {}) == {"off_topic": True, "needs": []}
    assert len(calls) == 2 and "extra_body" not in calls[1]
    advisor.call_model("n", TODAY2, {})
    assert len(calls) == 3 and "extra_body" not in calls[2]  # remembered: no second wasted attempt


def test_the_real_sdk_accepts_the_arguments_the_app_sends():
    """The installed SDK has no temperature argument, which once made every live call fail with a TypeError."""
    import inspect

    import anthropic

    params = inspect.signature(anthropic.resources.messages.Messages.create).parameters
    for name in ("model", "max_tokens", "system", "tools", "tool_choice", "messages", "extra_body"):
        assert name in params, name


# ---------------------------------------------------------------- the 400 on claude-sonnet-5-5 (D45)
def _client_that(monkeypatch, refuse):
    """A fake SDK client. `refuse(kwargs)` returns an error message (a 400) or None. Returns the list of calls."""
    import types

    import anthropic

    class BadRequestError(anthropic.BadRequestError):
        def __init__(self, message):
            Exception.__init__(self, message)
            self.status_code, self.body = 400, {"type": "error", "error": {"type": "invalid_request_error", "message": message}}

    calls = []
    good = types.SimpleNamespace(content=[types.SimpleNamespace(type="tool_use", input={"off_topic": True, "needs": []})])

    class Messages:
        def create(self, **kw):
            calls.append(kw)
            message = refuse(kw)
            if message:
                raise BadRequestError(message)
            return good

    class Client:
        def __init__(self, **kw):
            self.messages = Messages()

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("CLAUDE_API_KEY", "k")
    monkeypatch.setattr(advisor, "_DROPPED_PARAMS", {})
    return calls


def test_sonnet_5_5_is_sent_no_temperature_and_no_forced_tool_while_haiku_is_unchanged(monkeypatch):
    calls = _client_that(monkeypatch, lambda kw: None)
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    advisor.call_model("n", TODAY2, {})
    assert len(calls) == 1 and "extra_body" not in calls[0] and calls[0]["tool_choice"] == {"type": "auto"}
    assert "report_needs" in calls[0]["system"] and calls[0]["model"] == "claude-sonnet-5-5"
    monkeypatch.delenv("MVP_MODEL")
    advisor.call_model("n", TODAY2, {})
    assert calls[1]["extra_body"] == {"temperature": 0} and calls[1]["tool_choice"] == {"type": "tool", "name": "report_needs"}
    assert calls[1]["model"] == "claude-haiku-5-5" and "Always give your answer by calling" not in calls[1]["system"]


def test_a_400_about_an_unsupported_parameter_drops_it_once_and_retries_and_logs_the_class(monkeypatch, tmp_path):
    def refuse(kw):
        if "extra_body" in kw:
            return "temperature: this parameter is not supported for this model"
        if kw["tool_choice"].get("type") == "tool":
            return "tool_choice: type \"tool\" and \"any\" are not supported for this model."
        return None

    calls = _client_that(monkeypatch, refuse)
    monkeypatch.setenv("MVP_MODEL", "claude-some-future-model")  # not in the docs list, so it is learned from the 400s
    advisor.take_param_drops()
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("what is the capital of France", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "off_topic" and len(calls) == 3  # one call per parameter dropped, then the call that works
    assert "extra_body" not in calls[2] and calls[2]["tool_choice"] == {"type": "auto"}
    line = json.loads((tmp_path / "requests.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert line["param_dropped"] == ["temperature", "tool_choice"] and line["model"] == "claude-some-future-model"
    advisor.call_model("n", TODAY2, {})
    assert len(calls) == 4  # remembered for that model: no wasted attempts


def test_a_400_about_anything_else_is_not_retried_and_its_message_is_kept(monkeypatch, tmp_path):
    message = "max_tokens: 1500 is greater than the maximum allowed for this model. " + "x" * 300
    calls = _client_that(monkeypatch, lambda kw: message)
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "error" and len(calls) == 1
    line = json.loads((tmp_path / "requests.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert line["error"].startswith("BadRequestError 400: max_tokens: 1500 is greater than the maximum") and len(line["error"]) <= 200
    assert "Sofa" not in json.dumps(line) and "param_dropped" not in line


def test_the_eval_csv_error_column_carries_the_api_message_and_no_note_text(monkeypatch):
    from mvp.eval import run_scenarios

    _client_that(monkeypatch, lambda kw: "model: claude-sonnet-5-5 does not accept this request shape")
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    rows, _ = run_scenarios.run_all([{"id": "s1", "note": "Sofa deep clean please.", "assumed_today": "2026-12-11"}], 1)
    err = rows[0]["error"]
    assert err.startswith("BadRequestError 400: model: claude-sonnet-5-5 does not accept") and len(err) <= 200
    assert "Sofa" not in err


# ---------------------------------------------------------------- a bad answer is explained by class (D46)
def _scripted_client(monkeypatch, responses):
    """A fake SDK client that returns the given responses in turn (the last one repeats). Returns the list of calls."""
    import anthropic

    calls = []

    class Messages:
        def create(self, **kw):
            calls.append(kw)
            return responses[min(len(calls), len(responses)) - 1]

    class Client:
        def __init__(self, **kw):
            self.messages = Messages()

    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("CLAUDE_API_KEY", "k")
    monkeypatch.setattr(advisor, "_DROPPED_PARAMS", {})
    return calls


def _resp(stop_reason, tool_input=None, text=None):
    import types

    blocks = []
    if text is not None:
        blocks.append(types.SimpleNamespace(type="text", text=text))
    if tool_input is not None:
        blocks.append(types.SimpleNamespace(type="tool_use", input=tool_input))
    return types.SimpleNamespace(stop_reason=stop_reason, content=blocks)


def _last_log(tmp_path):
    return json.loads((tmp_path / "requests.jsonl").read_text(encoding="utf-8").splitlines()[-1])


def test_an_answer_with_no_tool_call_is_logged_by_stop_reason_and_never_by_its_text(monkeypatch, tmp_path):
    _scripted_client(monkeypatch, [_resp("end_turn", text="SECRET-WORDS here is my answer in prose")])
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "bad_output" and r.error == "stop_reason=end_turn tool_call=no json_parsed=no"
    line = _last_log(tmp_path)
    assert line["error"] == r.error and "SECRET-WORDS" not in json.dumps(line) and "Sofa" not in json.dumps(line)


def test_a_tool_call_with_an_unusable_structure_says_the_json_parsed_but_the_shape_was_wrong(monkeypatch, tmp_path):
    _scripted_client(monkeypatch, [_resp("tool_use", tool_input={"needs": "not a list"})])
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "bad_output"
    assert r.error == "InvalidStructure stop_reason=tool_use tool_call=yes json_parsed=yes"
    assert _last_log(tmp_path)["error"] == r.error


def test_the_eval_csv_error_column_carries_the_bad_output_reason_class(monkeypatch):
    from mvp.eval import run_scenarios

    _scripted_client(monkeypatch, [_resp("max_tokens", tool_input={"needs": "cut"})])
    rows, _ = run_scenarios.run_all([{"id": "s1", "note": "Sofa deep clean please.", "assumed_today": "2026-12-11"}], 1)
    assert rows[0]["status"] == "bad_output" and "stop_reason=max_tokens" in rows[0]["error"] and "Sofa" not in rows[0]["error"]


# ---------------------------------------------------------------- room for a long answer (D47)
def test_every_model_is_given_room_for_a_long_answer_and_a_cut_off_answer_is_reported_as_such(monkeypatch, tmp_path):
    calls = _scripted_client(monkeypatch, [_resp("end_turn", tool_input={"off_topic": True, "needs": []})])
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-some-other-model"):
        monkeypatch.setenv("MVP_MODEL", model)
        advisor.call_model("n", TODAY2, {})
        assert calls[-1]["max_tokens"] == advisor.MAX_TOKENS == 4096, model
    # a long answer that is cut off at the limit is a bad answer with the class "max_tokens", not a silent success
    _scripted_client(monkeypatch, [_resp("max_tokens", tool_input={"needs": "cut off in the middle"})])
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "bad_output" and "stop_reason=max_tokens" in r.error


# ---------------------------------------------------------------- one retry for a cut-off answer or a text-only answer (D48)
GOOD_TOOL_INPUT = {"off_topic": False, "needs": [{
    "need": "Sofa deep clean", "type": "one_off", "decision": "skip", "reason": "x", "confidence": "medium",
    "evidence": "Sofa deep clean please"}]}


def test_an_answer_cut_off_at_max_tokens_is_asked_again_once_with_a_higher_limit(monkeypatch, tmp_path):
    calls = _scripted_client(monkeypatch, [_resp("max_tokens", tool_input={"needs": "cut"}), _resp("tool_use", tool_input=GOOD_TOOL_INPUT)])
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "ok" and [n.need for n in r.needs] == ["Sofa deep clean"]
    assert [c["max_tokens"] for c in calls] == [4096, 8192]
    assert _last_log(tmp_path)["model_retries"] == ["max_tokens"]
    # cut off twice: one retry only, then the explained failure
    calls = _scripted_client(monkeypatch, [_resp("max_tokens", tool_input={"needs": "cut"})])
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=advisor.DailyLimit(tmp_path / "d.json", 100),
                          log_dir=tmp_path, cycles={})
    assert r.status == "bad_output" and len(calls) == 4  # two model calls per attempt, two attempts (D37), never more
    assert "stop_reason=max_tokens" in r.error


def test_a_text_only_answer_is_asked_again_once_telling_it_to_use_only_the_tool(monkeypatch, tmp_path):
    calls = _scripted_client(monkeypatch, [_resp("end_turn", text="Here is my answer in words"),
                                           _resp("tool_use", tool_input=GOOD_TOOL_INPUT)])
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.status == "ok" and len(calls) == 2
    assert "Answer only by calling the report_needs tool" not in calls[0]["system"]
    assert "Answer only by calling the report_needs tool. Do not reply in plain text." in calls[1]["system"]
    assert _last_log(tmp_path)["model_retries"] == ["no_tool_call"]
    # text twice: the explained failure, no third call inside one attempt
    calls = _scripted_client(monkeypatch, [_resp("end_turn", text="prose")])
    r = advisor.make_plan("Sofa deep clean please", today=TODAY2, caller=None, limiter=advisor.DailyLimit(tmp_path / "d.json", 100),
                          log_dir=tmp_path, cycles={})
    assert r.status == "bad_output" and r.error == "stop_reason=end_turn tool_call=no json_parsed=no"
