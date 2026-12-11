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
