"""Need-timing advisor, stage 1: one page, text in, one card per need.

An independent prototype. It only advises: it never books, never contacts anyone, and never touches an
account. All logic lives in `mvp/logic/advisor.py`.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

# Make `mvp` importable when Streamlit runs this file directly (Render, local).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from mvp.logic import advisor  # noqa: E402

st.set_page_config(page_title="Home-service timing advisor (prototype)", layout="centered")

DECISION_LABELS = {
    "nudge_now": ("Remind you now", "orange"),
    "nudge_later": ("Remind you later", "blue"),
    "skip": ("Nothing to schedule", "gray"),
    "ask_followup": ("One question first", "violet"),
}
TYPE_LABELS = {
    "cycle": "Repeats on a schedule",
    "occasion": "Tied to an occasion",
    "reactive": "Broken or urgent",
}


def nice_date(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def show_card(need: advisor.Need) -> None:
    label, colour = DECISION_LABELS[need.decision]
    with st.container(border=True):
        # The decision comes first.
        headline = label
        if need.decision == "nudge_later" and need.nudge_date:
            headline += f": {nice_date(need.nudge_date)}"
        st.markdown(f":{colour}-badge[{headline}]")
        st.markdown(f"**{need.need}**")
        st.write(need.reason)
        if need.decision == "ask_followup" and need.followup_question:
            st.markdown(f"*{need.followup_question}*")
        st.caption(
            f"{TYPE_LABELS[need.type]}  ·  Confidence: {need.confidence}"
        )
        if need.cycle_note:
            st.caption(need.cycle_note)
        st.caption(need.window_note)


st.title("Home-service timing advisor")
st.caption(advisor.DISCLAIMER)
st.markdown(
    "Type what home services you've had and what's coming up. For each one, I'll say whether a reminder would "
    "help, and when. **I only advise: I never book anything and never contact anyone.**"
)

note = st.text_area(
    "Your note",
    value=advisor.EXAMPLE_NOTE,
    max_chars=advisor.MAX_INPUT_CHARS,
    height=140,
    help=f"Up to {advisor.MAX_INPUT_CHARS} characters. English, Hindi or Hinglish is fine.",
)
st.caption("Please don't type phone numbers, emails or addresses. If you do, they're removed before the AI sees the note, and the note itself is never stored.")

if st.button("Make my plan", type="primary"):
    with st.spinner("Reading your note…"):
        result = advisor.make_plan(note)
    if result.status != "ok":
        st.warning(result.message)
    else:
        if result.removed_personal_details:
            st.info("Some personal details were removed from your note before it was read.")
        st.markdown(f"### Your plan ({len(result.needs)} {'need' if len(result.needs) == 1 else 'needs'} found)")
        for need in result.needs:
            show_card(need)
        st.caption("This is the AI's judgement, not a fact. Check it against what you know about your home.")
