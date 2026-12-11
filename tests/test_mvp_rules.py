"""Rule tests for the advisor, with the model mocked and only invented notes (D27 to D32)."""

from datetime import date

from mvp.logic import advisor

TODAY = date(2026, 12, 11)  # a Friday


def raw(name, type_="cycle", decision="nudge_now", **kw):
    base = {"need": name, "type": type_, "decision": decision, "reason": "Model wording.", "confidence": "medium",
            "service_key": None, "nudge_date": None, "followup_question": None, "last_service_date": None,
            "next_need_date": None, "date_from_note": False}
    base.update(kw)
    return base


def run(note, needs, tmp_path, today=TODAY, cycles=None, answers=None, extra=None):
    out = {"off_topic": False, "needs": needs}
    out.update(extra or {})
    limiter = advisor.DailyLimit(tmp_path / "c.json", 1000)
    return advisor.make_plan(note, today=today, caller=lambda n, t, c: out, limiter=limiter, log_dir=tmp_path,
                             cycles=CYCLES if cycles is None else cycles, answers=answers)


CYCLES = {}


def by_name(result):
    return {n.need: n for n in result.needs}


# ---------------------------------------------------------------- FIX 1: repairs
def test_non_urgent_faults_with_no_deadline_are_now_with_book_it_soon(tmp_path):
    note = "The ceiling fan is rattling, the wardrobe door came off its hinge, the bathroom drain is slow and a hall light flickers."
    names = ["Rattling ceiling fan", "Wardrobe door off hinge", "Slow bathroom drain", "Flickering hall light"]
    # the model may even call them skip or put its own wording in: the code decides
    r = run(note, [raw(n, "repair", decision="skip", reason="This is a repair that is already happening.") for n in names], tmp_path)
    assert r.status == "ok" and len(r.needs) == 4
    for n in r.needs:
        assert n.decision == "nudge_now" and n.reason == "Book it soon." and not n.urgent
        assert "already" not in n.reason.lower()


def test_a_repair_is_skipped_only_when_the_note_says_it_is_already_arranged(tmp_path):
    note = "The electrician is coming tomorrow for the dead socket. Also a drawer handle is loose."
    needs = [raw("Dead socket", "repair", already_arranged=True), raw("Loose drawer handle", "repair")]
    got = by_name(run(note, needs, tmp_path))
    assert got["Dead socket"].decision == "skip" and "booked or arranged" in got["Dead socket"].reason
    assert got["Loose drawer handle"].decision == "nudge_now" and got["Loose drawer handle"].reason == "Book it soon."
    # the model claims it is arranged, but the note never says so: the claim is ignored
    note2 = "The balcony door sticks and will not close properly."
    got2 = by_name(run(note2, [raw("Sticking balcony door", "repair", already_arranged=True)], tmp_path))
    assert got2["Sticking balcony door"].decision == "nudge_now" and "already" not in got2["Sticking balcony door"].reason.lower()


def test_urgent_safety_wording_is_now_with_the_urgent_flag(tmp_path):
    cases = ["Sparking socket in the study", "Water leaking from the bedroom ceiling", "No power in the kitchen",
             "Gas smell near the stove", "Geyser not working at all"]
    for name in cases:
        n = run("x " + name.lower(), [raw(name, "repair", decision="skip")], tmp_path).needs[0]  # even typed as a plain repair
        assert n.decision == "nudge_now" and n.urgent, name
        assert n.reason == "This looks urgent, so book it now." and "already" not in n.reason.lower()
    # the model's own urgent flag is honoured as well
    n = run("the pipe is bad", [raw("Pipe trouble", "repair", urgent=True)], tmp_path).needs[0]
    assert n.urgent and n.decision == "nudge_now"


def test_a_repair_before_an_occasion_keeps_its_deadline_reason(tmp_path):
    note = "Guests arrive on 20 Dec and the study window is jammed."
    needs = [raw("Guests arriving", "occasion", decision="nudge_later", next_need_date="2026-12-20", date_from_note=True),
             raw("Jammed study window", "repair", before_occasion=True, occasion_name="Guests arriving")]
    n = by_name(run(note, needs, tmp_path))["Jammed study window"]
    assert n.decision == "nudge_now" and "before the guests arrive on 20 Dec 2026" in n.reason and "Book it soon" not in n.reason


# ---------------------------------------------------------------- FIX 2: seasonal dates stay inside the cycle range
AC = {"label": "AC servicing", "typical_range_days": [180, 365], "source_url": "https://example.org/ac",
      "seasonal_target_month": 3, "aliases": ["ac"]}
SOFA = {"label": "Sofa", "typical_range_days": [180, 365], "source_url": "https://example.org/sofa"}


def test_seasonal_date_is_inside_the_range_for_last_done_dates_across_the_year():
    from datetime import timedelta

    bad = []
    d = date(2025, 1, 1)
    while d < date(2027, 1, 1):  # every 9 days over two years: every season, both before and after a March
        for today in (date(2026, 6, 1), date(2026, 12, 11), date(2027, 5, 20)):
            due = advisor._due_date(AC, d, today)
            lo, hi = d + timedelta(days=180), d + timedelta(days=365)
            if not (lo <= due <= hi):
                bad.append((d, today, due))
        d += timedelta(days=9)
    assert not bad, bad[:3]


def test_nearest_season_before_earliest_due_uses_earliest_and_never_jumps_a_year():
    last = date(2026, 12, 1)  # earliest 30 May 2027, latest 1 Dec 2027; the next reminder season is 1 Feb 2027 (too early)
    due = advisor._due_date(AC, last, date(2026, 12, 11))
    assert due == date(2027, 5, 30) and due <= date(2027, 12, 1)
    # last done in September 2026: the 1 Feb 2027 reminder is inside [Mar 2027, Sep 2027]? it is not (before), so earliest
    assert advisor._due_date(AC, date(2026, 9, 1), date(2026, 12, 11)) == date(2027, 2, 28)
    # a season date that does fall inside the range is used
    assert advisor._due_date(AC, date(2026, 5, 1), date(2026, 12, 11)) == date(2027, 2, 1)


def test_the_clamp_pulls_any_later_date_back_into_the_range():
    bounds = advisor.cycle_bounds(AC, date(2026, 6, 1))
    assert advisor.clamp_to_bounds(date(2030, 1, 1), bounds) == bounds[1]
    assert advisor.clamp_to_bounds(date(2020, 1, 1), bounds) == bounds[0]
    assert advisor.clamp_to_bounds(date(2027, 1, 1), bounds) == date(2027, 1, 1)
    need = advisor.Need(need="x", type="cycle", decision="nudge_later", reason="", confidence="low")
    advisor._set_plan(need, date(2031, 3, 1), date(2026, 12, 11), bounds)
    assert need.nudge_date == bounds[1]


def test_unspecified_year_last_summer_and_last_winter_stay_in_range(tmp_path):
    cyc = {"ac_servicing": AC}
    for phrase, expect_in in (("last summer", None), ("last winter", None)):
        note = f"My AC was serviced {phrase}."
        n = run(note, [raw("AC servicing", service_key="ac_servicing", time_phrase=phrase)], tmp_path, cycles=cyc).needs[0]
        assert n.basis is not None
        lo, hi = n.basis["lo"], n.basis["hi"]
        mid = lo + (hi - lo) / 2
        from datetime import timedelta
        bounds = (mid + timedelta(days=180), mid + timedelta(days=365))
        assert bounds[0] <= n.due_on <= bounds[1], (phrase, n.due_on, bounds)
        if n.decision == "nudge_later":
            assert bounds[0] <= n.nudge_date <= bounds[1]


def test_a_reminder_that_is_not_in_season_does_not_talk_about_the_season(tmp_path):
    cyc = {"ac_servicing": AC}
    n = run("AC serviced on 1 December 2026.", [raw("AC servicing", service_key="ac_servicing", last_service_date="2026-12-01")],
            tmp_path, cycles=cyc).needs[0]
    assert n.decision == "nudge_later" and n.nudge_date == date(2027, 5, 30)
    assert "best done before" not in n.reason.lower() and "late May 2027" in n.reason


# ---------------------------------------------------------------- FIX 3: household factors shorten the cycle
REAL = advisor.load_cycles()


def keyed(name, key, **kw):
    return raw(name, service_key=key, decision="nudge_now", **kw)


def test_factors_are_found_anywhere_in_the_note_and_negations_are_ignored():
    from mvp.logic import rules

    assert rules.household_factors("We have two small children and a dog at home.") == {"small_children", "pets"}
    assert rules.household_factors("There are no pets and no kids here.") == set()
    assert "small_children" in rules.household_factors("Ghar mein chhote bachche hain.")
    assert rules.household_factors("Family of 6, AC runs all day, we live on the ground floor.") == {
        "large_family", "heavy_daily_use", "ground_floor"}
    assert rules.household_factors("nothing relevant", from_model=["pets", "made_up_factor"]) == {"pets"}


def test_a_large_family_in_another_sentence_shortens_the_bathroom_cycle_and_the_reason_says_so(tmp_path):
    base = "Bathroom deep clean was done on 5 December 2026."
    with_factor = base + " There are seven of us at home, a big family."
    n0 = run(base, [keyed("Bathroom deep clean", "bathroom_deep_clean", last_service_date="2026-12-05")], tmp_path, cycles=REAL).needs[0]
    n1 = run(with_factor, [keyed("Bathroom deep clean", "bathroom_deep_clean", last_service_date="2026-12-05")], tmp_path, cycles=REAL).needs[0]
    assert n0.due_on == date(2026, 12, 19) and n1.due_on == date(2026, 12, 12)  # 14 days vs the weekly factor
    assert "shorter cycle" not in n0.reason
    assert "With a large household I'm using the shorter cycle (about every 7 days)" in n1.reason
    assert "Typical range: 14–30 days. With a large household: about every 7 days." == n1.cycle_note


def test_the_factor_makes_a_service_due_now_that_would_otherwise_be_later(tmp_path):
    # AC last serviced on 1 May 2026: normally a February reminder; with heavy daily use it is overdue now
    base = "The AC was serviced on 1 May 2026."
    plain = run(base, [keyed("AC servicing", "ac_servicing", last_service_date="2026-05-01")], tmp_path, cycles=REAL).needs[0]
    heavy = run(base + " It runs all day because of the heat.", [keyed("AC servicing", "ac_servicing", last_service_date="2026-05-01")],
                tmp_path, cycles=REAL).needs[0]
    assert plain.decision == "nudge_later" and plain.nudge_date == date(2027, 2, 1)
    assert heavy.decision == "nudge_now" and heavy.due_on == date(2026, 10, 28)
    assert "With heavy daily use I'm using the shorter cycle (about every 180 days)" in heavy.reason


def test_a_factor_is_applied_for_every_service_that_lists_it(tmp_path):
    from mvp.logic import rules

    wording = {"small_children": "We have small children.", "pets": "We have a dog.", "heavy_daily_use": "It is used daily.",
               "dusty_area": "The area is dusty.", "older_building": "It is an old building.", "ground_floor": "We live on the ground floor.",
               "near_drains": "We are near a drain.", "large_family": "We are a big family.", "heavy_cooking": "There is heavy cooking.",
               "recent_move": "We just moved into a new flat.", "renovation": "The renovation finished last week."}
    seen = 0
    for key, entry in REAL.items():
        for rule in entry.get("shorter_if_rules") or []:
            for f in rule["factors"]:
                eff, info = rules.apply_factors(entry, rules.household_factors(wording[f]))
                assert info and info["days"] == rule["days"], (key, f)
                assert eff["typical_range_days"][0] <= entry["typical_range_days"][0] and eff["typical_range_days"][1] <= rule["days"]
                seen += 1
    assert seen >= 10  # every factor of every service in the file was exercised


def test_pets_and_children_apply_to_the_sofa_and_unrelated_factors_do_not(tmp_path):
    note = "Sofa deep clean was done on 1 October 2026. We have a toddler and a cat."
    n = run(note, [keyed("Sofa deep clean", "sofa_deep_clean", last_service_date="2026-10-01")], tmp_path, cycles=REAL).needs[0]
    assert "With pets and small children I'm using the shorter cycle (about every 180 days)" in n.reason
    other = run("Sofa deep clean was done on 1 October 2026. The kitchen sees heavy cooking.",
                [keyed("Sofa deep clean", "sofa_deep_clean", last_service_date="2026-10-01")], tmp_path, cycles=REAL).needs[0]
    assert "shorter cycle" not in other.reason  # the sofa does not list heavy cooking


# ---------------------------------------------------------------- FIX 4: the person's own stated cycle
def test_own_cycle_phrasings_in_english_hinglish_and_hindi_become_days():
    from mvp.logic import rules

    cases = {
        "I get the plants watered every two weeks": 14, "She comes weekly": 7, "monthly polish": 30, "every 3 months": 90,
        "once a month": 30, "twice a year": 182, "quarterly": 91, "every other week": 14, "fortnightly": 14,
        "har do hafte": 14, "har hafte": 7, "har mahine": 30, "har 3 mahine": 90, "har teen mahine": 90,
        "mahine mein ek baar": 30, "हर महीने": 30, "हर दो हफ्ते": 14, "हर हफ्ते": 7, "हर तीन महीने": 90, "हर साल": 365,
    }
    for text, days in cases.items():
        got = rules.cycle_expressions(text)
        assert got and got[0]["days"] == days, (text, got)
    assert rules.cycle_expressions("the sofa is old and big") == []


def own(note, name, key, last, tmp_path, today=TODAY, phrase=None, **kw):
    kw.setdefault("evidence", " ".join(note.split()[:12]))  # a real model quotes the note, in the note's own language
    n = raw(name, service_key=key, last_service_date=last, own_cycle_phrase=phrase, **kw)
    return run(note, [n], tmp_path, today=today, cycles=REAL).needs[0]


def test_own_cycle_replaces_the_table_and_the_card_shows_the_real_date_with_a_later_badge(tmp_path):
    # the table says 180 to 365 days for a sofa; the person says every two weeks
    note = "Our sofa gets a deep clean every two weeks. The last one was on 8 December 2026."
    n = own(note, "Sofa deep clean", "sofa_deep_clean", "2026-12-08", tmp_path, today=date(2026, 12, 11))
    assert n.decision == "nudge_now" and n.due_on == date(2026, 12, 22)  # 14 days is within two weeks: "now"
    assert n.reason == "You do this every 2 weeks. Last done on 8 Dec 2026, so the next one is due on 22 Dec 2026, which is very soon."
    assert n.cycle_note == "Your own cycle: every 2 weeks."
    later = own("Sofa clean monthly, last on 8 December 2026.", "Sofa deep clean", "sofa_deep_clean", "2026-12-08", tmp_path, today=date(2026, 12, 11))
    assert later.decision == "nudge_later" and later.nudge_date == date(2027, 1, 7)
    assert later.reason == "You do this every month. Last done on 8 Dec 2026, so the next one is due on 7 Jan 2027."
    assert "computed" not in later.reason.lower()


def test_an_overdue_own_cycle_is_now_and_shows_the_date_that_passed(tmp_path):
    n = own("The balcony plants are cleaned every 2 weeks, last on 1 November 2026.", "Balcony cleaning", None, "2026-11-01", tmp_path)
    assert n.decision == "nudge_now" and n.due_on == date(2026, 11, 15)
    assert n.reason == "You do this every 2 weeks. Last done on 1 Nov 2026, so the next one was due on 15 Nov 2026, which has passed."


def test_hinglish_and_hindi_own_cycles_work_end_to_end(tmp_path):
    n1 = own("Bathroom ki safai har do hafte hoti hai, aakhri baar 1 December 2026 ko.", "Bathroom cleaning", "bathroom_deep_clean",
             "2026-12-01", tmp_path, today=date(2026, 12, 11))
    assert n1.due_on == date(2026, 12, 15) and "every 2 weeks" in n1.reason and "15 Dec 2026" in n1.reason
    n2 = own("हर महीने बाथरूम सफाई करवाते हैं, पिछली बार 5 दिसंबर 2026।", "Bathroom cleaning", "bathroom_deep_clean",
             "2026-12-05", tmp_path, today=date(2026, 12, 11), phrase="हर महीने")
    assert n2.due_on == date(2027, 1, 4) and n2.decision == "nudge_later" and "4 Jan 2027" in n2.reason


def test_the_wording_must_sit_with_the_right_service_and_the_model_quote_is_checked(tmp_path):
    note = "The sofa is cleaned every two weeks. The AC is serviced once a year, last on 1 March 2026."
    ac = own(note, "AC servicing", "ac_servicing", "2026-03-01", tmp_path, today=date(2026, 12, 11))
    assert "own cycle: every year" in (ac.cycle_note or "").lower() and ac.due_on == date(2027, 3, 1)
    # a quote the note does not contain is ignored: the table range applies
    fake = own("The sofa was cleaned on 1 October 2026.", "Sofa deep clean", "sofa_deep_clean", "2026-10-01", tmp_path, phrase="every week")
    assert fake.cycle_note.startswith("Typical range")


def test_without_a_last_date_the_own_cycle_asks_for_it_and_states_an_assumption(tmp_path):
    n = own("We clean the kitchen every month.", "Kitchen deep clean", "kitchen_deep_clean", None, tmp_path, decision="nudge_later")
    assert n.decision == "ask_followup" and n.followup_question == "When did you last have it done?"
    assert n.assumed_decision == "nudge_now" and "Assuming it was last done a while ago" in n.assumption


# ---------------------------------------------------------------- FIX 5: occasion cards and needs the note never named
def test_an_occasion_never_carries_a_badge_of_its_own_and_lists_related_needs(tmp_path):
    note = "Relatives arrive on 20 December. The couch needs a deep clean and the AC needs a service."
    needs = [
        raw("Relatives visiting", "occasion", decision="nudge_now", next_need_date="2026-12-20", date_from_note=True),
        raw("Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name="Relatives visiting",
            do_by="2026-12-18", decision="nudge_now"),
        raw("AC servicing", service_key="ac_servicing", decision="nudge_now", last_service_date="2026-12-01"),
    ]
    r = run(note, needs, tmp_path, cycles=REAL)
    occ = [n for n in r.needs if n.type == "occasion"][0]
    assert occ.decision == "skip" and occ.nudge_date is None  # never "now" or "later" by itself
    assert occ.reason == "Related needs, each with its own card above: Sofa deep clean."
    assert r.needs[-1] is occ  # the occasion comes after the services it refers to
    sofa = [n for n in r.needs if n.need == "Sofa deep clean"][0]
    assert sofa.decision == "nudge_now"  # the service card still has its own decision
    for decision in ("nudge_now", "nudge_later", "ask_followup", "skip"):  # whatever the model says
        needs[0] = raw("Relatives visiting", "occasion", decision=decision, nudge_date="2026-12-15", next_need_date="2026-12-20",
                       followup_question="Which?" if decision == "ask_followup" else None)
        assert [n for n in run(note, needs, tmp_path, cycles=REAL).needs if n.type == "occasion"][0].decision == "skip"


def test_an_occasion_with_no_related_service_says_there_is_nothing_to_schedule(tmp_path):
    occ = run("My cousins are staying with us next week.", [raw("Cousins staying", "occasion", decision="nudge_now")], tmp_path).needs[0]
    assert occ.decision == "skip" and "nothing to schedule" in occ.reason


def test_a_need_the_note_never_names_is_dropped_and_one_service_is_not_three(tmp_path):
    note = "Pest control did the kitchen and bathrooms last month."
    needs = [
        raw("Pest control", service_key="pest_control_general", last_service_date="2026-11-10", evidence="Pest control did the kitchen"),
        raw("Kitchen deep clean", service_key="kitchen_deep_clean", evidence="a full kitchen deep clean"),  # invented quote
        raw("Bathroom deep clean", service_key="bathroom_deep_clean", evidence=""),  # no evidence at all
        raw("Carpet cleaning", evidence="the carpets were cleaned"),
    ]
    r = run(note, needs, tmp_path, cycles=REAL)
    assert [n.need for n in r.needs] == ["Pest control"]
    # three pest-control needs are one need
    triple = [raw(f"Pest control ({room})", service_key="pest_control_general", evidence="Pest control did the kitchen") for room in ("kitchen", "bathroom", "hall")]
    assert len(run(note, triple, tmp_path, cycles=REAL).needs) == 1


def test_aliases_count_as_naming_the_service_and_a_clean_request_for_a_room_is_a_need(tmp_path):
    cases = [
        ("The couch has stains.", "Sofa deep clean", "sofa_deep_clean"),
        ("The air conditioner is noisy.", "AC servicing", "ac_servicing"),
        ("Cockroaches are back in the flat.", "Pest control", "pest_control_general"),
        ("Please clean the bathrooms properly before the weekend.", "Bathroom deep clean", "bathroom_deep_clean"),
        ("Sofa ki safai karwani hai.", "Sofa deep clean", "sofa_deep_clean"),
    ]
    for note, name, key in cases:
        assert [n.need for n in run(note, [raw(name, service_key=key, evidence=note.rstrip("."))], tmp_path, cycles=REAL).needs] == [name], note
    # an alias is a whole word: "ac" is not found inside "place" or "back"
    # and a need with no evidence in the note is not a need; the person is asked which service, not told "off topic"
    r = run("This place is back to normal.", [raw("AC servicing", service_key="ac_servicing", evidence="AC servicing")], tmp_path, cycles=REAL)
    assert r.status == "ok" and [n.type for n in r.needs] == ["unclear"] and r.needs[0].decision == "ask_followup"


def test_nothing_named_in_the_note_gives_the_polite_message_and_no_cards(tmp_path):
    r = run("It is raining and I am bored today.", [raw("Sofa deep clean", service_key="sofa_deep_clean"), raw("Guests visiting", "occasion")],
            tmp_path, cycles=REAL, extra={"off_topic": True})
    assert r.status == "off_topic" and r.needs == []


def test_occasion_grammar_and_capitalisation():
    from mvp.logic import rules

    cases = {"Relatives visiting": "the relatives visit", "Guests arriving": "the guests arrive", "New Year party": "the New Year party",
             "new Year": "New Year", "Diwali": "Diwali", "Diwali celebrations": "the Diwali celebrations", "Moving house": "moving house",
             "Housewarming": "the housewarming", "Party": "the party"}
    for name, phrase in cases.items():
        assert rules.occasion_phrase(name) == phrase, name
    assert rules.with_article("bathroom deep clean") == "a bathroom deep clean"
    assert rules.with_article("AC service") == "an AC service" and rules.with_article("pest control") == "pest control"


def test_occasion_questions_use_friendly_names_never_ids_and_skip_services_already_in_the_plan(tmp_path):
    note = "Relatives visiting on 20 December. We need the sofa deep clean done."
    guests = raw("Relatives visiting", "occasion", next_need_date="2026-12-20", date_from_note=True,
                 suggested_services=["bathroom_deep_clean", "sofa_deep_clean", "Pest control", "kitchen deep clean"])
    sofa = raw("Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name="Relatives visiting")
    r = run(note, [guests, sofa], tmp_path, cycles=REAL)
    occ = [n for n in r.needs if n.type == "occasion"][0]
    qs = advisor.occasion_questions(occ, r.needs)
    assert qs == ["Do you want a bathroom deep clean before the relatives visit?",
                  "Do you want pest control before the relatives visit?",
                  "Do you want a kitchen deep clean before the relatives visit?"]
    assert not any("_" in q or "sofa" in q.lower() for q in qs)  # no raw ids, nothing already in the plan
    # a service the note mentions is not asked about even if it has no card of its own
    note2 = "Relatives visiting on 20 December. The kitchen deep clean was booked last week."
    occ2 = [n for n in run(note2, [raw("Relatives visiting", "occasion", next_need_date="2026-12-20", date_from_note=True,
                                       suggested_services=["kitchen_deep_clean", "bathroom_deep_clean"])], tmp_path, cycles=REAL).needs][0]
    assert advisor.occasion_questions(occ2, [occ2]) == ["Do you want a bathroom deep clean before the relatives visit?"]


# ---------------------------------------------------------------- FIX 6: the same note gives the same cards, and new situations
def test_two_equivalent_model_outputs_give_identical_plans(tmp_path):
    import dataclasses

    note = ("Our couch was cleaned on 15 September 2026. The ceiling fan is rattling. The AC was serviced on 1 May 2026. "
            "Guests arrive on 20 December and the study window is jammed.")
    a = [
        raw("Guests visiting", "occasion", decision="nudge_later", nudge_date="2026-12-15", next_need_date="2026-12-20",
            date_from_note=True, confidence="high", reason="They arrive soon."),
        raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date="2026-09-15", confidence="high",
            reason="Due in March.", decision="nudge_later", nudge_date="2027-03-14"),
        raw("Rattling ceiling fan", "repair", reason="Needs fixing.", confidence="medium"),
        raw("AC servicing", service_key="ac_servicing", last_service_date="2026-05-01", reason="Before summer.", confidence="low"),
        raw("Jammed study window", "repair", before_occasion=True, occasion_name="Guests visiting", confidence="high"),
    ]
    b = [  # the same facts, worded and ordered differently by the model, dates spelt differently
        raw("Jammed study window.", "repair", before_occasion=True, occasion_name="guests visiting", confidence="low",
            reason="Stuck window."),
        raw("couch deep cleaning", service_key="Sofa-Deep-Clean", last_service_date="15 September 2026", confidence="low",
            reason="Probably soon.", decision="nudge_now"),
        raw("AC   servicing", service_key="AC_SERVICING", last_service_date="2026/05/01", reason="Whenever.", confidence="high",
            decision="nudge_later", nudge_date="2027-02-01"),
        raw("Rattling ceiling fan", "repair", reason="Fan problem.", confidence="high", decision="skip"),
        raw("Guests visiting", "occasion", decision="nudge_now", nudge_date=None, next_need_date="20/12/2026", date_from_note=True,
            confidence="low", reason="Guests."),
    ]
    plan_a = run(note, a, tmp_path, cycles=REAL)
    plan_b = run(note, b, tmp_path, cycles=REAL)
    assert plan_a.status == plan_b.status == "ok"
    assert [dataclasses.asdict(n) for n in plan_a.needs] == [dataclasses.asdict(n) for n in plan_b.needs]
    assert [n.need for n in plan_a.needs] == ["AC servicing", "Sofa deep clean", "Jammed study window", "Rattling ceiling fan", "Guests visiting"]


def test_dates_are_read_from_several_spellings_and_bad_ones_are_ignored():
    for text in ("2027-03-01", "2027/03/01", "01/03/2027", "01-03-2027", "1 March 2027", "1 Mar 2027", "March 1, 2027", "2027-03-01T10:00:00"):
        assert advisor._date(text) == date(2027, 3, 1), text
    assert advisor._date("soon") is None and advisor._date(None) is None and advisor._date("31/02/2027") is None


def test_confidence_comes_from_how_the_plan_was_made_not_from_the_model(tmp_path):
    exact = run("sofa cleaned on 15 September 2026", [raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date="2026-09-15",
                                                       confidence="low")], tmp_path, cycles=REAL).needs[0]
    rough = run("sofa cleaned last September", [raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_earliest="2026-09-01",
                                                  last_service_latest="2026-09-30", confidence="high")], tmp_path, cycles=REAL).needs[0]
    assert exact.confidence == "high" and rough.confidence == "medium"


def test_a_new_home_or_a_finished_renovation_asks_one_question_about_priorities(tmp_path):
    for note, kind in (("We just moved into a new flat last week.", "new home"), ("The renovation of our flat is finished.", "renovation")):
        for model in ({"off_topic": True, "needs": []}, {"off_topic": False, "needs": []}):
            out = model
            limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
            r = advisor.make_plan(note, today=TODAY, caller=lambda n, t, c: out, limiter=limiter, log_dir=tmp_path, cycles=REAL)
            assert r.status == "ok" and len(r.needs) == 1, (note, model)
            card = r.needs[0]
            assert card.decision == "ask_followup" and card.type == "occasion"
            assert card.followup_question.startswith("What matters most to get sorted first") and kind in card.followup_question
            assert card.assumed and card.assumed_decision == "skip" and "Assuming" in card.assumption
            assert card.followup_question.count("?") == 1  # one question
    # with services named in the note, the situation does not add a second ask
    note = "We just moved into a new flat. The sofa needs a deep clean."
    r = run(note, [raw("Sofa deep clean", service_key="sofa_deep_clean", decision="nudge_now")], tmp_path, cycles=REAL)
    assert all(n.decision != "ask_followup" for n in r.needs) and [n.need for n in r.needs] == ["Sofa deep clean"]


def test_chit_chat_and_weather_get_the_polite_message_and_no_cards(tmp_path):
    for note in ("What a rainy day, I love this weather!", "Tell me a joke about cats.", "hello hello how are you"):
        r = run(note, [], tmp_path, cycles=REAL, extra={"off_topic": True})
        out = {"off_topic": True, "needs": [raw("Sofa deep clean", service_key="sofa_deep_clean")]}  # even if the model slips
        limiter = advisor.DailyLimit(tmp_path / "d.json", 100)
        r2 = advisor.make_plan(note, today=TODAY, caller=lambda n, t, c: out, limiter=limiter, log_dir=tmp_path, cycles=REAL)
        for res in (r, r2):
            assert res.status == "off_topic" and res.needs == []
            assert res.message.startswith("I can only help with home-service timing")


# ---------------------------------------------------------------- PROBLEM A: the evidence check (D33)
def test_a_hindi_only_note_keeps_its_need_when_the_evidence_is_in_the_note(tmp_path):
    note = "मेरे घर में सोफे की सफाई करवानी है, पिछली बार जून में हुई थी।"
    r = run(note, [raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="सोफे की सफाई करवानी है")], tmp_path, cycles=REAL)
    assert r.status == "ok" and [n.need for n in r.needs] == ["Sofa deep clean"]


def test_a_hinglish_need_with_no_alias_is_kept_because_its_words_are_in_the_note(tmp_path):
    note = "Gadde ki safai karwani hai, aur bathroom ki deep cleaning pichle mahine hui thi."
    needs = [raw("Mattress cleaning", evidence="Gadde ki safai karwani hai"),
             raw("Bathroom deep clean", service_key="bathroom_deep_clean", evidence="bathroom ki deep cleaning pichle mahine hui thi")]
    r = run(note, needs, tmp_path, cycles=REAL)
    assert r.status == "ok" and sorted(n.need for n in r.needs) == ["Bathroom deep clean", "Mattress cleaning"]


def test_a_misspelt_service_word_still_matches_by_fuzzy_evidence(tmp_path):
    note = "Pls arrange a sofaa deep clen for us next week, thanks"
    r = run(note, [raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="a sofa deep clean for us")], tmp_path, cycles=REAL)
    assert [n.need for n in r.needs] == ["Sofa deep clean"]  # "sofa deep clean" vs "sofaa deep clen": ratio above 0.85


def test_a_need_the_model_invented_has_no_evidence_and_is_dropped_with_only_a_class_in_the_log(tmp_path):
    note = "The kitchen needs a deep clean before my cousin's wedding."
    needs = [raw("Kitchen deep clean", service_key="kitchen_deep_clean", evidence="kitchen needs a deep clean"),
             raw("Pest control", service_key="pest_control_general", evidence="cockroaches in the hall"),  # not in the note
             raw("Carpet cleaning", evidence="")]  # no evidence at all
    r = run(note, needs, tmp_path, cycles=REAL)
    assert [n.need for n in r.needs] == ["Kitchen deep clean"]
    logs = [p.read_text(encoding="utf-8") for p in tmp_path.glob("*.jsonl")]
    text = " ".join(logs)
    assert '"dropped"' in text and "evidence_not_in_note" in text and "no_evidence" in text
    assert "cockroaches" not in text and "kitchen" not in text.lower().replace("kitchen_deep_clean", "")


def test_the_same_plan_comes_back_when_the_model_only_changes_the_order_of_its_needs(tmp_path):
    note = "Sofa ki safai karwani hai. बाथरूम की सफाई भी। The AC makes noise."
    a = raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="Sofa ki safai karwani hai")
    b = raw("Bathroom deep clean", service_key="bathroom_deep_clean", evidence="बाथरूम की सफाई भी")
    c = raw("AC servicing", service_key="ac_servicing", evidence="The AC makes noise")
    one = run(note, [a, b, c], tmp_path, cycles=REAL)
    two = run(note, [c, a, b], tmp_path, cycles=REAL)
    assert [(n.need, n.decision, n.reason) for n in one.needs] == [(n.need, n.decision, n.reason) for n in two.needs]


def test_a_service_done_at_an_unclear_time_asks_when_and_is_never_off_topic(tmp_path):
    for note, ev in (("We had a deep clean sometime this year.", "had a deep clean sometime this year"),
                     ("Bathroom ki safai kabhi is saal hui thi.", "Bathroom ki safai kabhi is saal hui thi"),
                     ("इस साल कभी बाथरूम की सफाई हुई थी।", "कभी बाथरूम की सफाई हुई थी")):
        r = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", decision="skip", evidence=ev, last_done_unclear=True)],
                tmp_path, cycles=REAL)
        assert r.status == "ok" and len(r.needs) == 1, note
        n = r.needs[0]
        assert n.decision == "ask_followup" and n.followup_question == "When was it last done?" and "Assuming" in n.assumption


def test_off_topic_is_only_shown_when_the_model_says_so(tmp_path):
    # nothing matches the note, but the model did not call it off topic: one question, not the polite refusal
    r = run("Kuch kaam hai ghar mein", [raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="sofa ki safai")], tmp_path, cycles=REAL)
    assert r.status == "ok" and r.needs[0].decision == "ask_followup" and "Which" in r.needs[0].followup_question


# ---------------------------------------------------------------- PROBLEM B: habits and feelings are not repairs (D34)
HABIT_NOTES = [
    ("I never remember to book things for the house.", "never remember to book things"),
    ("I am always late booking anything, it worries me.", "always late booking anything"),
    ("Ghar ke kaam book karna mujhe hamesha yaad nahi rehta, bahut tension hai.", "book karna mujhe hamesha yaad nahi rehta"),
    ("मैं घर की सर्विस बुक करना हमेशा भूल जाती हूँ, चिंता रहती है।", "बुक करना हमेशा भूल जाती हूँ"),
]


def test_a_habit_or_a_feeling_never_becomes_a_repair_or_urgent_card_in_any_language(tmp_path):
    for note, ev in HABIT_NOTES:
        for typ in ("repair", "reactive", "one_off"):
            r = run(note, [raw("Urgent repair", typ, urgent=True, evidence=ev)], tmp_path, cycles=REAL)
            assert r.status == "ok" and len(r.needs) == 1, (note, typ)
            n = r.needs[0]
            assert n.type == "unclear" and n.decision == "ask_followup" and not n.urgent, (note, typ)
            assert n.followup_question == "Which services do you most often forget to book?"
            assert n.assumption == "Assuming nothing is due until you tell me which ones."


def test_two_habit_needs_give_one_question_and_real_cards_stay(tmp_path):
    note = "I never remember to book anything. The tap in the kitchen is leaking."
    needs = [raw("Forgetful booking", "repair", evidence="never remember to book anything"),
             raw("Late booking", "one_off", evidence="never remember to book"),
             raw("Leaking kitchen tap", "repair", evidence="tap in the kitchen is leaking")]
    r = run(note, needs, tmp_path, cycles=REAL)
    assert sorted(n.type for n in r.needs) == ["repair", "unclear"]
    assert [n for n in r.needs if n.type == "repair"][0].decision == "nudge_now"


def test_real_faults_still_become_repair_and_urgent_cards_in_all_three_languages(tmp_path):
    cases = [
        ("Water is leaking from the ceiling badly.", "water is leaking from the ceiling badly", "Ceiling leak", True),
        ("Kitchen ka nal tapak raha hai, bahut aawaz bhi.", "nal tapak raha hai", "Dripping tap", False),
        ("बाथरूम का दरवाज़ा टूट गया है।", "बाथरूम का दरवाज़ा टूट गया है", "Broken bathroom door", False),
        ("The fan is rattling loudly.", "fan is rattling loudly", "Rattling fan", False),
        ("Sparking socket in the study.", "Sparking socket in the study", "Sparking socket", True),
    ]
    for note, ev, name, urgent in cases:
        n = run(note, [raw(name, "repair", evidence=ev)], tmp_path, cycles=REAL).needs[0]
        assert n.type == "repair" and n.decision == "nudge_now" and bool(n.urgent) == urgent, note
        assert n.reason == ("This looks urgent, so book it now." if urgent else "Book it soon."), note


def test_a_repair_type_does_not_make_a_card_urgent_without_emergency_wording(tmp_path):
    note = "The wardrobe door is stuck."
    n = run(note, [raw("Stuck wardrobe door", "reactive", evidence="wardrobe door is stuck")], tmp_path, cycles=REAL).needs[0]
    assert n.decision == "nudge_now" and not n.urgent and n.reason == "Book it soon."


# ---------------------------------------------------------------- PROBLEM C: dates with no year (D35)
def _bath(note, last, today, **kw):
    return run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date=last,
                          evidence=note.rstrip("."), **kw)], tmp_path_holder[0], today=today, cycles=REAL).needs[0]


tmp_path_holder = [None]


def test_a_last_done_day_and_month_picks_the_most_recent_date_on_or_before_today(tmp_path):
    tmp_path_holder[0] = tmp_path
    # today is in late December: "28 Dec" and "5 Dec" are this year; "20 Jan" is last January
    cases = [
        ("Bathroom deep clean was done on 5 Dec", date(2026, 12, 28), "2027-12-05", date(2026, 12, 5)),
        ("Bathroom ki safai 20 January ko hui thi", date(2026, 12, 28), "2027-01-20", date(2026, 1, 20)),
        ("बाथरूम की सफाई 5 दिसंबर को हुई थी", date(2026, 12, 28), "2027-12-05", date(2026, 12, 5)),
        # today is in early January: "28 Dec" was last year, not 11 months ahead
        ("Bathroom deep clean was done on 28 December", date(2027, 1, 3), "2027-12-28", date(2026, 12, 28)),
        ("Bathroom deep clean done December 30th", date(2027, 1, 3), "2027-12-30", date(2026, 12, 30)),
        ("Bathroom deep clean done on 3 Jan", date(2027, 1, 3), "2028-01-03", date(2027, 1, 3)),  # today counts
    ]
    for note, today, model_date, expected in cases:
        n = _bath(note, model_date, today)
        assert n.basis and n.basis["lo"] == expected, note
        assert n.due_on is not None and n.due_on >= expected, note


def test_a_future_event_day_and_month_picks_the_next_date_on_or_after_today(tmp_path):
    for note, today, model_date, expected in [
        ("We have a New Year party on 5 Jan", date(2026, 12, 28), "2026-01-05", date(2027, 1, 5)),
        ("New Year party ki date 5 January hai", date(2027, 1, 3), "2026-01-05", date(2027, 1, 5)),
        ("हमारी पार्टी 2 जनवरी को है", date(2027, 1, 3), "2027-01-02", date(2028, 1, 2)),
        ("Guests arrive on 28 Dec", date(2026, 12, 28), "2025-12-28", date(2026, 12, 28)),
    ]:
        r = run(note, [raw("Party", "occasion", decision="nudge_later", next_need_date=model_date, date_from_note=True,
                           evidence=note)], tmp_path, today=today, cycles=REAL)
        assert r.needs[0].next_need_date == expected, note


def test_a_last_done_date_in_the_future_or_over_three_years_old_is_asked_about(tmp_path):
    for note, last in (("Bathroom deep clean was done on 1 March 2027", "2027-03-01"),
                       ("Bathroom deep clean was done on 1 January 2022", "2022-01-01")):
        n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date=last, evidence=note)],
                tmp_path, today=date(2026, 12, 11), cycles=REAL).needs[0]
        assert n.decision == "ask_followup" and n.followup_question.startswith("When was it last done?"), note
        assert n.due_on is None and "Assuming" in n.assumption
    # the same check protects an own cycle
    note = "Bathroom is cleaned every month, last on 1 March 2027."
    n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date="2027-03-01", evidence=note[:40],
                       own_cycle_phrase="every month")], tmp_path, today=date(2026, 12, 11), cycles=REAL).needs[0]
    assert n.decision == "ask_followup" and "doesn't look right" in n.followup_question and n.due_on is None


def test_a_due_date_is_never_earlier_than_the_last_done_date(tmp_path):
    n = advisor.Need(need="x", type="cycle", decision="nudge_now", reason="", confidence="low")
    advisor._set_plan(n, date(2026, 11, 1), date(2026, 12, 11), floor=date(2026, 12, 1))
    assert n.due_on == date(2026, 12, 1)


def test_last_summer_and_last_winter_never_land_after_today(tmp_path):
    for today in (date(2026, 12, 28), date(2027, 1, 3), date(2027, 3, 1), date(2026, 7, 1)):
        for phrase in ("last summer", "last winter"):
            note = f"Bathroom deep clean was done {phrase}"
            n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", time_phrase=phrase, evidence=note)],
                    tmp_path, today=today, cycles=REAL).needs[0]
            assert n.decision != "ask_followup" or "doesn't look right" not in (n.followup_question or ""), (today, phrase)
            if n.basis:
                assert n.basis["hi"] <= today and (today - n.basis["lo"]).days <= 365 * 3, (today, phrase)
                assert n.due_on >= n.basis["lo"]


# ---------------------------------------------------------------- PROBLEM D: occasions (D36)
def test_occasion_labels_are_tidied_and_never_double_up():
    from mvp.logic import rules
    for label, expected in [
        ("guests visiting on the 20th", "the guests visit"),
        ("relatives' visit (guests)", "the relatives' visit"),
        ("new Year party", "the New Year party"),
        ("the New Year party (31 Dec)", "the New Year party"),
        ("your guests' visit", "your guests' visit"),
        ("festival festival", "the festival"),
        ("Diwali", "Diwali"),
    ]:
        assert rules.occasion_phrase(label) == expected, label
    assert rules.tidy_service("Deep clean before the festival") == "Deep clean"
    assert rules.tidy_service("Pest control (kitchen)") == "Pest control"


def test_the_question_is_built_from_the_short_label_with_no_doubled_phrases(tmp_path):
    note = "The festival is on 20 December and the guests will stay. Sofa needs a clean."
    occ = raw("Deep clean before the festival (guests visiting on the 20th)", "occasion", decision="nudge_later",
              next_need_date="2026-12-20", date_from_note=True, occasion_label="the festival", evidence="The festival is on 20 December",
              suggested_services=["Bathroom deep clean before the festival", "Pest control (kitchen)"])
    sofa = raw("Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name=occ["need"],
               evidence="Sofa needs a clean", do_by="2026-12-19")
    r = run(note, [occ, sofa], tmp_path, cycles=REAL)
    card = [n for n in r.needs if n.type == "occasion"][0]
    qs = advisor.occasion_questions(card, r.needs)
    assert qs and all(q.endswith("before the festival?") for q in qs), qs
    assert qs[0] == "Do you want a bathroom deep clean before the festival?"
    text = " ".join(qs + [n.reason or "" for n in r.needs] + [n.can_wait_question or "" for n in r.needs])
    for bad in ("before the deep clean", "before the guests visiting", "(guests)", "before before", "new Year"):
        assert bad not in text, bad
    assert "before the festival on 20 Dec 2026" in [n for n in r.needs if n.need == "Sofa deep clean"][0].reason


def test_a_service_before_an_occasion_with_no_date_asks_when_the_occasion_is(tmp_path):
    cases = [
        ("Guests are coming and I want the sofa cleaned before they arrive.", "Sofa ki safai", "your guests' visit",
         "I want the sofa cleaned before they arrive", "When is your guests' visit?"),
        ("Diwali se pehle sofa ki safai karwani hai.", "Sofa deep clean", "Diwali", "Diwali se pehle sofa ki safai karwani hai", "When do you want this done by?"),  # a named festival with a known date: never "When is Diwali?"
        ("शादी से पहले सोफे की सफाई करवानी है।", "Sofa deep clean", "the wedding", "शादी से पहले सोफे की सफाई करवानी है", "When is the wedding?"),
    ]
    for note, svc, label, ev, question in cases:
        occ = raw("Occasion", "occasion", decision="skip", occasion_label=label, evidence=ev)
        one = raw(svc, "one_off", decision="skip", before_occasion=True, occasion_name="Occasion", evidence=ev)
        r = run(note, [occ, one], tmp_path, cycles=REAL)
        asks = [n for n in r.needs if n.followup_question]
        assert [n.followup_question for n in asks] == [question], note  # one question only
        assert all(n.decision == "ask_followup" for n in r.needs), note
        assert asks[0].type == "occasion"


def test_a_service_before_an_occasion_with_a_date_keeps_the_occasion_as_its_deadline(tmp_path):
    note = "My cousins visit on 20 December and the sofa needs a clean before that."
    occ = raw("Cousins visiting", "occasion", next_need_date="2026-12-20", date_from_note=True, occasion_label="your cousins' visit",
              evidence="My cousins visit on 20 December")
    sofa = raw("Sofa deep clean", service_key="sofa_deep_clean", before_occasion=True, occasion_name="Cousins visiting",
               evidence="the sofa needs a clean")
    r = run(note, [occ, sofa], tmp_path, cycles=REAL)
    s = [n for n in r.needs if n.need == "Sofa deep clean"][0]
    assert s.decision == "nudge_now" and s.do_by == date(2026, 12, 20) and "your cousins' visit" in s.reason
    assert not any(n.decision == "ask_followup" for n in r.needs)


def test_just_moved_in_or_not_knowing_what_to_do_gives_one_priorities_question(tmp_path):
    cases = [
        ("We just moved into a new flat and the cabinet door needs organising.", "just moved into a new flat"),
        ("Hum naye ghar mein shift hue hain, almari ka kaam karwana hai.", "naye ghar mein shift hue hain"),
        ("हम नए घर में आए हैं, अलमारी ठीक करवानी है।", "नए घर में आए हैं"),
        ("I don't know what needs doing at home, the shelf could be tidied.", "don't know what needs doing at home"),
    ]
    for note, ev in cases:
        one = raw("Tidy the shelf", "one_off", decision="skip", evidence=ev)
        r = run(note, [one], tmp_path, cycles=REAL)
        assert len(r.needs) == 1 and r.needs[0].decision == "ask_followup", note
        assert r.needs[0].followup_question.count("?") == 1 and r.needs[0].type == "occasion", note
    # a specific one-off job with no deadline and no such wording is still skipped
    plain = run("The shelf in the hall could be tidied one day.", [raw("Tidy the shelf", "one_off", decision="skip",
                evidence="shelf in the hall could be tidied")], tmp_path, cycles=REAL)
    assert plain.needs[0].decision == "skip"


# ---------------------------------------------------------------- PROBLEM E: one retry on an unusable answer (D37)
GOOD = {"off_topic": False, "needs": [raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="sofa ki safai")]}


def _flaky(answers):
    calls = []

    def caller(note, today, cycles):
        calls.append(note)
        return answers[min(len(calls), len(answers)) - 1]
    caller.calls = calls
    return caller


def _go(caller, tmp_path):
    limiter = advisor.DailyLimit(tmp_path / "cap.json", 100)
    r = advisor.make_plan("Sofa ki safai karwani hai", today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles=REAL)
    return r, limiter


def _log(tmp_path):
    import json
    return [json.loads(l) for p in tmp_path.glob("*.jsonl") for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_an_invalid_answer_is_retried_once_and_the_second_answer_is_used(tmp_path):
    for bad in ("{not json", {"needs": "not a list"}, {"off_topic": False}, {"off_topic": False, "needs": [{"need": "x"}]}):
        caller = _flaky([bad, GOOD])
        r, limiter = _go(caller, tmp_path)
        assert r.status == "ok" and [n.need for n in r.needs] == ["Sofa deep clean"], bad
        assert len(caller.calls) == 2
        assert limiter.used_today(TODAY) == 1 if hasattr(limiter, "used_today") else True
    line = _log(tmp_path)[-1]
    assert line["status"] == "ok" and line["invalid_retries"] == 1 and line["retry_reason"] == "InvalidStructure"
    assert "error" not in line


def test_two_invalid_answers_give_the_friendly_message_and_never_an_empty_plan(tmp_path):
    caller = _flaky(["{not json", {"off_topic": False, "needs": [{"need": "x"}]}])
    r, _ = _go(caller, tmp_path)
    assert len(caller.calls) == 2 and r.status == "bad_output" and r.needs == []
    assert r.message == "Something went wrong, please try again."
    line = _log(tmp_path)[-1]
    assert line["status"] == "bad_output" and line["error"] == "InvalidStructure" and line["invalid_retries"] == 1
    assert "sofa" not in str(line).lower().replace("sofa_deep_clean", "")  # the class only, never the text
    # an answer that is a JSON syntax error twice is logged by that class
    r2, _ = _go(_flaky(["{no", "{no"]), tmp_path)
    assert _log(tmp_path)[-1]["error"] == "JSONDecodeError" and r2.status == "bad_output"


def test_a_failed_pair_is_given_back_to_the_cap_and_an_off_topic_answer_is_not_retried(tmp_path):
    caller = _flaky([{"needs": 1}, {"needs": 2}])
    limiter = advisor.DailyLimit(tmp_path / "cap2.json", 1)
    advisor.make_plan("Sofa ki safai", today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles=REAL)
    assert limiter.take(TODAY)  # the cap was not used up by the failed run
    off = _flaky([{"off_topic": True, "needs": []}])
    r = advisor.make_plan("What is the capital of France?", today=TODAY, caller=off,
                          limiter=advisor.DailyLimit(tmp_path / "cap3.json", 100), log_dir=tmp_path, cycles=REAL)
    assert r.status == "off_topic" and len(off.calls) == 1


# ---------------------------------------------------------------- ROUND 4, FIX 1: an empty valid answer asks, it does not fail (D38)
def test_a_valid_empty_answer_asks_one_question_in_the_notes_language_and_is_not_retried(tmp_path):
    cases = [
        ("Everything is fine at home, should I plan anything?", "Which home services are you thinking about, and when were they last done?"),
        ("Ghar mein sab theek hai, kya mujhe kuch plan karna chahiye?", "Aap kin home services ke baare mein soch rahe hain, aur woh aakhri baar kab hui thi?"),
        ("घर में सब ठीक है, क्या मुझे कुछ प्लान करना चाहिए?", "आप किन होम सर्विस के बारे में सोच रहे हैं, और वे आखिरी बार कब हुई थीं?"),
    ]
    for note, question in cases:
        caller = _flaky([{"off_topic": False, "needs": []}])
        limiter = advisor.DailyLimit(tmp_path / "cap.json", 100)
        r = advisor.make_plan(note, today=TODAY, caller=caller, limiter=limiter, log_dir=tmp_path, cycles=REAL)
        assert len(caller.calls) == 1, note  # no retry: nothing failed
        assert r.status == "ok" and len(r.needs) == 1, note
        card = r.needs[0]
        assert card.decision == "ask_followup" and card.followup_question == question, note
        assert not any(l.get("invalid_retries") for l in _log(tmp_path))


def test_invalid_json_twice_still_shows_the_friendly_error(tmp_path):
    caller = _flaky(["{broken", "[1, 2"])
    r, _ = _go(caller, tmp_path)
    assert len(caller.calls) == 2 and r.status == "bad_output" and r.message == "Something went wrong, please try again."
    r2, _ = _go(_flaky([{"off_topic": False}, {"off_topic": False}]), tmp_path)  # no "needs" list at all: a failure too
    assert r2.status == "bad_output"


# ---------------------------------------------------------------- ROUND 4, FIX 3: the extraction rules (D40)
def test_the_instruction_tells_the_model_to_list_every_need_separately():
    text = advisor.build_system_prompt(TODAY, REAL).lower()
    for phrase in ("every separate service, repair or occasion", "one entry each", "do not merge two services into one entry",
                   "do not leave a service out because another one is more urgent",
                   "an occasion (guests, a festival, a party, a visit) is always its own entry, in addition to any services"):
        assert phrase in text, phrase


# ---------------------------------------------------------------- ROUND 4, FIX 4: occasion words in a name, vague requests (D41)
def _asked(r):
    return [n.followup_question for n in r.needs if n.followup_question]


def test_occasion_words_inside_a_service_name_are_an_occasion_with_no_date_and_ask(tmp_path):
    cases = [  # (note, service name the model gave, evidence, expected single question)
        ("I want a deep clean before the festival.", "Deep clean before the festival", "a deep clean before the festival", "When is the festival?"),
        ("Please get the sofa cleaned before the party.", "Sofa deep clean before the party", "sofa cleaned before the party", "When is the party?"),
        ("Tyohar se pehle sofa ki safai karwani hai.", "Sofa deep clean", "Tyohar se pehle sofa ki safai", "When is the festival?"),
        ("त्योहार से पहले सोफे की सफाई करवानी है।", "Sofa deep clean", "त्योहार से पहले सोफे की सफाई", "When is the festival?"),
        # a named festival with a known date: ask for the deadline, never "When is Diwali?"
        ("I want a deep clean before Diwali.", "Deep clean before Diwali", "a deep clean before Diwali", "When do you want this done by?"),
        ("Holi se pehle sofa ki safai karwani hai.", "Sofa deep clean", "Holi se pehle sofa ki safai", "When do you want this done by?"),
        ("दिवाली से पहले सोफे की सफाई करवानी है।", "Sofa deep clean", "दिवाली से पहले सोफे की सफाई", "When do you want this done by?"),
        ("We need the bathroom cleaned before New Year.", "Bathroom clean before the New Year", "bathroom cleaned before New Year", "When do you want this done by?"),
    ]
    for note, name, ev, question in cases:
        r = run(note, [raw(name, "one_off", decision="skip", evidence=ev)], tmp_path, cycles=REAL)
        assert r.status == "ok" and _asked(r) == [question], (note, _asked(r))
        assert all(n.decision == "ask_followup" for n in r.needs), note
        assert not any("before" in n.need.lower() for n in r.needs if n.type != "occasion"), note  # the name is tidied
    # no occasion words, no question: a plain one-off with no deadline is still skipped
    plain = run("Please clean the bathroom some day.", [raw("Bathroom clean", "one_off", decision="skip", evidence="clean the bathroom some day")],
                tmp_path, cycles=REAL)
    assert plain.needs[0].decision == "skip" and not _asked(plain)


def test_a_dated_occasion_in_the_note_is_still_the_deadline_not_a_question(tmp_path):
    note = "The festival is on 20 December. Deep clean before the festival."
    occ = raw("Festival", "occasion", next_need_date="2026-12-20", date_from_note=True, occasion_label="the festival", evidence="The festival is on 20 December")
    svc = raw("Deep clean before the festival", "one_off", before_occasion=True, occasion_name="Festival", evidence="Deep clean before the festival")
    r = run(note, [occ, svc], tmp_path, cycles=REAL)
    assert not _asked(r) and [n for n in r.needs if n.type == "one_off"][0].decision == "nudge_now"


def test_a_vague_request_asks_what_kind_of_help_even_with_a_deadline(tmp_path):
    cases = [
        ("I need someone to help organise the house before 20 December.", "someone to help organise the house before 20 December"),
        ("Need help with a few things around the house this week.", "Need help with a few things"),
        ("I want to get the house sorted before guests come.", "get the house sorted before guests come"),
        ("Mujhe ghar ke kaam mein help chahiye, 20 December se pehle.", "ghar ke kaam mein help chahiye"),
        ("मुझे घर को व्यवस्थित करने में मदद चाहिए, 20 दिसंबर से पहले।", "घर को व्यवस्थित करने में मदद चाहिए"),
    ]
    for note, ev in cases:
        for typ in ("one_off", "cycle"):
            r = run(note, [raw("Help organising the house", typ, evidence=ev, do_by="2026-12-20", before_occasion=False)], tmp_path, cycles=REAL)
            assert len(r.needs) == 1 and r.needs[0].decision == "ask_followup", (note, typ)
            assert _asked(r) == ["What kind of help do you want: cleaning, pest control, a repair, organising, or something else?"]
    # a named service or a fault is still a "now" card
    named = run("Organising help is needed for the wardrobe by 20 December.", [raw("Organising help", "one_off", do_by="2026-12-20",
                evidence="Organising help is needed for the wardrobe")], tmp_path, cycles=REAL)
    assert named.needs[0].decision == "nudge_now"


# ---------------------------------------------------------------- ROUND 5, ITEM 2: a general planning question is not off topic (D43)
def test_a_general_planning_question_gets_the_ask_card_even_if_the_model_says_off_topic(tmp_path):
    cases = [
        ("Everything is fine at home, should I plan anything?", "Which home services are you thinking about, and when were they last done?"),
        ("What home services should I be thinking about?", "Which home services are you thinking about, and when were they last done?"),
        ("Ghar mein sab theek hai, kya mujhe kuch plan karna chahiye?", "Aap kin home services ke baare mein soch rahe hain, aur woh aakhri baar kab hui thi?"),
        ("मेरे घर के लिए मुझे कौन सी सर्विस के बारे में सोचना चाहिए?", "आप किन होम सर्विस के बारे में सोच रहे हैं, और वे आखिरी बार कब हुई थीं?"),
    ]
    for note, question in cases:
        for answer in ({"off_topic": True, "needs": []}, {"off_topic": True}, {"off_topic": False, "needs": []}):
            r = run(note, [], tmp_path, cycles=REAL, extra=answer)
            assert r.status == "ok" and len(r.needs) == 1, (note, answer)
            assert r.needs[0].decision == "ask_followup" and r.needs[0].followup_question == question, note


def test_weather_news_and_chit_chat_in_three_languages_are_still_off_topic(tmp_path):
    notes = ["What a lovely sunny day, isn't it?", "What is the latest news about the election?", "Tell me a joke about cats.",
             "Aaj mausam bahut accha hai!", "Aaj ki taaza khabar kya hai?", "Kaise ho, kya haal hai?",
             "आज मौसम बहुत अच्छा है।", "आज की ताज़ा खबर क्या है?", "नमस्ते, आप कैसे हैं?"]
    for note in notes:
        r = run(note, [], tmp_path, cycles=REAL, extra={"off_topic": True})
        assert r.status == "off_topic" and r.needs == [] and r.message.startswith("I can only help with home-service timing"), note


def test_the_home_word_list_lives_in_one_place_and_is_short():
    from mvp.logic import rules
    assert len(rules.HOME_WORDS_LATIN) + len(rules.HOME_WORDS_DEVANAGARI) < 40
    assert rules.has_home_words("my flat") and rules.has_home_words("मेरा घर") and not rules.has_home_words("the weather is nice")
    prompt = advisor.build_system_prompt(TODAY, REAL)
    assert "A general question about planning, scheduling or maintaining the home" in prompt


# ---------------------------------------------------------------- ROUND 5, ITEM 3: a kept need is shown (D44)
def test_two_services_sharing_a_household_factor_each_get_a_card_and_the_unknown_one_asks(tmp_path):
    cases = [
        ("Our sofa and rugs get dirty fast because of the pets.", "Sofa deep clean", "sofa_deep_clean", "Rug cleaning",
         "Our sofa and rugs get dirty fast because of the pets", "sofa and rugs get dirty fast"),
        ("Pets ki wajah se sofa aur parde jaldi ganday hote hain.", "Sofa deep clean", "sofa_deep_clean", "Curtain cleaning",
         "sofa aur parde jaldi ganday hote hain", "parde jaldi ganday hote hain"),
        ("पालतू जानवरों की वजह से सोफा और गद्दे जल्दी गंदे होते हैं।", "Sofa deep clean", "sofa_deep_clean", "Mattress cleaning",
         "सोफा और गद्दे जल्दी गंदे होते हैं", "गद्दे जल्दी गंदे होते हैं"),
    ]
    for note, a, key, b, ev_a, ev_b in cases:
        needs = [raw(a, service_key=key, evidence=ev_a), raw(b, evidence=ev_b)]
        r = run(note, needs, tmp_path, cycles=REAL, extra={"household_factors": ["pets"]})
        assert sorted(n.need for n in r.needs) == sorted([a, b]), note  # two cards, none lost
        other = [n for n in r.needs if n.need == b][0]
        assert other.decision == "ask_followup" and other.followup_question == "When was it last done?", note
        assert r.diagnostics["needs_from_model"] == 2 and r.diagnostics["needs_kept"] == 2
        assert r.diagnostics["n_removed_after_check"] == 0, note


def test_a_second_service_with_no_cycle_but_a_last_date_is_still_shown(tmp_path):
    note = "The sofa and the carpets get dirty fast because of pets. Last cleaned in September."
    needs = [raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date="2026-09-15", evidence="The sofa and the carpets get dirty fast"),
             raw("Carpet cleaning", last_service_date="2026-09-15", evidence="the carpets get dirty fast because of pets")]
    r = run(note, needs, tmp_path, cycles=REAL, extra={"household_factors": ["pets"]})
    assert sorted(n.need for n in r.needs) == ["Carpet cleaning", "Sofa deep clean"]


def test_two_cards_that_really_are_duplicates_are_one_and_the_merge_is_counted(tmp_path):
    note = "The sofa needs a deep clean, yes the sofa deep clean please."
    needs = [raw("Sofa deep clean", service_key="sofa_deep_clean", evidence="The sofa needs a deep clean"),
             raw("Sofa Deep Cleaning", service_key="sofa_deep_clean", evidence="the sofa deep clean please")]
    r = run(note, needs, tmp_path, cycles=REAL)
    assert [n.need for n in r.needs] == ["Sofa deep clean"]
    assert r.diagnostics["needs_kept"] == 2 and r.diagnostics["n_removed_after_check"] == 1
    assert r.diagnostics["removed_classes"] == {"duplicate_merged": 1}
    # the same name twice with no key is also one card
    twice = run("Carpet cleaning please, carpet cleaning.", [raw("Carpet cleaning", evidence="Carpet cleaning please"),
                raw("Carpet cleaning", evidence="carpet cleaning")], tmp_path, cycles=REAL)
    assert len(twice.needs) == 1


def test_cards_removed_by_the_habit_and_vague_rules_are_counted_by_class_only(tmp_path):
    note = "I never remember to book things. I need help with a few things around the house."
    needs = [raw("Forgetful booking", "repair", evidence="never remember to book things"),
             raw("Help", "one_off", evidence="help with a few things around the house")]
    r = run(note, needs, tmp_path, cycles=REAL)
    assert r.diagnostics["n_removed_after_check"] == 2
    assert r.diagnostics["removed_classes"] == {"habit_not_a_fault": 1, "vague_request": 1}
    assert "book things" not in str(r.diagnostics)


# ---------------------------------------------------------------- ITEM 4: a last-done date the note never gives is unknown (D49)
def test_a_last_done_date_the_model_invents_for_a_vague_time_is_dropped_and_the_card_asks(tmp_path):
    cases = [
        ("We had the bathroom deep cleaned sometime this year.", "had the bathroom deep cleaned sometime this year"),
        ("Bathroom ki deep cleaning kuch samay pehle hui thi, yaad nahi kab.", "Bathroom ki deep cleaning kuch samay pehle hui thi"),
        ("बाथरूम की सफाई कुछ समय पहले हुई थी, ठीक से याद नहीं।", "बाथरूम की सफाई कुछ समय पहले हुई थी"),
        ("The bathroom was done a while ago.", "The bathroom was done a while ago"),
    ]
    for note, ev in cases:
        n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", decision="nudge_later", last_service_date="2026-03-15",
                           evidence=ev, last_done_unclear=False)], tmp_path, cycles=REAL).needs[0]
        assert n.decision == "ask_followup" and n.followup_question == "When was it last done?", note
        assert n.last_service_date is None and n.due_on is None and "Assuming" in n.assumption, note


def test_a_date_the_note_does_support_is_kept(tmp_path):
    cases = [
        ("The bathroom deep clean was done in March.", "2026-03-15"),
        ("Bathroom ki safai March mein hui thi.", "2026-03-15"),
        ("बाथरूम की सफाई मार्च 2026 में हुई थी।", "2026-03-15"),
        ("The bathroom was done two months ago.", "2026-10-11"),
        ("The bathroom was cleaned on 15/03/2026.", "2026-03-15"),
    ]
    for note, last in cases:
        n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date=last,
                           evidence=note.rstrip("."))], tmp_path, cycles=REAL).needs[0]
        assert n.followup_question is None and n.decision != "ask_followup", note


# ---------------------------------------------------------------- ITEM 5: done recently, inside its cycle, so not due (D50)
def test_a_service_done_recently_inside_its_cycle_is_later_with_its_cycle_date_not_now_for_an_occasion(tmp_path):
    cases = [
        ("Guests come on 20 December. The sofa was deep cleaned in November, should it be done before they arrive?",
         "sofa was deep cleaned in November", "Guests"),
        ("Mehmaan 20 December ko aa rahe hain. Sofa ki safai November mein hui thi, kya phir se karwana chahiye?",
         "Sofa ki safai November mein hui thi", "Mehmaan"),
        ("20 दिसंबर को मेहमान आ रहे हैं। सोफे की सफाई नवंबर में हुई थी।", "सोफे की सफाई नवंबर में हुई थी", "मेहमान"),
    ]
    for note, ev, who in cases:
        occ = raw(who, "occasion", next_need_date="2026-12-20", date_from_note=True, occasion_label="your guests' visit", evidence=note[:30])
        sofa = raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date="2026-11-10", before_occasion=True,
                   occasion_name=who, do_by="2026-12-19", evidence=ev)
        n = [x for x in run(note, [occ, sofa], tmp_path, cycles=REAL).needs if x.type == "cycle"][0]
        assert n.decision == "nudge_later" and n.due_on == date(2027, 5, 9), note  # 10 Nov 2026 + 180 days, the cycle date
        assert n.can_wait_question is None and n.occasion is None and n.do_by is None, note
        assert "Last done in November 2026" in n.reason and "early May 2027" in n.reason, n.reason  # the cycle, not the occasion


def test_a_service_that_is_due_or_has_no_last_date_is_still_done_for_the_occasion(tmp_path):
    note = "Guests come on 20 December. The sofa was deep cleaned in January 2025."
    occ = raw("Guests", "occasion", next_need_date="2026-12-20", date_from_note=True, occasion_label="your guests' visit", evidence="Guests come on 20 December")
    old = raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date="2025-01-15", before_occasion=True,
              occasion_name="Guests", do_by="2026-12-19", evidence="sofa was deep cleaned in January 2025")
    n = [x for x in run(note, [occ, old], tmp_path, cycles=REAL).needs if x.type == "cycle"][0]
    assert n.decision == "nudge_now" and n.occasion == "Guests"  # long overdue: nothing changed
    unknown = raw("Sofa deep clean", service_key="sofa_deep_clean", last_service_date=None, before_occasion=True, occasion_name="Guests",
                  do_by="2026-12-19", evidence="the sofa")
    n2 = [x for x in run("Guests come on 20 December. Please do the sofa.", [occ, unknown], tmp_path, cycles=REAL).needs if x.type == "cycle"][0]
    assert n2.decision == "nudge_now" and n2.occasion == "Guests" and n2.can_wait_question


# ---------------------------------------------------------------- D51: real dates are not rejected as invented
SUPPORTED_NOTES = [  # (kind, note, evidence)
    ("relative", "The bathroom was deep cleaned last week.", "bathroom was deep cleaned last week"),
    ("abbreviation", "Bathroom clean done last wk, and the sofa 2 mths ago.", "Bathroom clean done last wk"),
    ("relative", "Bathroom ki safai pichle hafte hui thi.", "Bathroom ki safai pichle hafte hui thi"),
    ("relative", "Bathroom ki safai kal hui thi.", "Bathroom ki safai kal hui thi"),
    ("relative", "बाथरूम की सफाई पिछले महीने हुई थी।", "बाथरूम की सफाई पिछले महीने हुई थी"),
    ("relative", "बाथरूम की सफाई कल हुई थी।", "बाथरूम की सफाई कल हुई थी"),
    ("festival", "We got the bathroom done around Diwali.", "bathroom done around Diwali"),
    ("festival", "Bathroom ki safai diwali ke time hui thi.", "Bathroom ki safai diwali ke time hui thi"),
    ("festival", "बाथरूम की सफाई दिवाली के समय हुई थी।", "बाथरूम की सफाई दिवाली के समय हुई थी"),
    ("season", "The bathroom was cleaned in the monsoon.", "bathroom was cleaned in the monsoon"),
    ("season", "Bathroom ki safai garmi mein hui thi.", "Bathroom ki safai garmi mein hui thi"),
    ("season", "बाथरूम की सफाई सर्दी में हुई थी।", "बाथरूम की सफाई सर्दी में हुई थी"),
]
VAGUE_NOTES = [
    ("The bathroom was cleaned sometime this year.", "bathroom was cleaned sometime this year"),
    ("Bathroom ki safai kuch samay pehle hui thi, yaad nahi.", "Bathroom ki safai kuch samay pehle hui thi"),
    ("बाथरूम की सफाई कुछ समय पहले हुई थी।", "बाथरूम की सफाई कुछ समय पहले हुई थी"),
    ("The bathroom was done a while ago, I don't remember.", "bathroom was done a while ago"),
]


def test_a_date_supported_by_a_relative_word_festival_or_season_is_kept_in_three_languages(tmp_path):
    for kind, note, ev in SUPPORTED_NOTES:
        n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date="2026-12-04", evidence=ev)],
                tmp_path, cycles=REAL).needs[0]
        assert n.decision != "ask_followup" and n.followup_question is None, (kind, note)
        assert n.basis is not None or n.due_on is not None, (kind, note)


def test_only_truly_vague_wording_is_unsupported_and_the_reason_says_the_date_is_unknown(tmp_path):
    for note, ev in VAGUE_NOTES:
        n = run(note, [raw("Bathroom deep clean", service_key="bathroom_deep_clean", last_service_date="2026-12-04", evidence=ev,
                           reason="This bathroom was just cleaned recently.")], tmp_path, cycles=REAL).needs[0]
        assert n.decision == "ask_followup" and n.followup_question == "When was it last done?", note
        assert n.reason == "I don't know when this was last done, so I can't tell yet whether it is due.", note
        assert "recent" not in n.reason and "just" not in n.reason


def test_a_reason_says_just_done_only_if_the_date_is_within_14_days(tmp_path):
    note = "Everything was fixed last month at the flat."
    stale = raw("Wardrobe handle", "one_off", decision="skip", last_service_date="2026-11-01", evidence="fixed last month at the flat",
                reason="This was just fixed recently.")
    n = run(note, [stale], tmp_path, cycles=REAL).needs[0]
    assert "recent" not in n.reason.lower() and "just" not in n.reason.lower()
    # a cycle service with no table entry and a date 40 days old: the model's "just cleaned" is replaced
    carpet = raw("Carpet cleaning", decision="nudge_now", last_service_date="2026-11-01", evidence="Carpets were cleaned last month",
                 reason="The carpets were just cleaned.")
    c = run("Carpets were cleaned last month.", [carpet], tmp_path, cycles=REAL).needs[0]
    assert "just" not in c.reason.lower()
    # within 14 days the wording stays
    fresh = raw("Carpet cleaning", decision="nudge_now", last_service_date="2026-12-05", evidence="Carpets were cleaned last week",
                reason="The carpets were just cleaned.")
    f = run("Carpets were cleaned last week.", [fresh], tmp_path, cycles=REAL).needs[0]
    assert f.reason == "The carpets were just cleaned."
