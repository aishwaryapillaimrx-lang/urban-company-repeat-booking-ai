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
