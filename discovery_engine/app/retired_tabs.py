"""RETIRED tabs. Not used by the live app (`engine_app.py`); kept so nothing is lost.

The engine app was cut from ten tabs to five to make it easier for a first-time visitor. The five tabs
below were taken out. Their content is also written up as markdown in `docs/deck_material/`.

Each function draws one retired tab and can be called from any Streamlit page:

    from discovery_engine.app import retired_tabs
    retired_tabs.metric_breakdown()

Every function is self-contained: it reads the same shared values as the live app.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from discovery_engine.app import data
from discovery_engine.app.ui_common import (
    STATUS,
    TABLE_CSS,
    TREE_CSS,
    bar,
    box_html,
    chip,
    colors,
    finish,
    html_table,
    _e,
    pct,
    shared,
    short_source,
    show_quotes,
    strength,
)


def metric_breakdown() -> None:
    """Tab: Metric breakdown. The tree of what must be true for a repeat booking."""
    ctx = shared()
    st.markdown("### What has to be true for someone to book again within 90 days")
    boxes = data.metric_boxes(ctx.rows, ctx.clear_cases)
    links = [b for b in boxes if b["key"] != "first"]
    foundation = next(b for b in boxes if b["key"] == "first")
    tree = (
        '<div class="mt-wrap"><div class="mt-top">Repeat within 90 days'
        "<br><span>a second booking within 90 days of a completed booking</span></div>"
        '<div class="mt-eq">=</div><div class="mt-row">'
        + '<div class="mt-op">&times;</div>'.join(box_html(b) for b in links)
        + '</div><div class="mt-under">Underneath all of these:</div>'
        + box_html(foundation)
        + "</div>"
    )
    legend = "".join(
        f'<span class="mt-leg" style="background:{bg};border:2px {style} {border}">{sym} {label}</span>'
        for label, sym, bg, border, style in (STATUS["green"], STATUS["amber"], STATUS["grey"])
    )
    st.markdown(TREE_CSS + '<div style="margin:6px 0 14px">' + legend + "</div>" + tree, unsafe_allow_html=True)
    st.caption(
        "Every link has to hold. The colour shows how well the public comments support it, and each box says so in words as well. "
        "The brief rules out discounts, price changes and changes to professionals, so the product can only act on links marked Yes or Partly."
    )


def interviews_to_test() -> None:
    """Tab: What interviews must test."""
    ctx = shared()
    sup = ctx.by_topic["Customer support"]
    st.markdown("### What only interviews can tell us")
    st.markdown(
        "The comments show customers who left because something went wrong. The interviews must find out what happens "
        "to everyone else. There is one row for every box in the metric breakdown that is not yet well supported (amber or grey), "
        "and the Result column stays empty until the interviews are done."
    )
    tboxes = data.metric_boxes(ctx.rows, ctx.clear_cases)
    trows = [(b["title"], *b["interview"], "") for b in tboxes if b["status"] != "green"]
    trows += [
        ("The first booking was acceptable (check)", "Do support and refund problems really set leavers apart?",
         f"Comments say yes ({sup['leave']:.0%} vs {sup['return']:.0%} for support), but only among people who complained.",
         "Quiet leavers mention them rarely or not at all.", ""),
        ("A need arises (AC timing)", "Is the AC and repairs gap about timing, not dissatisfaction?",
         "AC servicing is seasonal; comments can't separate the two.",
         "AC customers who didn't rebook say the need hadn't come back yet.", ""),
    ]
    st.table(
        pd.DataFrame(
            trows, columns=["Metric box", "Question", "Why the engine can't tell", "What would count as an answer", "Result"]
        ).set_index("Metric box")
    )
    st.markdown("**How we will judge it.** The rule is written down before the interviews, so we can't move it afterwards.")
    st.markdown(
        "- **Supported:** the test above is met.\n"
        "- **Not supported:** nobody raises timing or 'who to call', or their main reason is the service itself or price. Then we rethink the segment.\n"
        "- **Mixed:** one person, or only when asked directly. We report weak support and don't lock the choice.\n"
        "- If fewer than 3 such customers are found, we say the test couldn't be run."
    )


def ai_evidence_log() -> None:
    """Tab: AI evidence log."""
    ctx = shared()
    st.markdown("### How the AI was used, and how we checked it")
    st.markdown("One row per step. Where nobody has measured something yet, the table says so.")
    steps = data.evidence_log(ctx.rows)
    status_kind = {"Done": "green", "In progress": "amber", "To do": "grey"}
    log_body = [
        [
            f"{_e(e['step'])}<br>{chip(e['status'], status_kind[e['status']])}",
            _e(e["ai"]), _e(e["model"]), _e(e["sample"]), _e(e["human"]),
            _e(e["accuracy"]), _e(e["corrected"]), _e(e["failures"]),
        ]
        for e in steps
    ]
    st.markdown(
        TABLE_CSS
        + html_table(
            ["Step", "What the AI did", "Model and prompt", "Sample size", "What a human checked",
             "Agreement or accuracy", "What was corrected", "Known failure modes"],
            log_body, [9, 14, 11, 10, 14, 13, 14, 15],
        ),
        unsafe_allow_html=True,
    )
    st.caption(
        "Checks and corrections are as recorded in the project's decision log; sizes and shares are computed from the data. "
        "“Not measured” means nobody has measured it yet. “About” marks a small hand check, not a full test."
    )


def how_it_works() -> None:
    """Tab: How it works (full text)."""
    ctx = shared()
    themes, counts = ctx.themes, ctx.counts
    st.markdown("### How the engine works")
    themed = sum(t["rows"] for t in themes if t["theme_id"] != "T00")
    st.table(
        pd.DataFrame(
            [
                ("1. Collect", f"{counts['records']:,} comments", "App store reviews, YouTube comments and Reddit threads. Public only, and each source's rules were checked."),
                ("2. Read", f"{counts['llm_extracted']:,} comments", "An AI reads each comment and fills the same form: reason, what they'll do, service, mood, topics."),
                ("3. Group", f"{themed:,} comments in {len(themes) - 1} topics", "Comments with similar meaning are grouped. We named the topics and the owner corrected some."),
                ("4. Count", f"{counts['core_own_text']:,} main-service comments", "Code, not AI, does all the counting, and shows how many comments each number rests on."),
                ("5. Check", "see the Can we trust this? tab", "Bias checks, who is writing, and checks against hand labels and interviews."),
            ],
            columns=["Step", "Size", "What happens"],
        ).set_index("Step")
    )
    st.markdown("### Topics we found")

    def use_plain(u: str) -> str:
        if u.startswith("Customer experience"):
            return "Customer experience"
        if u.startswith("Discussion"):
            return "Chatter, not customers"
        if u.startswith("Short"):
            return "Short comments"
        return "Outside our scope"

    tdf = pd.DataFrame(themes)
    st.dataframe(
        pd.DataFrame(
            {
                "Topic": tdf["label"],
                "Comments": tdf["rows"],
                "Mostly from": tdf.apply(lambda r: f"{short_source(r['main_source'])} ({r['main_source_share']:.0%})" if r["rows"] else "", axis=1),
                "About": tdf["use"].map(use_plain),
                "Are customers": tdf["customer_share"],
            }
        ),
        hide_index=True, width="stretch",
        column_config={"Are customers": st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="percent")},
    )
    st.caption(
        "About 40% of grouped comments are forum or video chatter, so only the 'customer experience' topics describe what customers go through. "
        f"AI model used for reading: {', '.join(counts['models'])}."
    )


def answers_to_the_brief() -> None:
    """Tab: Answers to the brief (the eight questions, in full)."""
    ctx = shared()
    rows, bias, table, split = ctx.rows, ctx.bias, ctx.table, ctx.split
    n_main, n_leave, n_return, by_topic = ctx.n_main, ctx.n_leave, ctx.n_return, ctx.by_topic
    c = colors()
    st.markdown("The brief asks eight questions. Here is what the comments tell us about each, and how sure we are.")
    st.caption("**Partial**: some evidence, with gaps.  **Interviews needed**: public comments don't say.")

    # 1. Expectations after the booking
    post = data.after_service(rows)
    top3 = data.top_topics(post)
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 1. What do customers expect once a booking is complete?")
        with c2:
            strength("Partial")
        st.markdown(
            f"After the visit, people mostly talk about **{top3[0][0].lower()}**, **{top3[1][0].lower()}** and "
            f"**{top3[2][0].lower()}**. Most of this is complaints, so it shows what went wrong more than what was hoped for."
        )
        m1, m2 = st.columns(2)
        m1.metric("Comments about after the visit", f"{len(post):,}", f"{len(post) / len(rows):.0%} of all", delta_color="off")
        m2.metric(f"Mention {top3[0][0].lower()}", pct(top3[0][1]))
        with st.expander("Read examples"):
            show_quotes(data.quotes(data.tag_rows(post, "expectations")))

    # 2. How people decide a service is needed
    rem = data.tag_rows(rows, "reminders")
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 2. How do they decide a home service is needed, and when?")
        with c2:
            strength("Interviews needed")
        st.markdown(
            "Public comments rarely say why someone booked at that moment. "
            "**This is one of the main things the interviews must find out.**"
        )
        m1, m2 = st.columns(2)
        m1.metric("Talk about the time before booking", pct(data.stage_share(rows, "pre_booking")))
        m2.metric("Mention reminders or timing", pct(len(rem) / len(rows)))
        with st.expander("Read examples"):
            show_quotes(data.quotes(rem))

    # 3 and 5. Who or what they turn to
    sw = data.tag_rows(rows, "switching_local")
    by_src = data.tag_share_by_source(rows, "switching_local")
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 3 and 5. Who or what do they turn to, and what do they do outside the app?")
        with c2:
            strength("Partial")
        st.markdown(
            f"About **{len(sw) / len(rows):.0%}** of comments mention local technicians or other options. "
            f"It comes up on Reddit ({pct(by_src.get('Reddit (manual capture)'))}) far more than in app reviews "
            f"({pct(by_src.get('Google Play (UC)'))}), because app reviews are about the app, not the alternatives."
        )
        m1, m2 = st.columns(2)
        m1.metric("Comments that mention it", f"{len(sw):,}")
        m2.metric("Clearly left for a local provider", bias["silent_leaver_proxies"]["count"], "a minimum, not a total", delta_color="off")
        with st.expander("Read examples"):
            show_quotes(data.quotes(sw))

    # 4. Why they did or did not book again
    lt = data.top_topics(split["lapse"], 3)
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 4. Why did they, or didn't they, book again, in their own words?")
        with c2:
            strength("Partial")
        st.caption("Only 1 in 5 comments states an intention, and people who quietly left leave no comment.")
        st.markdown(
            f"Among the **{n_main} comments on the five main services** that say what they'll do, "
            f"**{n_leave / n_main:.0%} say they won't use Urban Company again**. They talk most about "
            f"**{lt[0][0].lower()}**, **{lt[1][0].lower()}** and **{lt[2][0].lower()}**."
        )
        m1, m2 = st.columns(2)
        m1.metric("Won't book again", n_leave)
        m2.metric("Will book again", n_return)
        with st.expander("Read what they said"):
            left, right = st.columns(2)
            with left:
                st.markdown("**Won't book again**")
                show_quotes(data.quotes(split["lapse"], 3))
            with right:
                st.markdown("**Will book again**")
                show_quotes(data.quotes(split["repeat"], 3))
        st.caption(ctx.count_note)

    # 6. What separates returners from leavers
    groups = data.leaver_topics(rows)
    shown = groups["separate"] + groups["common"]
    sup, ref = by_topic["Customer support"], by_topic["Refunds"]
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 6. What separates customers who return from those who don't?")
        with c2:
            strength("Partial")
        st.markdown(
            f"**Customer support** ({sup['leave']:.0%} of leavers vs {sup['return']:.0%} of returners) and "
            f"**refunds** ({ref['leave']:.0%} vs {ref['return']:.0%}) are what set leavers apart: returners almost never raise them."
        )
        common = [r for r in groups["common"] if r["topic"] in ("Trust and safety", "How the professional behaved")]
        if len(common) == 2:
            st.markdown(
                f"**Trust and safety** ({common[0]['leave']:.0%} vs {common[0]['return']:.0%}) and **how the professional behaved** "
                f"({common[1]['leave']:.0%} vs {common[1]['return']:.0%}) come up a lot in both groups, so they don't separate them."
            )
        long = pd.DataFrame(
            [{"Topic": r["topic"], "Group": "Won't book again", "Share": round(r["leave"] * 100)} for r in shown]
            + [{"Topic": r["topic"], "Group": "Will book again", "Share": round(r["return"] * 100)} for r in shown]
        )
        long["Label"] = long["Share"].map(lambda v: f"{v}%")
        base = alt.Chart(long).encode(
            y=alt.Y("Topic:N", sort=[r["topic"] for r in shown], title=None, axis=alt.Axis(labelLimit=240)),
            yOffset="Group:N",
        )
        bars = base.mark_bar(size=14, cornerRadiusEnd=3).encode(
            x=alt.X("Share:Q", title="% of comments in the group that mention it", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color(
                "Group:N",
                scale=alt.Scale(domain=["Won't book again", "Will book again"], range=[c.blue, c.orange]),
                legend=alt.Legend(orient="top", title=None),
            ),
        )
        text = base.mark_text(align="left", dx=5, fontSize=12, color=c.ink).encode(x="Share:Q", text="Label:N")
        st.altair_chart(finish(bars + text, 36 * len(shown) + 60), width="stretch")
        if any(r["topic"] == "Going to local providers" for r in shown):
            st.caption(
                "On the “Going to local providers” bar: people who clearly left for a local provider are part of the "
                "won't-return group, so this gap is partly built in."
            )
        st.caption(
            f"Based on {n_main} comments on the five main services ({n_leave} won't book again, {n_return} will). "
            "Small groups, so read this as a pattern to test in interviews, not a measurement."
        )

    # 7. Differences by service, city, household, how found
    cities = data.city_summary(rows)
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 7. How do patterns differ by service, city, household type and how they found us?")
        with c2:
            strength("Partial")
        ac, repairs = table["ac_appliance"], table["repairs_handyman"]
        q7 = pd.DataFrame(
            [
                ("Service", "Some evidence",
                 f"AC ({pct(ac['wont_share'])}) and repairs ({pct(repairs['wont_share'])}) have the most people saying they won't return. See the Compare services tab."),
                ("City", "Too thin",
                 f"A city is named in {pct(cities['known_share'])} of comments, and only {len(cities['comparable_cities'])} cities have enough to compare."),
                ("Household type", "Interviews needed", "Public comments don't say who lives in the home or who books."),
                ("How they found Urban Company", "Interviews needed", "Almost never mentioned in public comments."),
            ],
            columns=["Pattern by", "What we have", "Detail"],
        ).set_index("Pattern by")
        st.table(q7)  # st.table wraps long text; st.dataframe cuts it off

    # 8. Unmet needs
    needs = data.unmet_needs(rows)
    with st.container(border=True):
        c1, c2 = st.columns([5, 1])
        c1.markdown("#### 8. What unmet needs come up again and again?")
        with c2:
            strength("Partial")
        st.markdown("These are the main need behind each comment, as a share of all comments.")
        ndf = pd.DataFrame({"Need": [n for n, _ in needs], "Share": [round(v * 100, 1) for _, v in needs]})
        ndf["Label"] = ndf["Share"].map(lambda v: f"{v:.0f}%")
        st.altair_chart(bar(ndf, "Need", "Share", "Label", 190), width="stretch")
        st.caption("Mostly problems with the service itself. Price is outside what this project can change.")
