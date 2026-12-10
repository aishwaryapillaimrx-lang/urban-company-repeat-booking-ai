"""Discovery engine UI (Streamlit), written for business readers.

Read-only: it uses committed data, makes no AI calls and never contacts Urban Company. Every
number is computed in `data.py` from the comments. Five tabs; the tabs that were retired live in
`retired_tabs.py` and in `docs/deck_material/`.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

# Make `discovery_engine` importable when Streamlit runs this file directly (Render, local).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from discovery_engine.app import data  # noqa: E402
from discovery_engine.app.ui_common import (  # noqa: E402
    PAGE_SIZE,
    TABLE_CSS,
    _e,
    bar,
    chip,
    clip,
    colors,
    finish,
    footer,
    html_table,
    pct,
    shared,
    short_source,
    strength,
)

st.set_page_config(page_title="Why customers book again, or don't", layout="wide")
st.markdown(
    """
    <style>
      .block-container {padding-top: 2rem; padding-bottom: 2rem; max-width: 1400px; margin-left: auto; margin-right: auto;}
      [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap: 0.8rem;}
      h1 {font-size: 2rem !important; padding-bottom: 0.25rem;}
      [data-testid="stMetricValue"] {font-size: 1.6rem;}
      [data-testid="stMetricDelta"] {white-space: nowrap;}
      @media (max-width: 640px) {
        [data-testid="stMetricDelta"] {white-space: normal;}
        .block-container {padding-left: 1rem; padding-right: 1rem;}
      }
    </style>
    """,
    unsafe_allow_html=True,
)

ctx = shared()
rows, bias, counts, table, mix, roles = ctx.rows, ctx.bias, ctx.counts, ctx.table, ctx.mix, ctx.roles
stated, split, allc, loud = ctx.stated, ctx.split, ctx.allc, ctx.loud
n_leave, n_return, n_main, by_topic, retained = ctx.n_leave, ctx.n_return, ctx.n_main, ctx.by_topic, ctx.retained
themes, count_note = ctx.themes, ctx.count_note
C = colors()  # read on every run so a light/dark switch is picked up

# ---------- header ----------
st.title("Why do some customers book again, and others don't?")
st.markdown(
    "We read **public comments** about Urban Company to find out why customers do or don't book another "
    "service within 90 days. This is the discovery step: it comes before any solution."
)
h1, h2, h3 = st.columns(3)
h1.metric("Comments read", f"{counts['records']:,}")
h2.metric("Sources", f"{len(mix)}", "public sources, plus company filings", delta_color="off")
h3.metric("Say whether they'd book again", f"{stated:,}", f"{stated / counts['records']:.0%} of all comments", delta_color="off")
st.info(
    "**Treat the numbers as direction, not exact.** People who write online lean negative, "
    "and people who quietly stopped booking leave no comment. See *Can we trust this?*"
)

tab_sum, tab_opp, tab_cmp, tab_read, tab_trust = st.tabs(
    ["Summary", "Opportunity areas", "Compare services", "Read the comments", "Can we trust this?"]
)

# ---------- Summary ----------
with tab_sum:
    with st.container(border=True):
        st.markdown("**Start here. Three things to try:**")
        st.markdown(
            "1. Read the three columns below: what we're fairly sure of, what we suspect, and what 7 interviews added.\n"
            "2. Open **Compare services** and switch the source filter to see how the picture changes.\n"
            "3. Open **Read the comments** and search a word, for example “refund”."
        )

    sup, ref = by_topic["Customer support"], by_topic["Refunds"]
    st.markdown("### Where we stand")
    c1, c2, c3 = st.columns(3)
    with c1:
        with st.container(border=True):
            st.markdown("**We're fairly confident**")
            st.markdown(
                f"- Public comments lean negative: **{loud['review_platform_negative_share']:.0%}** negative in app reviews, "
                f"**{loud['other_sources_negative_share']:.0%}** elsewhere.\n"
                f"- Only **{stated / counts['records']:.0%}** of comments say what the person will do."
            )
    with c2:
        with st.container(border=True):
            st.markdown("**We suspect**")
            st.markdown(
                f"- Among the **{stated / counts['records']:.0%}** who say what they'll do, **{pct(allc['wont_share'])}** of those on a "
                f"main service say they won't return ({allc['with_signal']} comments), more for AC and repairs.\n"
                f"- Support and refund problems set leavers apart: support **{sup['leave']:.0%} vs {sup['return']:.0%}**, "
                f"refunds **{ref['leave']:.0%} vs {ref['return']:.0%}** (leavers vs returners).\n"
                "- Part of the AC and repairs gap may be timing, since AC servicing is seasonal.\n"
                f"- Some leavers quietly move to local providers. We found only **{ctx.clear_cases}** clear cases, a minimum."
            )
    with c3:
        with st.container(border=True):
            st.markdown("**What 7 interviews added**")
            st.markdown(
                "- Most people who didn't rebook said price or a cheaper local provider, not a bad experience (3 of 7).\n"
                "- Forgetting to schedule came up unprompted once (and that person asked for a reminder). One other person also asked for a reminder; another asked to repeat the last order.\n"
                "- Four of seven booked around an occasion (guests, festival, moving).\n"
                "- Our test of whether households don't know when the need returns could not be run: only 2 qualifying people."
            )
            st.caption("7 interviews: a small sample. See the problem definition and decision log (D14).")

    st.markdown("### How the numbers narrow")
    fsteps = data.funnel(rows)
    labels = [
        f"{fsteps[0][1]:,}  comments read",
        f"{fsteps[1][1]:,}  grouped into topics",
        f"{fsteps[2][1]:,}  on the five main services",
        f"{fsteps[3][1]:,}  say what they'll do",
        f"{allc['with_signal']}–{fsteps[4][1]}  usable for the main question",
    ]
    top = fsteps[0][1]
    fdf = pd.DataFrame(
        {
            "step": [f"{i + 1}" for i in range(5)],
            "lo": [-s[1] / 2 for s in fsteps],
            "hi": [s[1] / 2 for s in fsteps],
            "label": labels,
            "detail": [s[2] for s in fsteps],
            "tx": [top / 2 + top * 0.04] * 5,
        }
    )
    fbase = alt.Chart(fdf).encode(y=alt.Y("step:N", sort=None, axis=None))
    fbars = fbase.mark_bar(size=26, cornerRadius=3, color=C.blue).encode(
        x=alt.X("lo:Q", axis=None, scale=alt.Scale(domain=[-top / 2, top * 1.9])), x2="hi:Q",
        tooltip=[alt.Tooltip("label:N", title=""), alt.Tooltip("detail:N", title="")],
    )
    ftext = fbase.mark_text(align="left", fontSize=14, color=C.ink).encode(x="tx:Q", text="label:N")
    st.altair_chart(finish(fbars + ftext, 230), width="stretch")
    st.caption(
        "Each step is a different cut of the comments, not always a smaller piece of the one above. "
        "For example the 436 includes other services, and the 863 includes short comments that weren't grouped into topics."
    )

    # The brief's questions, as short cards. The full write-up is in docs/deck_material/answers_to_the_brief.md.
    st.markdown("### What the brief asked, and what we found")
    st.caption("**Partial**: some evidence, with gaps.  **Interviews needed**: public comments don't say.")
    post = data.after_service(rows)
    top3 = data.top_topics(post)
    rem = data.tag_rows(rows, "reminders")
    sw = data.tag_rows(rows, "switching_local")
    by_src = data.tag_share_by_source(rows, "switching_local")
    lt = data.top_topics(split["lapse"], 3)
    ac, repairs = table["ac_appliance"], table["repairs_handyman"]
    needs = data.unmet_needs(rows, 4)
    common = {r["topic"]: r for r in data.leaver_topics(rows)["common"]}
    cards = [
        ("What do customers expect once a booking is done?", "Partial",
         f"After the visit, people mostly talk about {top3[0][0].lower()}, {top3[1][0].lower()} and {top3[2][0].lower()}. "
         "Mostly complaints, so it shows what went wrong more than what was hoped for."),
        ("How and when do they decide a service is needed?", "Interviews needed",
         f"Public comments rarely say. Only {pct(data.stage_share(rows, 'pre_booking'))} are about the time before booking, "
         f"and {pct(len(rem) / len(rows))} mention reminders or timing."),
        ("Who or what do they turn to, inside or outside the app?", "Partial",
         f"About {len(sw) / len(rows):.0%} of comments mention local technicians or other options: "
         f"{pct(by_src.get('Reddit (manual capture)'))} on Reddit, {pct(by_src.get('Google Play (UC)'))} in Google Play reviews."),
        ("Why did they, or didn't they, book again?", "Partial",
         f"Of {n_main} comments on the five main services that say, {n_leave / n_main:.0%} won't use us again. "
         f"They talk most about {lt[0][0].lower()}, {lt[1][0].lower()} and {lt[2][0].lower()}."),
        ("What separates people who return from those who don't?", "Partial",
         f"Support ({sup['leave']:.0%} vs {sup['return']:.0%}) and refund ({ref['leave']:.0%} vs {ref['return']:.0%}) problems show up "
         "almost only among leavers. Trust and how the professional behaved come up in both groups."),
        ("Does it differ by service, city, household or how they found us?", "Partial",
         f"By service: AC ({pct(ac['wont_share'])}) and repairs ({pct(repairs['wont_share'])}) have the most people saying they won't return. "
         "City is too thin; household type and how they found us need interviews."),
        ("What unmet needs come up again and again?", "Partial",
         f"{needs[0][0]}, {needs[1][0].lower()}, {needs[2][0].lower()} and {needs[3][0].lower()}. "
         "Mostly problems with the service itself; price is outside what this project can change."),
    ]
    for i in range(0, len(cards), 2):
        cols = st.columns(2)
        for col, (title, badge, text) in zip(cols, cards[i : i + 2]):
            with col, st.container(border=True):
                head, tag = st.columns([4, 2])
                head.markdown(f"**{title}**")
                with tag:
                    strength(badge)
                st.markdown(text)

    st.markdown("### Why we need interviews")
    with st.container(border=True):
        see, blind = st.columns(2)
        with see:
            st.markdown("**Who this engine can see**")
            st.markdown(
                "Customers who left because something went wrong, and said so in public:\n"
                "- professionals who didn't turn up\n- support that didn't answer\n- refunds that didn't arrive"
            )
        with blind:
            st.markdown("**Who it can't see**")
            st.markdown(
                "Customers where nothing went wrong, who quietly drifted to a local provider and never wrote a word.\n\n"
                "The brief says to find the reason for exactly these customers."
            )
    footer()

# ---------- Opportunity areas ----------
with tab_opp:
    st.markdown("### Five opportunities, side by side")
    st.markdown(
        "Booking again takes five things to go right: a **need arises**, the customer **knows** Urban Company offers the service, "
        "**thinks of it**, **chooses it** over a local provider, family or a WhatsApp group, and the **booking completes**. "
        "Each opportunity below affects one of those."
    )
    st.markdown("The last row matters most: the brief is about customers where **nothing went wrong**.")
    st.info(
        "The best-supported opportunities come only from people who complained. "
        "The two that apply when nothing went wrong are the least measured."
    )
    items = data.opportunity_areas(rows, ctx.clear_cases)
    evidence_kind = {"Clear": "green", "Partial": "amber", "Interviews needed": "grey"}
    nothing_kind = {"Yes": "blue", "Unclear": "grey", "No": "plain"}

    def n_cell(o: dict) -> str:
        if o["comments"] is None:
            return f"<b>Not measured</b><br><small>{_e(o['count_note'])}</small>"
        return f"<b>{o['comments']:,}</b> ({o['share']:.1%} of all)<br><small>{_e(o['count_note'])}</small>"

    def services_cell(o: dict) -> str:
        if o["comments"] is None:
            return "Not measured"
        return "<br>".join(f"{_e(name)} ({n})" for name, n in o["services"])

    def sources_cell(o: dict) -> str:
        if o["comments"] is None:
            return "Not measured"
        return "<br>".join(f"{_e(short_source(name))} {share:.0%}" for name, share in o["sources"])

    def nothing_cell(o: dict) -> str:
        tone = "Not measured" if o["calm_share"] is None else f"{o['calm_share']:.0%} of these comments are positive or neutral in tone"
        return f"{chip(o['nothing_wrong'], nothing_kind[o['nothing_wrong']])}<br><small>{_e(o['nothing_note'])}<br>{_e(tone)}</small>"

    body = [
        ["Part of the booking it affects"] + [_e(o["affects"]) for o in items],
        ["Comments that support it"] + [n_cell(o) for o in items],
        ["Services it comes from"] + [services_cell(o) for o in items],
        ["Sources it comes from"] + [sources_cell(o) for o in items],
        ["How strong is the evidence?"] + [chip(o["evidence"], evidence_kind[o["evidence"]]) for o in items],
        ["Can the product influence it from the customer's side?"]
        + [f"<b>{_e(o['influence'])}</b><br><small>{_e(o['influence_note'])}</small>" for o in items],
        ["Applies when nothing went wrong with the booking?"] + [nothing_cell(o) for o in items],
    ]
    st.markdown(
        TABLE_CSS + html_table([""] + [_e(o["title"]) for o in items], body, [14] + [17] * 5, hl_rows=(6,)),
        unsafe_allow_html=True,
    )
    local_n = next(o["comments"] for o in items if o["key"] == "local")
    st.caption(
        f"About the local-provider numbers: **{local_n}** = AC and repairs comments that mention local options; "
        f"**{len(data.tag_rows(rows, 'switching_local'))}** = all comments that mention local options; "
        f"**{ctx.clear_cases}** = people who clearly left for a local provider."
    )
    with st.container(border=True):
        st.markdown("**Why this order**")
        st.markdown(
            "Left to right: first by how well the comments support it, then by whether it can apply when nothing went wrong, "
            "then by number of comments. There are no scores or weights.\n\n"
            "The three best-supported opportunities come only from people who complained, so they say little about the customers "
            "the brief cares about. The two that apply when nothing went wrong, remembering and knowing, sit last only because "
            "public comments barely cover them. The interviews are what could move them up."
        )
    st.caption(
        "A comment can support more than one opportunity. Counts include comments that name no service or a service outside "
        "our five main ones, so they are not directly comparable with the Compare services tab. Tone is the AI's reading of each "
        "comment: a rough sign, not proof that nothing went wrong. “Not measured” means the data has no field for it."
    )
    footer()

# ---------- Compare services ----------
with tab_cmp:
    st.markdown("### Out of people who say what they'll do, how many say they won't use us again?")
    st.caption(f"All core services, {allc['with_signal']} comments where the person names the service themselves.")
    with st.expander("Options"):
        proxies = st.toggle("Also count people who describe stopping or repeating (weaker evidence)", value=False)
        source_pick = st.multiselect(
            "Only look at these sources (services compare fairest inside one source)",
            options=[m["source"] for m in mix], default=[], format_func=short_source,
        )
    scoped = [r for r in rows if not source_pick or r["source"] in source_pick]
    tbl = pd.DataFrame(data.rebooking_table(scoped, include_proxies=proxies))
    tbl = tbl[tbl["with_signal"] > 0].copy()
    tbl["pct"] = (tbl["wont_share"] * 100).round(0)
    tbl["lo"] = (tbl["ci_low"] * 100).round(0)
    tbl["hi"] = (tbl["ci_high"] * 100).round(0)
    tbl["note"] = tbl.apply(
        lambda r: f"{r['pct']:.0f}%  ({r['with_signal']} comments)"
        + ("  too few" if r["indicative"] else "")
        + ("  not comparable" if r["key"] == "pest_control" else ""),
        axis=1,
    )
    tbl["range"] = tbl.apply(lambda r: f"Likely range {r['lo']:.0f}% to {r['hi']:.0f}%", axis=1)
    tbl["muted"] = tbl["key"].eq("pest_control") | tbl["indicative"]
    order = [*data.CORE.values(), "All core"]
    base = alt.Chart(tbl).encode(y=alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelLimit=220)))
    bars = base.mark_bar(size=20, cornerRadiusEnd=4).encode(
        x=alt.X("pct:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
        color=alt.condition("datum.muted", alt.value(C.muted), alt.value(C.blue)),
        tooltip=[alt.Tooltip("label:N", title=""), alt.Tooltip("note:N", title=""), alt.Tooltip("range:N", title="")],
    )
    rule = base.mark_rule(strokeWidth=2, color=C.rule).encode(x="lo:Q", x2="hi:Q")
    text = base.mark_text(align="left", dx=6, fontSize=13, color=C.ink).encode(x="hi:Q", text="note:N")
    st.altair_chart(finish(bars + rule + text, 280), width="stretch")
    st.caption("The thin line is the likely range. Lighter bars have too few comments to rely on.")
    st.markdown("AC servicing is naturally seasonal, so part of the AC gap may not reflect dissatisfaction.")

    # The company figure sits next to the headline number so the two are read together.
    with st.container(border=True):
        k1, k2 = st.columns(2)
        k1.metric(
            "Say they won't return (all core services)",
            pct(allc["wont_share"]),
            f"{allc['with_signal']} comments that say what they'll do",
            delta_color="off",
        )
        if retained:
            k2.metric(
                "Of Urban Company's transaction value comes from returning customers",
                retained["value"].split("|")[-1].strip().split()[-1],
                f"{retained['period']} shareholder letter, page {retained['page']}",
                delta_color="off",
            )
        st.caption(
            "Both can be true. People who write online lean negative, and the business still earns most of its value from customers who return."
        )
    st.markdown(
        "**What this shows.** AC and repairs have the most people saying they won't return. "
        "**Pest control can't be compared:** almost all of it comes from Reddit, which is milder everywhere."
    )
    st.markdown("**Keep in mind.** This is what people say they'll do, not what they did.")
    st.caption(count_note)
    with st.expander("See the numbers"):
        numbers = pd.DataFrame(data.rebooking_table(scoped, include_proxies=proxies))
        numbers["coverage"] = (numbers["coverage"] * 100).round(0).astype(int)  # whole-number percentages
        st.dataframe(
            numbers[["label", "rows", "with_signal", "lapse", "repeat", "coverage"]].rename(
                columns={"label": "Service", "rows": "Comments", "with_signal": "Say what they'll do",
                         "lapse": "Won't return", "repeat": "Will return", "coverage": "Share who say"}
            ),
            hide_index=True, width="stretch",
            column_config={"Share who say": st.column_config.NumberColumn(format="%d%%")},
        )
    footer()

# ---------- Read the comments ----------
FILTER_KEYS = ["f_src", "f_cat", "f_intent", "f_topic", "f_role"]
RANDOM_SEED = 42  # fixed, so the same comments show on every visit


def clear_filters() -> None:
    st.session_state["q"] = ""
    st.session_state["f_core"] = False
    for k in FILTER_KEYS:
        st.session_state[k] = []


with tab_read:
    st.markdown("### Read the comments behind every number")
    if "q" not in st.session_state:
        st.session_state["q"] = ""
    ex = ["rebook", "local", "cockroach", "again", "refund"]
    cols = st.columns([1.2] + [1] * len(ex) + [5])  # narrow columns keep the example words close together
    cols[0].caption("Try a word:")
    for col, word in zip(cols[1:-1], ex):
        if col.button(word, key=f"ex_{word}"):
            st.session_state["q"] = word
    query = st.text_input("Search the comments", key="q", placeholder="for example: not booking again")
    f1, f2, f3 = st.columns(3)
    sources = f1.multiselect("Source", [m["source"] for m in mix], format_func=short_source, key="f_src")
    cats = f2.multiselect("Service", list(data.ALL_CATEGORIES), format_func=data.ALL_CATEGORIES.get, key="f_cat")
    intent_names = {"yes": "Will book again", "no": "Won't book again", "unclear": "Doesn't say"}
    intents = f3.multiselect("What they say they'll do", list(intent_names), format_func=intent_names.get, key="f_intent")
    core_only = st.checkbox(
        "Five main services only",
        value=False,
        key="f_core",
        help="Leaves out InstaHelp, Native products and comments that name no service.",
    )
    with st.expander("More filters"):
        theme_names = {t["theme_id"]: t["label"] for t in themes}
        tpick = st.multiselect("Topic found", list(theme_names), format_func=theme_names.get, key="f_topic")
        role_names = {**data.ROLE_LABELS, "untagged": "Not checked (short comments)"}
        rpick = st.multiselect("Who is writing", list(role_names), format_func=role_names.get, key="f_role")

    chips = []
    if core_only:
        chips.append("Five main services only")
    if query.strip():
        chips.append(f'Word: "{query.strip()}"')
    chips += [f"Source: {short_source(s)}" for s in sources]
    chips += [f"Service: {data.ALL_CATEGORIES[c]}" for c in cats]
    chips += [f"Says: {intent_names[i]}" for i in intents]
    chips += [f"Topic: {theme_names[t]}" for t in tpick]
    chips += [f"Writer: {role_names[r]}" for r in rpick]

    found, exact = data.search_ranked(rows, query, sources, cats, tpick, intents, rpick, core_only)
    searching = bool(query.strip())
    if not searching:
        # A fixed-seed random order: a fair mix rather than only the most confident (mostly negative) comments.
        found = sorted(found, key=lambda r: r["record_id"])
        random.Random(RANDOM_SEED).shuffle(found)
    if chips:
        if searching:
            st.markdown(f"Showing the **best matches first** (**{len(found):,}** comments match at least one word)")
        else:
            st.markdown(f"Showing **{len(found):,}** of {len(rows):,} comments")
        s1, s2 = st.columns([6, 1])
        s1.markdown(" ".join(f":blue-badge[{c}]" for c in chips))
        s2.button("Clear all", on_click=clear_filters, key="clear_all")
    else:
        st.markdown(f"Showing **all {len(rows):,}** comments")
    unchecked = len(rows) - roles["tagged"]
    if not searching:
        order_note = (
            "This is a random sample: the comments are in a fixed random order, so the first page is a fair mix and the "
            "same on every visit. "
        )
    elif exact:
        order_note = "Best matches first: comments with more of your words come first, and comments with only some still appear. "
    else:
        order_note = "Closest matches: no comment contains every word, so these match as many of your words as possible. "
    st.caption(
        order_note +
        f"“Writer not checked” means we didn't work out who wrote the comment. We checked {roles['tagged']:,}; "
        f"the other {unchecked:,} are short comments (under 60 characters)."
    )
    pages = max(1, -(-len(found) // PAGE_SIZE))
    page = st.number_input("Page", min_value=1, max_value=pages, value=1, step=1) if pages > 1 else 1
    for r in found[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]:
        with st.container(border=True):
            st.write(clip(r.get("verbatim") or "", 700))
            said = {"yes": "will book again", "no": "won't book again", "unclear": "doesn't say what they'll do"}[r["intent_to_rebook"]]
            st.caption(
                f"{short_source(r['source'])} · {data.ALL_CATEGORIES.get(r['category'], r['category'])} · "
                f"{data.ROLE_LABELS.get(r['role'], 'writer not checked')} · {said}"
                + (f" · [open original]({r['url']})" if r.get("url") else "")
            )
    footer()

# ---------- Can we trust this? ----------
with tab_trust:
    st.markdown("### The brief names two biases. Here is how we handle each.")
    with st.container(border=True):
        st.markdown("#### 1. People who had a bad experience write more")
        st.markdown(
            f"App store reviews are **{loud['review_platform_negative_share']:.0%} negative**, against "
            f"**{loud['other_sources_negative_share']:.0%}** on Reddit and YouTube. We don't adjust the counts. "
            "Instead we show where each number comes from and compare services inside one source."
        )
        mdf = pd.DataFrame(mix).assign(Source=lambda d: d["source"].map(short_source))
        mdf["Negative"] = (mdf["negative_share"] * 100).round(0)
        mdf["Label"] = mdf.apply(lambda r: f"{r['Negative']:.0f}% negative  ({r['rows']:,} comments)", axis=1)
        st.altair_chart(bar(mdf, "Source", "Negative", "Label", 150, 100), width="stretch")
    with st.container(border=True):
        st.markdown("#### 2. People who never came back leave no trace")
        st.markdown(
            f"We found only **{ctx.clear_cases}** comments from people who clearly left for a local "
            "provider. That is a **minimum**, not a share of everyone who left. The interviews are how we reach them."
        )
        with st.expander("Read those comments"):
            for e in bias["silent_leaver_proxies"]["examples"][:6]:
                st.markdown(f"> {clip(e['text'], 260)}")
    with st.container(border=True):
        st.markdown("#### 3. Not every comment is from a customer")
        n_t = roles["tagged"]
        rc = roles["counts"]
        st.markdown(
            f"We checked who is writing in {n_t:,} comments. **{rc.get('customer', 0) / n_t:.0%} are customers**, "
            f"{rc.get('bystander', 0) / n_t:.0%} are people just commenting, and under 2% are current or former "
            "Urban Company workers. Taking out everyone who isn't a customer changes no service's result by more than 5 points."
        )

    st.markdown("### What we checked, and what is still to do")
    st.table(
        pd.DataFrame(
            [
                ("Topic names", "Owner rated 133 of 160 sample comments; merged two topics, renamed one", "Done"),
                ("Who is writing", f"{n_t:,} comments labelled; the labelled workers were checked by hand", "Done"),
                ("Indirect signals of rebooking", "Read every one; about 55-60% right, so used as colour only", "Done"),
                (
                    "AI reading accuracy",
                    "Checked by hand on 20 comments: the AI agreed with us on 19 for what the person says they'll do, "
                    "14 for the service, and 11 of 18 for who is writing. It's a small sample, so it shows the kinds of "
                    "mistakes, not an accuracy rate.",
                    "Done",
                ),
                ("Findings against real customers", "5 to 6 interviews test whether these findings hold", "In progress"),
            ],
            columns=["Check", "What we did", "Status"],
        ).set_index("Check")
    )
    reddit_core = sum(r["source"].startswith("Reddit") for r in data.core_rows(rows)) / len(data.core_rows(rows))
    st.markdown("### What this can't tell us")
    st.markdown(
        f"- **Real bookings.** The brief measures a second booking within 90 days. Comments only show what people say; "
        f"just {pct(allc['coverage'])} of our main-service comments say anything about rebooking.\n"
        f"- **Reddit is a large part** ({reddit_core:.0%} of main-service comments), and few Reddit comments name Urban Company.\n"
        "- **Left out on purpose:** Trustpilot and X, whose rules forbid collecting by script. Comments by the same person are not linked.\n"
        "- **Not guessed:** when a comment doesn't name a service, we show it as 'not stated'."
    )

    # How it works, in five steps, with the size of each step.
    st.markdown("### How it works")
    themed = sum(t["rows"] for t in themes if t["theme_id"] != "T00")
    strip = [
        ("1. Collect", f"{counts['records']:,} comments", "App store reviews, YouTube and Reddit. Public only."),
        ("2. Read", f"{counts['llm_extracted']:,} comments", "An AI fills the same form for each comment."),
        ("3. Group", f"{themed:,} comments in {len(themes) - 1} topics", "Similar comments are grouped and named."),
        ("4. Count", f"{counts['core_own_text']:,} main-service comments", "Code, not AI, counts, and shows each number's base."),
        ("5. Check", f"{n_t:,} writers labelled", "Bias checks and 20 hand-checked comments done; interviews next."),
    ]
    for col, (step, size, line) in zip(st.columns(5), strip):
        with col, st.container(border=True):
            st.markdown(f"**{step}**")
            st.markdown(f"##### {size}")
            st.caption(line)
    footer()
