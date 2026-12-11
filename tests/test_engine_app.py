"""Structure tests for the engine app: five tabs, plain language, content with no filter,
retired tabs intact."""

import re
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "discovery_engine" / "app" / "engine_app.py")
TABS = ["Summary", "Opportunity areas", "Compare services", "Read the comments", "Can we trust this?"]
FORBIDDEN = re.compile(r"\bTier\b|Wilson|\bD\d{1,2}\b|\bT\d{2}\b")


def _run() -> AppTest:
    return AppTest.from_file(APP, default_timeout=120).run()


def _all_text(at: AppTest) -> list[str]:
    """Every piece of text a visitor can see, across element types."""
    out = [m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info]
    out += [t.value for t in at.title] + [s.value for s in at.subheader]
    out += [f"{m.label} {m.value} {m.delta}" for m in at.metric]
    out += [e.label for e in at.expander] + [m.label for m in at.multiselect]
    out += [t.value.to_string() for t in at.table] + [d.value.to_string() for d in at.dataframe]
    return out


def test_app_has_exactly_five_tabs_in_order_and_does_not_crash():
    at = _run()
    assert not at.exception
    assert [t.label for t in at.tabs] == TABS


def test_start_here_box_sits_at_the_top_of_summary():
    summary = _run().tabs[0]
    texts = [m.value for m in summary.markdown]
    assert texts[0].startswith("**Start here")
    joined = " ".join(texts)
    assert "three columns" in joined and "source filter" in joined and "refund" in joined


def test_no_internal_jargon_on_the_surface():
    at = _run()
    # One deliberate pointer to the decision log is allowed: the interviews caption names D14.
    allowed = "See the problem definition and decision log (D14)."
    hits = [(m.group(0), t[:60]) for t in _all_text(at) for m in FORBIDDEN.finditer(t.replace(allowed, ""))]
    assert hits == []


def test_every_tab_shows_something_with_no_filter_selected():
    at = _run()
    for tab in at.tabs:
        assert len(tab.markdown) >= 3, tab.label
    assert at.session_state["q"] == ""  # nothing selected
    read = " ".join(m.value for m in at.tabs[3].markdown)
    assert "Showing **all 3,413** comments" in read
    assert len(at.get("vega_lite_chart")) == 3  # funnel, compare services, source mix


def test_footer_is_short_and_on_every_tab():
    at = _run()
    footers = [c.value for c in at.caption if c.value.startswith("Comments collected")]
    assert len(footers) == 5
    assert all(f.endswith("Full evidence log: [open the document](https://docs.google.com/document/d/1Hcps3hU6kbLSQFWkMQdUQKlWriYpn0BI8gz-MvT5Xeg/edit?usp=sharing)") for f in footers)
    assert all("Read by" not in f and "accuracy" not in f for f in footers)


def test_trust_tab_ends_with_the_five_step_strip_with_sizes():
    trust = " ".join(m.value for m in _run().tabs[4].markdown)
    for step in ("1. Collect", "2. Read", "3. Group", "4. Count", "5. Check"):
        assert step in trust
    assert "3,413 comments" in trust and "2,130 comments in 9 topics" in trust and "863 main-service comments" in trust


def test_company_figure_sits_next_to_the_headline_number():
    compare = _run().tabs[2]
    labels = [m.label for m in compare.metric]
    assert labels[0].startswith("Say they won't return") and labels[1].startswith("Of Urban Company's transaction value")


def test_retired_tabs_still_render_from_their_module():
    def page():
        from discovery_engine.app import retired_tabs

        retired_tabs.metric_breakdown()
        retired_tabs.interviews_to_test()
        retired_tabs.ai_evidence_log()
        retired_tabs.how_it_works()
        retired_tabs.answers_to_the_brief()

    at = AppTest.from_function(page, default_timeout=120).run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "What has to be true" in text and "How the AI was used" in text and "The brief asks eight questions" in text


def test_deck_material_files_exist_and_carry_the_key_facts():
    folder = ROOT / "docs" / "deck_material"
    names = ["metric_breakdown.md", "interviews_to_test.md", "evidence_log_material.md",
             "engine_how_it_works.md", "answers_to_the_brief.md"]
    files = {n: (folder / n).read_text(encoding="utf-8") for n in names}
    assert "| Result |" in files["interviews_to_test.md"]
    log = files["evidence_log_material.md"]
    assert "133 of 160" in log and "2,130" in log and "55-60%" in log and "16 of 20" in log
    assert "Check · hand-label accuracy" in log and "Customers (share of labelled comments)" in log
    assert "3,413 comments" in files["engine_how_it_works.md"]
    assert "Metric breakdown" in files["metric_breakdown.md"] or "what has to be true" in files["metric_breakdown.md"].lower()


def test_small_fixes_text_is_present():
    at = _run()
    joined = " ".join(_all_text(at))
    assert "public sources, plus company filings" in joined
    assert "The best-supported opportunities come only from people who complained" in joined
    assert "About the local-provider numbers" in joined
    assert "say they won't return" in joined


def test_compare_coverage_is_whole_numbers():
    at = _run()
    for d in at.dataframe:
        if "Share who say" in d.value.columns:
            assert all(float(v) == int(v) for v in d.value["Share who say"])


def test_read_order_is_fixed_random_and_checkbox_filters():
    first = _run()
    second = _run()
    assert [e.label for e in first.expander][:5] == [e.label for e in second.expander][:5]
    at = first
    at.checkbox(key="f_core").check().run()
    assert any("Showing **1,256** of 3,413" in m.value for m in at.markdown)


def test_clip_adds_ellipsis_only_when_cut():
    import sys
    sys.path.insert(0, str(ROOT))
    from discovery_engine.app.ui_common import clip

    assert clip("short text", 50) == "short text"
    cut = clip("word " * 40, 22)
    assert cut.endswith("…") and len(cut) <= 23


def test_read_caption_says_closest_matches_when_no_exact_match():
    at = _run()
    at.text_input(key="q").set_value("refund zzzxqv").run()
    assert not at.exception
    assert any("Closest matches" in c.value for c in at.caption)
    at.text_input(key="q").set_value("refund").run()
    assert any("Best matches first" in c.value for c in at.caption)


def test_hand_check_is_marked_done_and_in_the_footer():
    at = _run()
    row = [d for d in at.table if "AI reading accuracy" in d.value.index][0].value.loc["AI reading accuracy"]
    assert row["Status"] == "Done" and "19 for what the person says they'll do" in row["What we did"]
    assert "11 of 18 for who is writing" in row["What we did"]
    footers = [c.value for c in at.caption if c.value.startswith("Comments collected")]
    assert len(footers) == 5 and all("Checked by hand on 20 comments (details in the evidence log)" in f for f in footers)


def test_summary_third_column_reports_the_interviews():
    summary = " ".join(m.value for m in _run().tabs[0].markdown) + " " + " ".join(c.value for c in _run().tabs[0].caption)
    assert "**What 7 interviews added**" in summary and "Only interviews can answer" not in summary
    assert "3 of 7" in summary and "Four of seven booked around an occasion" in summary
    assert "only 2 qualifying people" in summary
    assert "Forgetting to schedule came up unprompted once (and that person asked for a reminder)." in summary
    assert "One other person also asked for a reminder; another asked to repeat the last order." in summary
    assert "a reminder was asked for by two others" not in summary
    assert "7 interviews: a small sample. See the problem definition and decision log (D14)." in summary
