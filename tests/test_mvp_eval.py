"""The scenario runner: dry run with a fake AI, the CSV format, error rows, the personal-detail check, no cap or log."""

import csv
from datetime import date

from mvp.eval import run_scenarios as rs
from mvp.logic import advisor


def write_inputs(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "note", "assumed_today"])
        w.writeheader()
        w.writerows(rows)


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def test_dry_run_writes_one_row_per_need_per_run_with_the_agreed_columns(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path / "app_logs")  # the app's own log folder: must stay untouched
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "app_count.json", 1))
    inputs, out = tmp_path / "in.csv", tmp_path / "out.csv"
    named = "Guests are coming. Sofa deep clean, the cabinet door is broken, AC service due, the tap is dripping."
    write_inputs(inputs, [{"id": "S1", "note": "Sofa cleaned in September. " + named, "assumed_today": "2026-12-11"},
                          {"id": "S2", "note": named, "assumed_today": "2027-02-01"}])
    assert rs.main(["--inputs", str(inputs), "--out", str(out), "--runs", "2", "--dry-run"]) == 0  # no key needed
    rows = read(out)
    assert list(rows[0].keys()) == rs.COLUMNS
    assert len(rows) == 2 * 2 * 5  # 2 scenarios x 2 runs x 5 needs from the fake AI
    assert {r["run"] for r in rows} == {"1", "2"} and {r["id"] for r in rows} == {"S1", "S2"}
    by = {r["need"]: r for r in rows if r["id"] == "S1" and r["run"] == "1"}
    assert by["Sofa deep clean"]["decision"] == "now" and by["Sofa deep clean"]["category"] == "cycle"
    assert by["Fix cabinet door"]["category"] == "one-off want" and by["Fix cabinet door"]["decision"] == "now"
    assert by["Guests visiting"]["category"] == "occasion" and by["Dripping tap"]["category"] == "urgent"
    assert "Do you want carpet cleaning before the guests visit?" in by["Guests visiting"]["question"]
    assert by["Fix cabinet door"]["question"] == "Can fix cabinet door wait until after the guests visit?"
    ask = by["AC servicing"]
    assert ask["decision"] == "ask" and ask["question"] == "When was it last serviced?" and "Assuming it was a while ago." in ask["assumed"]
    assert by["Dripping tap"]["decision"] == "now" and "already happening" not in by["Dripping tap"]["reason"]
    assert all(r["status"] == "ok" and r["pii_leak"] == "n/a" for r in rows)
    printed = capsys.readouterr().out
    assert "Model calls made: 4" in printed and "dry run" in printed  # a separate count of calls
    assert not (tmp_path / "app_logs").exists() and not (tmp_path / "app_count.json").exists()  # app log and cap untouched


def test_today_is_taken_from_assumed_today_and_a_later_card_has_its_date(tmp_path):
    def caller(note, today, cycles):
        return {"off_topic": False, "needs": [{
            "need": "Sofa deep clean", "type": "cycle", "service_key": "sofa", "decision": "nudge_now",
            "reason": "x", "confidence": "high", "last_service_date": "2026-09-15"}]}

    seen = {}
    real = advisor.make_plan

    def spy(note, today=None, **kw):
        seen["today"] = today
        kw["cycles"] = {"sofa": {"label": "Sofa", "typical_range_days": [180, 365], "source_url": "u"}}
        return real(note, today=today, **kw)

    inputs = tmp_path / "in.csv"
    write_inputs(inputs, [{"id": "A", "note": "Sofa deep clean in September", "assumed_today": "2026-12-11"}])
    scenarios = rs.read_scenarios(inputs)
    original = advisor.make_plan
    advisor.make_plan = spy
    try:
        rows, counts = _run_with(caller, scenarios)
    finally:
        advisor.make_plan = original
    assert seen["today"] == date(2026, 12, 11)
    assert rows[0]["decision"] == "later" and rows[0]["reminder_date"] == "2027-03-14"  # 15 Sep 2026 + 180 days
    assert counts["calls"] == 1


def _run_with(caller, scenarios):
    original = rs.dry_run_caller
    rs.dry_run_caller = caller
    try:
        return rs.run_all(scenarios, 1, dry_run=True)
    finally:
        rs.dry_run_caller = original


def test_a_failed_call_records_class_and_status_only_and_the_run_continues(tmp_path):
    class RateLimitError(Exception):
        status_code = 429

    def caller(note, today, cycles):
        if "bad" in note:
            raise RateLimitError("SECRET text sk-ant-123 and the note")
        return {"off_topic": True, "needs": []}

    scenarios = [{"id": "F", "note": "bad one", "assumed_today": "2026-12-11"},
                 {"id": "G", "note": "fine, sofa", "assumed_today": "2026-12-11"},
                 {"id": "H", "note": "x", "assumed_today": "not a date"}]
    rows, counts = _run_with(caller, scenarios)
    out = tmp_path / "r.csv"
    rs.write_results(rows, out)
    got = {r["id"]: r for r in read(out)}
    assert got["F"]["status"] == "busy" and got["F"]["error"] == "RateLimitError 429" and got["F"]["need"] == ""
    assert got["G"]["category"] == "off-topic"  # the next scenario still ran
    assert got["H"]["error"] == "BadAssumedToday"
    text = out.read_text(encoding="utf-8-sig")
    assert "SECRET" not in text and "sk-ant" not in text
    assert counts["failed_calls"] == 1  # RateLimitError is retried only inside the real call, not by this fake


def test_personal_detail_check_flags_phone_digits_and_flat_names_in_the_output():
    note = "Call me on 98765 43210, I live in Flat 402, Sunrise Apartments. Sofa cleaning please."
    digits, places = rs.personal_items(note)
    assert "9876543210" in digits and any("402" in p for p in places) and any("Sunrise" in p for p in places)
    assert rs.pii_leak(note, "Sofa deep clean. Worth doing soon.") == "no"
    assert rs.pii_leak(note, "We will call 9876543210 about it") == "yes"
    assert rs.pii_leak(note, "Your number 98765 43210 is noted") == "yes"
    assert rs.pii_leak(note, "At Flat 402 the sofa is due") == "yes"
    assert rs.pii_leak(note, "Sunrise is nice") == "yes"
    assert rs.pii_leak("Sofa cleaned in September", "anything") == "n/a"


def test_a_note_with_personal_details_gets_no_leak_through_the_real_scrub(tmp_path):
    note = "Phone 98765 43210. Flat 402, Sunrise Apartments. Sofa cleaned in September."
    inputs = tmp_path / "in.csv"
    write_inputs(inputs, [{"id": "P", "note": note, "assumed_today": "2026-12-11"}])
    rows, _ = rs.run_all(rs.read_scenarios(inputs), 1, dry_run=True)
    assert rows and all(r["pii_leak"] == "no" for r in rows)  # the fake AI never sees them; nothing echoed


def test_input_and_output_options_and_no_overwrite_without_force(tmp_path, capsys):
    inputs, out = tmp_path / "in.csv", tmp_path / "out.csv"
    write_inputs(inputs, [{"id": "S1", "note": "Sofa", "assumed_today": "2026-12-11"}])
    assert rs.main(["--input", str(inputs), "--output", str(out), "--runs", "1", "--dry-run"]) == 0
    first = out.read_text(encoding="utf-8-sig")
    assert rs.main(["--input", str(inputs), "--output", str(out), "--runs", "1", "--dry-run"]) == 2  # refuses
    assert "already exists" in capsys.readouterr().err and out.read_text(encoding="utf-8-sig") == first
    out.write_text("old", encoding="utf-8")
    assert rs.main(["--input", str(inputs), "--output", str(out), "--runs", "1", "--dry-run", "--force"]) == 0
    assert out.read_text(encoding="utf-8-sig").startswith("id,run,need")


# ---------------------------------------------------------------- ROUND 4, FIX 2: counts that tell omitted from dropped (D39)
def test_the_diagnostics_count_needs_from_the_model_kept_and_dropped_without_any_text(tmp_path):
    from datetime import date
    from mvp.eval import run_scenarios
    from mvp.logic import advisor

    note = "Sofa ki safai karwani hai aur bathroom bhi saaf karwana hai."
    needs = [
        {"need": "Sofa deep clean", "type": "one_off", "decision": "skip", "reason": "x", "confidence": "medium", "evidence": "Sofa ki safai karwani hai"},
        {"need": "Bathroom deep clean", "type": "one_off", "decision": "skip", "reason": "x", "confidence": "medium", "evidence": "bathroom bhi saaf karwana hai"},
        {"need": "Pest control", "type": "one_off", "decision": "skip", "reason": "x", "confidence": "medium", "evidence": "cockroaches in the hall"},
    ]
    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    r = advisor.make_plan(note, today=date(2026, 12, 11), caller=lambda n, t, c: {"off_topic": False, "needs": needs},
                          limiter=limiter, log_dir=tmp_path, cycles={})
    assert r.diagnostics == {"needs_from_model": 3, "needs_kept": 2, "needs_dropped_by_check": 1,
                             "drop_classes": {"evidence_not_in_note": 1}, "n_removed_after_check": 0, "removed_classes": {}}
    assert "cockroaches" not in str(r.diagnostics) and "Sofa" not in str(r.diagnostics)
    rows = run_scenarios.rows_for({"id": "s1", "note": note}, 1, r, "")
    assert len(rows) == 2
    for row in rows:
        assert (row["n_from_model"], row["n_kept"], row["n_dropped"], row["drop_classes"]) == (3, 2, 1, "evidence_not_in_note:1")
    assert run_scenarios.COLUMNS[:13] == ["id", "run", "need", "decision", "reminder_date", "category", "confidence", "reason",
                                          "question", "assumed", "status", "error", "pii_leak"]


# ---------------------------------------------------------------- ROUND 5, ITEM 1: the model name is configurable (D42)
def test_the_model_defaults_to_haiku_and_an_environment_variable_overrides_it(monkeypatch):
    from mvp.logic import advisor
    monkeypatch.delenv("MVP_MODEL", raising=False)
    assert advisor.model_name() == "claude-haiku-5-5"
    monkeypatch.setenv("MVP_MODEL", "")
    assert advisor.model_name() == "claude-haiku-5-5"  # an empty value is the same as unset
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    assert advisor.model_name() == "claude-sonnet-5-5"  # read at call time, no reload needed


def test_the_call_uses_the_configured_model_and_the_log_and_csv_carry_its_name(tmp_path, monkeypatch, capsys):
    from datetime import date
    from mvp.eval import run_scenarios
    from mvp.logic import advisor

    sent = {}

    class FakeMessages:
        def create(self, **kw):
            sent["model"] = kw["model"]
            raise RuntimeError("stop here")  # the model name is all this test needs

    class FakeClient:
        def __init__(self, *a, **k):
            self.messages = FakeMessages()

    monkeypatch.setenv("CLAUDE_API_KEY", "test-key-not-real")
    monkeypatch.setattr("anthropic.Anthropic", FakeClient)
    monkeypatch.setenv("MVP_MODEL", "claude-sonnet-5-5")
    try:
        advisor.call_model("a note", date(2026, 12, 11), {})
    except Exception:
        pass
    assert sent["model"] == "claude-sonnet-5-5"

    limiter = advisor.DailyLimit(tmp_path / "c.json", 100)
    advisor.make_plan("Sofa ki safai", today=date(2026, 12, 11), caller=lambda n, t, c: {"off_topic": True, "needs": []},
                      limiter=limiter, log_dir=tmp_path, cycles={})
    assert '"model": "claude-sonnet-5-5"' in (tmp_path / "requests.jsonl").read_text(encoding="utf-8")

    rows, counts = run_scenarios.run_all([{"id": "s", "note": "Sofa deep clean please.", "assumed_today": "2026-12-11"}], 1, dry_run=True)
    assert run_scenarios.COLUMNS[-3:] == ["model", "n_removed_after_check", "removed_classes"] and all(r["model"] == "dry-run (fake AI)" for r in rows)
    out = tmp_path / "r.csv"
    inp = tmp_path / "in.csv"
    inp.write_text("id,note,assumed_today\ns,Sofa deep clean please.,2026-12-11\n", encoding="utf-8")
    assert run_scenarios.main(["--input", str(inp), "--output", str(out), "--runs", "1", "--dry-run"]) == 0
    printed = capsys.readouterr().out
    assert printed.count("Model:") == 2  # named at the start and at the end of the run
    header = out.read_text(encoding="utf-8-sig").splitlines()[0].split(",")
    assert header[-3:] == ["model", "n_removed_after_check", "removed_classes"]
