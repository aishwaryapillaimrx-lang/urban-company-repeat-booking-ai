"""The engine UI's numbers must match the figures recorded in docs/decision_log.md."""

from discovery_engine.app import data


def _by_key(table):
    return {r["key"]: r for r in table}


def test_core_scope_is_863_rows():  # D7 rule 2
    assert len(data.core_rows(data.load_rows())) == 863


def test_tier_a_headline_matches_d7():
    t = _by_key(data.rebooking_table(data.load_rows()))
    assert (t["ac_appliance"]["with_signal"], round(t["ac_appliance"]["wont_share"] * 100)) == (44, 75)
    assert (round(t["ac_appliance"]["ci_low"] * 100), round(t["ac_appliance"]["ci_high"] * 100)) == (61, 85)
    assert (t["repairs_handyman"]["with_signal"], round(t["repairs_handyman"]["wont_share"] * 100)) == (27, 74)
    assert (t["pest_control"]["with_signal"], round(t["pest_control"]["wont_share"] * 100)) == (27, 41)
    assert (t["all"]["with_signal"], round(t["all"]["wont_share"] * 100), round(t["all"]["coverage"] * 100)) == (180, 58, 21)


def test_proxies_move_nothing_more_than_four_points():  # D7 finding
    a = _by_key(data.rebooking_table(data.load_rows()))
    ab = _by_key(data.rebooking_table(data.load_rows(), include_proxies=True))
    for key in a:
        assert abs(a[key]["wont_share"] - ab[key]["wont_share"]) <= 0.045
    assert ab["all"]["with_signal"] == 191


def test_wilson_interval_edge_cases():
    assert data.wilson(0, 0) == (0.0, 0.0)
    low, high = data.wilson(10, 10)
    assert 0.6 < low < 1.0 and high == 1.0


def test_role_tags_cover_all_numbered_themes():  # D10
    roles = data.role_summary(data.load_rows())
    assert roles["tagged"] == 2130 and roles["total"] == 3413


def test_search_ranks_full_matches_first_and_keeps_partial_ones():
    rows = data.load_rows()
    found, exact = data.search_ranked(rows, "refund cancel")
    assert exact
    terms = data._query_terms("refund cancel")

    def hits(r):
        return sum(1 for t in terms if t in data._tokens(data._text(r)))

    scores = [hits(r) for r in found]
    assert scores == sorted(scores, reverse=True)  # more matched words first
    assert scores[0] == 2 and 1 in scores  # full matches lead; partial ones still appear
    assert all(r["source"] == "Google Play (UC)" for r in data.search(rows, sources=["Google Play (UC)"]))


def test_search_closest_matches_when_no_comment_has_every_word():
    rows = data.load_rows()
    found, exact = data.search_ranked(rows, "refund zzzxqv")
    assert not exact and len(found) > 0  # nothing has both words, but refund comments still come back
    assert all("refund" in data._tokens(data._text(r)) for r in found[:5])
    assert data.search_ranked(rows, "zzzxqv") == ([], False)


def test_search_treats_simple_variants_as_the_same_word():
    assert data.stem("refunded") == data.stem("refunds") == data.stem("refund")
    assert data.stem("cancelled") == data.stem("cancellation") == data.stem("cancel")
    rows = data.load_rows()
    assert len(data.search(rows, "refunded")) == len(data.search(rows, "refunds")) > 0
    assert len(data.search(rows, "not booking again")) > 0


def test_search_filters_still_apply_to_ranked_results():
    rows = data.load_rows()
    found = data.search(rows, "refund", core_only=True)
    assert found and all(r["category"] in data.CORE for r in found)


def test_stated_split_matches_core_scope():
    g = data.core_stated(data.load_rows())
    assert (len(g["lapse"]), len(g["repeat"])) == (111, 82)


def test_unmet_needs_match_committed_insights():  # insights.json: pricing 14.7%, quality 14.4%
    needs = dict(data.unmet_needs(data.load_rows()))
    assert round(needs["Fair, clear prices"], 3) == 0.147
    assert round(needs["Work done properly, every time"], 3) == 0.144


def test_returner_vs_leaver_is_sorted_by_gap_and_shares_valid():
    gap = data.returner_vs_leaver(data.load_rows())
    sizes = [abs(r["gap"]) for r in gap]
    assert sizes == sorted(sizes, reverse=True)
    assert all(0 <= r["leave"] <= 1 and 0 <= r["return"] <= 1 for r in gap)


def test_quotes_are_readable_and_spread_across_sources():
    q = data.quotes(data.load_rows(), n=6)
    assert len(q) == 6 and all(70 <= len(x["verbatim"]) for x in q)
    assert max(sum(x["source"] == s for x in q) for s in {x["source"] for x in q}) <= 2


def test_funnel_numbers_match_the_dashboard_summary():
    steps = {name: n for name, n, _ in data.funnel(data.load_rows())}
    assert steps["Comments read"] == 3413
    assert steps["Grouped into topics"] == 2130
    assert steps["On the five main services"] == 863
    assert steps["Say what they'll do"] == 436
    assert steps["Usable for the main question"] == 193  # 180 when only own-text service names are counted


def test_support_and_refunds_separate_leavers_but_trust_is_common():
    t = data.leaver_topics(data.load_rows())
    separate = {r["topic"] for r in t["separate"]}
    common = {r["topic"] for r in t["common"]}
    assert {"Customer support", "Refunds"} <= separate
    assert {"Trust and safety", "How the professional behaved"} <= common


def test_metric_tree_colours_match_the_owner_spec():
    status = {b["key"]: b["status"] for b in data.metric_boxes(data.load_rows(), 17)}
    assert status == {"first": "green", "completes": "amber", "chooses": "amber",
                      "thinks": "amber", "knows": "grey", "need": "grey"}


def test_every_amber_or_grey_box_has_an_interview_row_and_a_how_to_measure():
    boxes = data.metric_boxes(data.load_rows(), 17)
    for b in boxes:
        assert b["influence"] in ("Yes", "Partly", "No") and b["measure"]
        assert (b["interview"] is not None) == (b["status"] != "green")


def test_collection_info_reads_the_committed_dates():
    info = data.collection_info()
    assert (info["first"], info["last"]) == ("2026-11-26", "2026-11-27")
    assert info["models"] == ["claude-haiku-5-5"]


def test_opportunity_order_and_unmeasured_values():
    items = data.opportunity_areas(data.load_rows(), 17)
    assert [o["key"] for o in items] == ["local", "support", "cancel", "thinks", "knows"]
    counts = {o["key"]: o["comments"] for o in items}
    assert counts == {"local": 37, "support": 638, "cancel": 295, "thinks": 75, "knows": None}
    knows = next(o for o in items if o["key"] == "knows")
    assert knows["calm_share"] is None and knows["services"] == [] and knows["sources"] == []
    by = {o["key"]: o for o in items}
    assert by["thinks"]["nothing_wrong"] == by["knows"]["nothing_wrong"] == "Yes"
    assert by["support"]["nothing_wrong"] == by["cancel"]["nothing_wrong"] == "No"


def test_opportunities_point_at_real_metric_boxes():
    titles = {b["title"] for b in data.metric_boxes(data.load_rows(), 17)}
    assert all(o["affects"] in titles for o in data.opportunity_areas(data.load_rows(), 17))


def test_evidence_log_has_all_steps_and_the_to_do_row():
    log = {e["step"]: e for e in data.evidence_log(data.load_rows())}
    assert list(log)[:4] == ["Collect", "Read", "Group", "Count"]
    assert log["Check · hand-label accuracy"]["status"] == "To do"
    assert log["Check · interviews"]["status"] == "In progress"
    assert "133 of 160" in log["Group"]["human"]
    assert "2,130" in log["Check · who is writing"]["sample"]
    assert "55–60%" in log["Count"]["accuracy"]
    assert log["Read"]["accuracy"] == "Not measured"
