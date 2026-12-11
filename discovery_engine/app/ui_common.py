"""Helpers shared by `engine_app.py` and `retired_tabs.py`; nothing calls Streamlit at import time.
Theme colours are read on every call, because the viewer can switch between light and dark."""
# Colours are not read once at import because the server keeps running while the viewer switches.
# Because nothing runs at import, the module can be imported before `st.set_page_config`.

from __future__ import annotations

import html as _html
from datetime import date
from functools import lru_cache
from types import SimpleNamespace

import altair as alt
import pandas as pd
import streamlit as st

from discovery_engine.app import data

BLUE = "#257de0"  # validated colour-blind-safe pair (dataviz palette slots 1 and 2)
ORANGE = "#f47230"  # low contrast on white, so every mark carries a text label
PAGE_SIZE = 15


# ---------- theme-aware chart colours ----------
def _is_dark() -> bool | None:
    try:
        return st.context.theme.type == "dark"
    except Exception:  # theme not reported yet (first run) or an older Streamlit
        return None


def colors() -> SimpleNamespace:
    """Chart text must be readable on both surfaces. If the theme is unknown, use a mid grey that
    still clears 3:1 on white and 5:1 on near-black."""
    dark = _is_dark()
    return SimpleNamespace(
        ink="#fafafa" if dark else ("#262730" if dark is False else "#8a8f98"),
        rule="#c8cbd0" if dark else "#444444",
        muted="#5b7fa8" if dark else "#9fc4ee",
        blue=BLUE,
        orange=ORANGE,
    )


def finish(chart: alt.Chart | alt.LayerChart, height: int) -> alt.Chart:
    ink = colors().ink
    return (
        chart.properties(height=height)
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor=ink, titleColor=ink, labelFontSize=12, titleFontSize=12)
        .configure_legend(labelColor=ink, titleColor=ink, labelFontSize=12)
    )


# ---------- small helpers ----------
def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def short_source(name: str) -> str:
    return name.replace(" (UC)", "").replace(" (manual capture)", "").replace(" comments", "")


def strength(label: str) -> None:
    color = {"Clear": "green", "Partial": "orange", "Interviews needed": "gray"}[label]
    st.badge(label, color=color)


def show_quotes(items: list[dict]) -> None:
    for r in items:
        st.markdown(f"> {r['snippet']}")
        st.caption(f"{short_source(r['source'])}")


def bar(df: pd.DataFrame, y: str, x: str, note: str, height: int, domain_max: float | None = None):
    c = colors()
    scale = alt.Scale(domain=[0, domain_max]) if domain_max else alt.Scale()
    base = alt.Chart(df).encode(y=alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)))
    bars = base.mark_bar(size=18, cornerRadiusEnd=4, color=c.blue).encode(
        x=alt.X(f"{x}:Q", scale=scale, axis=None),
        tooltip=[alt.Tooltip(f"{y}:N", title=""), alt.Tooltip(f"{note}:N", title="")],
    )
    text = base.mark_text(align="left", dx=6, fontSize=13, color=c.ink).encode(x=f"{x}:Q", text=f"{note}:N")
    return finish(bars + text, height)


def clip(text: str, limit: int) -> str:
    """Cut long text at a word boundary and add an ellipsis, so a visitor can tell it was cut."""
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip() + "…"


def _e(text: str) -> str:
    return _html.escape(text, quote=True)


# ---------- status boxes, chips and tables (HTML) ----------
STATUS = {  # (label, symbol, background, border, border style). Words and symbol repeat the colour.
    "green": ("Well supported", "&#10004;", "rgba(46,160,67,0.18)", "#2ea043", "solid"),
    "amber": ("Partial", "&#9680;", "rgba(242,166,0,0.20)", "#d28e05", "solid"),
    "grey": ("Unknown", "?", "rgba(138,143,152,0.16)", "#8a8f98", "dashed"),
}
TREE_CSS = """<style>
.mt-wrap{display:flex;flex-direction:column;gap:8px}
.mt-top{align-self:center;text-align:center;padding:12px 20px;border:2px solid currentColor;border-radius:10px;font-weight:600}
.mt-top span{font-weight:400;font-size:.85rem;opacity:.8}
.mt-eq{text-align:center;font-size:1.4rem;opacity:.7}
.mt-row{display:flex;gap:6px;align-items:flex-start}
.mt-col{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px}
.mt-op{margin-top:30px;font-size:1.3rem;opacity:.7}
.mt-box{border-radius:10px;padding:10px;min-height:100px}
.mt-title{font-weight:600;font-size:.92rem;line-height:1.25}
.mt-status{margin-top:6px;font-size:.82rem}
.mt-detail{font-size:.78rem;line-height:1.35;opacity:.92}
.mt-under{text-align:center;font-size:.85rem;opacity:.75;margin-top:6px}
.mt-leg{display:inline-block;padding:3px 10px;border-radius:8px;margin-right:10px;font-size:.85rem}
</style>"""
TABLE_CSS = """<style>
.ot-wrap{overflow-x:auto}
table.ot{width:100%;min-width:760px;border-collapse:collapse;table-layout:fixed;font-size:.8rem;line-height:1.35}
.ot th,.ot td{vertical-align:top;padding:8px;border-bottom:1px solid rgba(128,128,128,.3);text-align:left}
.ot th{font-size:.82rem}
.ot td.lab{font-weight:600}
.ot tr.hl td{background:rgba(37,125,224,.10)}
.ot tr.hl td.lab{border-left:4px solid #257de0}
.ot small{opacity:.85}
.chip{display:inline-block;padding:2px 9px;border-radius:8px;font-size:.78rem;font-weight:600;white-space:nowrap}
.ot .chip{white-space:normal}
</style>"""
CHIP_STYLE = {
    "green": "background:rgba(46,160,67,.18);border:2px solid #2ea043",
    "amber": "background:rgba(242,166,0,.20);border:2px solid #d28e05",
    "grey": "background:rgba(138,143,152,.16);border:2px dashed #8a8f98",
    "blue": "background:rgba(37,125,224,.16);border:2px solid #257de0",
    "plain": "border:2px solid rgba(128,128,128,.6)",
}


def chip(text: str, kind: str) -> str:
    return f'<span class="chip" style="{CHIP_STYLE[kind]}">{_e(text)}</span>'


def box_html(b: dict) -> str:
    label, sym, bg, border, style = STATUS[b["status"]]
    status = label + (" (complaint-driven churn only)" if b.get("note") else "")
    return (
        f'<div class="mt-col"><div class="mt-box" style="background:{bg};border:2px {style} {border}">'
        f'<div class="mt-title">{_e(b["title"])}</div><div class="mt-status">{sym} {_e(status)}</div></div>'
        f'<div class="mt-detail"><b>Can the product influence this? {_e(b["influence"])}</b> ({_e(b["influence_note"])}).<br>'
        f"How we'd measure it: {_e(b['measure'])}</div></div>"
    )


def html_table(headers: list[str], body: list[list[str]], widths: list[int], hl_rows: tuple[int, ...] = ()) -> str:
    cols = "".join(f'<col style="width:{w}%">' for w in widths)
    head = "".join(f"<th>{h}</th>" for h in headers)
    trs = []
    for i, cells in enumerate(body):
        tds = f'<td class="lab">{cells[0]}</td>' + "".join(f"<td>{c}</td>" for c in cells[1:])
        trs.append(f'<tr class="{"hl" if i in hl_rows else ""}">{tds}</tr>')
    table = f'<table class="ot"><colgroup>{cols}</colgroup><thead><tr>{head}</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    return f'<div class="ot-wrap">{table}</div>'  # scrolls sideways on a phone instead of squeezing the columns


# ---------- footer ----------
def fmt_dates(first: str | None, last: str | None) -> str:
    if not first:
        return "date not recorded"
    a, b = date.fromisoformat(first), date.fromisoformat(last or first)
    if a == b:
        return f"{a.day} {a:%b %Y}"
    if (a.month, a.year) == (b.month, b.year):
        return f"{a.day}–{b.day} {b:%b %Y}"
    return f"{a.day} {a:%b} – {b.day} {b:%b %Y}"


def footer() -> None:
    info = data.collection_info()
    st.divider()
    st.caption(
        f"Comments collected {fmt_dates(info['first'], info['last'])}  ·  "
        "Checked by hand on 20 comments (details in the evidence log)  ·  Full evidence log: [open the document](https://docs.google.com/document/d/1Hcps3hU6kbLSQFWkMQdUQKlWriYpn0BI8gz-MvT5Xeg/edit?usp=sharing)"
    )


# ---------- values every tab draws on ----------
@lru_cache(maxsize=1)
def shared() -> SimpleNamespace:
    rows = data.load_rows()
    bias = data.load_bias()
    counts = data.pipeline_counts(rows)
    table = {r["key"]: r for r in data.rebooking_table(rows)}
    split = data.core_stated(rows)
    n_leave, n_return = len(split["lapse"]), len(split["repeat"])
    n_main = n_leave + n_return  # five main services, however the service is known
    allc = table["all"]  # all core services, service named in the comment itself
    facts = {f["id"]: f for f in data.load_company_facts()["facts"]}
    return SimpleNamespace(
        rows=rows,
        bias=bias,
        themes=data.theme_table(rows),
        counts=counts,
        table=table,
        mix=data.source_mix(rows),
        roles=data.role_summary(rows),
        stated=counts["with_stated_intent"],
        split=split,
        n_leave=n_leave,
        n_return=n_return,
        n_main=n_main,
        allc=allc,
        by_topic={r["topic"]: r for r in data.returner_vs_leaver(rows)},
        loud=bias["loud_complainer_check"],
        retained=facts.get("retained_share_series_9m_fy26"),
        clear_cases=bias["silent_leaver_proxies"]["count"],
        count_note=(
            f"Why two counts? **{n_main}** = comments on the five main services, whether the person or the thread they posted in "
            f"names the service. **{allc['with_signal']}** = only comments where the person names the service themselves."
        ),
    )
