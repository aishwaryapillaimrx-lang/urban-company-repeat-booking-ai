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
    assert n.decision == "nudge_now" and "before guests arriving on 20 Dec 2026" in n.reason and "Book it soon" not in n.reason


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
