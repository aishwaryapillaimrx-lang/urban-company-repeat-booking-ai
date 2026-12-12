"""The MVP page renders and handles input safely. No network: with no key, the button
shows a plain message."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from mvp.logic import advisor

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "mvp" / "app" / "mvp_app.py")


def _fresh() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60).run()


def _run() -> AppTest:
    """The page with the sample sofa note typed into the box (the box itself starts empty)."""
    at = _fresh()
    at.text_area(key="note_box").set_value(advisor.EXAMPLE_NOTE).run()
    return at


def test_page_has_note_box_button_and_the_independence_line():
    at = _fresh()
    assert not at.exception
    assert at.text_area[0].value == ""  # the box starts empty, with a placeholder
    assert at.text_area[0].placeholder.startswith("For example: sofa deep clean in September")
    assert [b.label for b in at.button] == [
        "Sample note: English", "Sample note: Hinglish", "Sample note: Hindi", "Sample note: unclear", "Make my plan"]
    texts = " ".join(c.value for c in at.caption) + " ".join(m.value for m in at.markdown)
    assert "A concept for Urban Company. An independent prototype, not affiliated with or endorsed by Urban Company." in texts
    assert at.title[0].value == "Home-service timing advisor"
    assert "never book anything and never contact anyone" in texts
    assert not at.text_input  # no login or email field


def test_empty_note_and_missing_key_show_plain_messages(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)  # keep test runs out of the real logs and daily count
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 50))
    at = _run()
    at.text_area[0].set_value("   ").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and any("short note" in w.value for w in at.warning)
    at.text_area[0].set_value("Sofa deep clean next month").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and any("API key" in w.value for w in at.warning)


# ---------------- follow-up answers and linked plans
def _need(**kw):
    base = {
        "need": "AC service", "service_key": None, "type": "cycle", "decision": "nudge_now", "nudge_date": None,
        "followup_question": None, "reason": "Worth checking now.", "confidence": "medium",
        "last_service_date": None, "next_need_date": None, "date_from_note": False,
    }
    base.update(kw)
    return base


def _fake_ai(monkeypatch, tmp_path, replies):
    """Swap the real AI call for a fake that returns each reply in turn and remembers what it was
    sent."""
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 50))
    sent = []

    def fake_call(note, today, cycles):
        sent.append(note)
        return replies[min(len(sent), len(replies)) - 1]

    monkeypatch.setattr(advisor, "call_model", fake_call)
    return sent


def _buttons(at, label):
    return [b for b in at.button if b.label == label]


def test_every_question_has_an_answer_box_and_update_reruns_the_plan(tmp_path, monkeypatch):
    ask = _need(decision="ask_followup", followup_question="When was it last serviced?", assumed_decision="nudge_now",
                assumption="Assuming it was a while ago.")
    done = _need(decision="nudge_now", reason="Serviced in June, so check it now.")
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": [ask]}, {"off_topic": False, "needs": [done]}])
    at = _run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception
    assert len(at.text_input) == 1 and len(_buttons(at, "Update my plan")) == 1  # a box under the question
    page = " ".join(m.value for m in at.markdown)
    assert "When was it last serviced?" in page and "assumed" in page and "Assuming it was a while ago." in page

    at.text_input[0].set_value("In June").run()
    _buttons(at, "Update my plan")[0].click().run()
    assert not at.exception and len(sent) == 2
    assert "Follow-up answers" in sent[1] and "In June" in sent[1] and "When was it last serviced?" in sent[1]
    assert len(at.text_input) == 0 and not _buttons(at, "Update my plan")  # no question left, nothing to answer
    assert any("Remind you" in m.value for m in at.markdown)  # the code writes the reason for a computed date


def test_update_with_no_answer_asks_for_one_and_does_not_call_the_ai(tmp_path, monkeypatch):
    ask = _need(decision="ask_followup", followup_question="Which room?", assumed_decision="skip", assumption="Assuming the hall.")
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": [ask]}])
    at = _run()
    _buttons(at, "Make my plan")[0].click().run()
    _buttons(at, "Update my plan")[0].click().run()
    assert not at.exception and len(sent) == 1
    assert any("Type an answer in at least one box first." in w.value for w in at.warning)


def test_page_shows_the_occasion_link_and_hides_the_window_line_when_unknown(tmp_path, monkeypatch):
    needs = [
        _need(need="Guests visiting", type="occasion", decision="nudge_later", nudge_date="2030-06-01",
              next_need_date="2030-06-10", date_from_note=True, reason="They arrive on the 10th."),
        _need(need="Sofa deep clean", before_occasion=True, occasion_name="Guests visiting", do_by="2030-06-05",
              reason="Do it before they arrive."),
        _need(need="Dripping tap", type="reactive", decision="nudge_now", reason="Fix it.", urgent=True,
              evidence="the tap is dripping"),
    ]
    _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": needs}])
    at = _run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    assert "Before Guests visiting (10 Jun 2030):** Sofa deep clean (by 5 Jun 2030)" in page
    assert "aim to have it done by **5 Jun 2030**" in page
    assert "This looks urgent, so book it now." in page and "already happening" not in page
    assert not any("Window check" in c.value for c in at.caption)  # no repeating need has enough dates
    assert "Do you want any sofa deep clean before guests visiting?" not in page  # it is already in the plan
    assert "Can sofa deep clean wait until after the guests visit?" in page  # the question sits on the sofa's card
    assert len(at.text_input) == 1  # ...with somewhere to answer it


def test_later_cards_show_a_human_date_and_no_iso_dates_appear(tmp_path, monkeypatch):
    import re
    from datetime import date, timedelta

    last = date.today() - timedelta(days=30)  # a last-done date cannot be in the future (D35)
    needs = [
        _need(need="Sofa deep clean", service_key="sofa_deep_clean", decision="nudge_now", last_service_date=last.isoformat(),
              reason="Worth doing soon."),
        _need(need="Pest control", type="cycle", decision="ask_followup", followup_question="Which room?",
              assumed_decision="nudge_later", assumed_date="2030-08-05", assumption="Assuming the kitchen."),
    ]
    _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": needs}])
    at = _run()
    at.text_area[0].set_value(f"Sofa deep clean in {last:%B} and pest control please.").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown) + " " + " ".join(c.value for c in at.caption)
    assert f"Remind you later: {advisor.format_date(last + timedelta(days=180))}" in page  # last + 180 days, computed
    assert "If you don't answer: **Remind you later: 5 Aug 2030**" in page
    assert not re.search(r"\d{4}-\d{2}-\d{2}", page)  # no ISO dates anywhere on the page


def test_page_shows_how_a_time_word_was_read_and_keeps_the_occasion_as_its_own_card(tmp_path, monkeypatch):
    needs = [
        _need(need="AC service", service_key="ac_servicing", decision="nudge_now", last_service_date="2019-06-01",
              time_phrase="last summer"),
        _need(need="Guests visiting", type="occasion", decision="nudge_now", time_phrase="in two weeks",
              date_from_note=True, reason="Guests arrive soon."),
        _need(need="Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name="Guests visiting",
              do_by="2099-01-01"),
    ]
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": needs}])
    at = _run()
    at.text_area[0].set_value("AC serviced last summer. Guests in two weeks. Sofa deep clean.").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown) + " " + " ".join(c.value for c in at.caption)
    assert 'Assuming "last summer" means summer ' in page and 'Assuming "in two weeks" means ' in page
    assert "Time words resolved by the app" in sent[0]  # the AI was given the resolved meanings
    # separate cards (the AC under its one canonical name)
    assert "**Guests visiting**" in page and "**Sofa deep clean**" in page and "**AC servicing**" in page
    assert "Do you want any sofa deep clean before guests visiting?" not in page


# ---------------- friendly messages, never an error page
def test_reaching_the_daily_cap_shows_a_friendly_message(tmp_path, monkeypatch):
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": [_need()]}])
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 1))  # cap of one a day
    at = _run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and not at.warning  # the first request works
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and len(sent) == 1  # the second never reached the AI
    messages = [w.value for w in at.warning]
    assert messages == ["This prototype has reached its limit for today. Please try again tomorrow."]
    assert not at.error  # a plain warning, not an error box or a traceback


def test_an_api_failure_shows_a_friendly_message_without_details(tmp_path, monkeypatch):
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 50))

    def broken(note, today, cycles):
        raise RuntimeError("401 invalid x-api-key sk-ant-this-must-never-be-shown")

    monkeypatch.setattr(advisor, "call_model", broken)
    at = _run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and not at.error
    shown = " ".join(w.value for w in at.warning) + " ".join(m.value for m in at.markdown)
    assert "Something went wrong while making your plan. Please try again in a minute." in shown
    assert "sk-ant" not in shown and "401" not in shown  # no internal details reach the page
    # and the log line has no error text either
    log = (tmp_path / "requests.jsonl").read_text(encoding="utf-8")
    assert "sk-ant" not in log and '"status": "error"' in log


# ---------------------------------------------------------------- updating the plan
DOOR_NOTE = "Guests are coming soon and the cabinet door is broken."


def _guests_and_door():
    from datetime import date, timedelta

    guests_day = date.today() + timedelta(days=40)  # a real, near date, so the answer can move the card
    return [
        _need(need="Guests visiting", type="occasion", decision="nudge_later", nudge_date=(guests_day - timedelta(days=5)).isoformat(),
              next_need_date=guests_day.isoformat(), date_from_note=True, reason="They arrive soon."),
        _need(need="Fix cabinet door", type="one_off", decision="skip", before_occasion=True, occasion_name="Guests visiting"),
    ]


def test_update_shows_one_line_note_and_the_answer_moves_that_card(tmp_path, monkeypatch):
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": _guests_and_door()}])
    at = _run()
    at.text_area[0].set_value(DOOR_NOTE).run()
    _buttons(at, "Make my plan")[0].click().run()
    page = " ".join(m.value for m in at.markdown)
    assert "Remind you now" in page and "Can fix cabinet door wait until after the guests visit?" in page
    at.text_input[0].set_value("after the guests").run()
    _buttons(at, "Update my plan")[0].click().run()
    assert not at.exception and len(sent) == 2
    assert "after the guests" in sent[1] and "Follow-up answers" in sent[1]  # the answer reached the prompt
    assert any(s.value == "Updated using your answers." for s in at.success)
    page = " ".join(m.value for m in at.markdown)
    from datetime import date, timedelta

    assert f"Remind you later: {advisor.format_date(date.today() + timedelta(days=41))}" in page
    assert "You said this can wait" in page


def test_a_failed_update_keeps_the_plan_shows_a_message_and_is_not_counted(tmp_path, monkeypatch):
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)
    limiter = advisor.DailyLimit(tmp_path / "count.json", 50)
    monkeypatch.setattr(advisor, "_default_limit", limiter)
    calls = []

    def flaky(note, today, cycles):
        calls.append(note)
        if len(calls) == 1:
            return {"off_topic": False, "needs": _guests_and_door()}
        raise advisor.ModelError("error")

    monkeypatch.setattr(advisor, "call_model", flaky)
    at = _run()
    at.text_area[0].set_value(DOOR_NOTE).run()
    _buttons(at, "Make my plan")[0].click().run()
    at.text_input[0].set_value("not this week").run()
    _buttons(at, "Update my plan")[0].click().run()
    assert not at.exception and not at.error
    assert any(w.value == "I couldn't update the plan, please try again." for w in at.warning)
    assert any("Fix cabinet door" in m.value for m in at.markdown)  # the earlier plan is still on the page
    count = __import__("json").loads((tmp_path / "count.json").read_text())["count"]
    assert count == 1  # the failed update did not use up a request


def test_the_occasion_card_shows_skip_covered_and_its_related_needs_below_the_service_cards(tmp_path, monkeypatch):
    needs = [
        _need(need="Relatives visiting", type="occasion", decision="nudge_now", next_need_date="2099-06-10", date_from_note=True,
              suggested_services=["bathroom_deep_clean"]),
        _need(need="Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name="Relatives visiting",
              do_by="2099-06-05"),
    ]
    _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": needs}])
    at = _run()
    at.text_area[0].set_value("Relatives are visiting. The sofa needs a deep clean.").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception
    page = " ".join(m.value for m in at.markdown)
    # services first, the occasion after
    assert page.index("**Sofa deep clean**") < page.index("**Relatives visiting**")
    assert ":gray-badge[Skip - covered by the services above]" in page
    assert "Related needs, each with its own card above: Sofa deep clean." in page
    assert "Do you want a bathroom deep clean before the relatives visit?" in page and "bathroom_deep_clean" not in page


# ---------------------------------------------------------------- example notes (D52)
EXAMPLE_TEXTS = {
    "Sample note: English": "Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping.",
    "Sample note: Hinglish": "Bathroom ki cleaning pichle mahine karwayi thi. Mehmaan agle hafte aa rahe hain aur geyser se awaaz aa rahi hai.",
    "Sample note: Hindi": "सोफे की सफाई अक्टूबर में हुई थी, अगले हफ्ते मेहमान आ रहे हैं।",
    "Sample note: unclear": "I think the water purifier needs looking at, not sure when it was last done.",
}


def test_the_page_shows_the_example_row_and_the_four_invented_examples():
    at = _run()
    assert any("Tap a sample note to fill the box. Nothing is sent until you press Make my plan." in c.value for c in at.caption)
    assert [b.label for b in at.button][:4] == list(EXAMPLE_TEXTS)  # short labels with visible text
    assert at.text_area[0].max_chars == advisor.MAX_INPUT_CHARS  # the 800-character limit is the same box
    assert any("don't type phone numbers" in c.value for c in at.caption)  # the privacy sentence stays
    assert all(len(t) < advisor.MAX_INPUT_CHARS for t in EXAMPLE_TEXTS.values())


def test_an_example_fills_the_box_and_makes_no_model_call(tmp_path, monkeypatch):
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": True, "needs": []}])
    at = _run()
    for label, text in EXAMPLE_TEXTS.items():
        _buttons(at, label)[0].click().run()
        assert not at.exception and at.text_area[0].value == text, label
        assert sent == [] and at.session_state["result"] is None  # nothing was sent, no plan was made
        assert not [m for m in at.markdown if "Your plan" in m.value]


def test_a_chosen_example_still_goes_through_the_normal_plan_path_and_the_daily_cap(tmp_path, monkeypatch):
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": []}])
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "cap.json", 0))  # a cap of zero
    at = _run()
    _buttons(at, "Sample note: Hindi")[0].click().run()
    _buttons(at, "Make my plan")[0].click().run()
    assert sent == []  # the cap stopped it: choosing an example does not bypass it
    assert any("limit" in w.value.lower() for w in at.warning)


def test_a_typed_note_is_the_one_that_gets_planned(monkeypatch):
    seen = []

    def fake_make_plan(note, *args, **kwargs):
        seen.append(note)
        return advisor.Result("empty", "stop", [], False, 0, {}, "")

    monkeypatch.setattr(advisor, "make_plan", fake_make_plan)
    at = _fresh()
    at.text_area(key="note_box").set_value("Geyser serviced in March, painting before Diwali").run()
    _buttons(at, "Make my plan")[0].click().run()
    assert seen == ["Geyser serviced in March, painting before Diwali"]


def test_an_empty_box_gives_a_friendly_message_and_makes_no_model_call(tmp_path, monkeypatch):
    sent = _fake_ai(monkeypatch, tmp_path, [{"off_topic": False, "needs": []}])
    at = _fresh()
    _buttons(at, "Make my plan")[0].click().run()
    assert not at.exception and any("short note" in w.value for w in at.warning)
    assert sent == []
