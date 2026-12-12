"""Need-timing advisor: one page, text in, one card per need. An independent prototype.
It only advises: never books, contacts anyone or touches an account. Logic: `advisor.py`."""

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
    "reactive": "Urgent breakdown",
    "repair": "Repair",
    "unclear": "Needs one detail",
    "one_off": "One-off want",
}

ss = st.session_state
for key, default in (
    ("result", None), ("base_note", ""), ("answers", []), ("question_keys", []), ("pending", None), ("notice", None),
):
    ss.setdefault(key, default)
BUSY = ss["pending"] is not None  # while a call runs, the buttons are switched off so clicks cannot stack up


def nice_date(d: date) -> str:  # "1 Feb 2027", the same format everywhere
    return advisor.format_date(d)


def decision_text(decision: str, when: date | None, need: advisor.Need | None = None) -> str:
    if need is not None and need.type == "occasion" and decision == "skip":
        return "Skip - covered by the services above"  # an occasion is not a service: it never says "now"
    label = DECISION_LABELS[decision][0]
    return f"{label}: {nice_date(when)}" if decision == "nudge_later" and when else label


def request_plan() -> None:
    ss["pending"] = "plan"


def request_update() -> None:
    ss["pending"] = "update"


def show_card(need: advisor.Need, index: int, needs: list[advisor.Need]) -> None:
    label, colour = DECISION_LABELS[need.decision]
    with st.container(border=True):
        # The decision comes first.
        st.markdown(f":{colour}-badge[{decision_text(need.decision, need.nudge_date, need)}]" + ("  :red-badge[Urgent]" if need.urgent else "") + ("  :gray-badge[assumed]" if need.assumed and need.decision != "ask_followup" else ""))
        st.markdown(f"**{need.need}**")
        st.write(need.reason)
        if need.time_note:  # how a relative time word such as "last summer" was read
            st.caption(need.time_note)
        if need.assumed and need.decision != "ask_followup" and need.assumption:
            st.caption(f"Assumed: {need.assumption}")
        if need.occasion and need.occasion_date and need.do_by:
            if need.do_by < need.occasion_date:
                st.markdown(f"Worth doing before **{need.occasion}** ({nice_date(need.occasion_date)}): aim to have it done by **{nice_date(need.do_by)}**.")
            else:
                st.markdown(f"Worth doing before **{need.occasion}** ({nice_date(need.occasion_date)}).")
        if need.type == "occasion":  # the occasion keeps its own card; services linked to it become short questions
            for j, question in enumerate(advisor.occasion_questions(need, needs)):
                st.markdown(f"*{question}*")
                box = f"occ_{index}_{j}"
                st.text_input("Your answer", key=box, max_chars=advisor.MAX_ANSWER_CHARS, label_visibility="collapsed",
                              placeholder="Type your answer here", disabled=BUSY)
                ss["question_keys"].append((box, question))
        if need.can_wait_question:  # asked on the need's own card, because the answer would change its decision
            st.markdown(f"*{need.can_wait_question}*")
            box = f"wait_{index}_{abs(hash(need.can_wait_question)) % 10**8}"
            st.text_input("Your answer", key=box, max_chars=advisor.MAX_ANSWER_CHARS, label_visibility="collapsed",
                          placeholder='For example: "not this week" or "after the guests"', disabled=BUSY)
            ss["question_keys"].append((box, need.can_wait_question))
        if need.decision == "ask_followup" and need.followup_question:
            st.markdown(f"*{need.followup_question}*")
            # Every question has somewhere to answer.
            box = f"ans_{index}_{abs(hash(need.followup_question)) % 10**8}"
            st.text_input(
                "Your answer", key=box, max_chars=advisor.MAX_ANSWER_CHARS, label_visibility="collapsed",
                placeholder="Type your answer here", disabled=BUSY,
            )
            ss["question_keys"].append((box, need.followup_question))
            if need.assumed and need.assumption:
                when = need.assumed_date
                st.markdown(
                    f":gray-badge[assumed] If you don't answer: **{decision_text(need.assumed_decision, when)}**. {need.assumption}"
                )
        st.caption(f"{TYPE_LABELS[need.type]}  ·  Confidence: {need.confidence}")
        if need.cycle_note:
            st.caption(need.cycle_note)
        if need.window_note:  # only for repeating needs with enough dates
            st.caption(need.window_note)


SUBTITLE = "A concept for Urban Company. An independent prototype, not affiliated with or endorsed by Urban Company."
# Invented notes that only fill the note box. Choosing one makes no model call; the note goes
# through the same 800-character limit, personal-detail removal and daily cap as any typed note when
# "Make my plan" is pressed.
EXAMPLES = (
    ("Sample note: English", "Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping."),
    ("Sample note: Hinglish", "Bathroom ki cleaning pichle mahine karwayi thi. Mehmaan agle hafte aa rahe hain aur geyser se awaaz aa rahi hai."),
    ("Sample note: Hindi", "सोफे की सफाई अक्टूबर में हुई थी, अगले हफ्ते मेहमान आ रहे हैं।"),
    ("Sample note: unclear", "I think the water purifier needs looking at, not sure when it was last done."),
)


def use_example(text: str) -> None:
    ss["note_box"] = text[: advisor.MAX_INPUT_CHARS]


st.title("Home-service timing advisor")
st.caption(SUBTITLE)
st.markdown(
    "Type what home services you've had and what's coming up. For each one, I'll say whether a reminder would "
    "help, and when. **I only advise: I never book anything and never contact anyone.**"
)

st.caption("Not sure what to type? Tap a sample note to fill the box. Nothing is sent until you press Make my plan.")
for column, (label, text) in zip(st.columns(4), EXAMPLES):
    column.button(label, key=f"example_{label}", on_click=use_example, args=(text,), disabled=BUSY, use_container_width=True)

note = st.text_area(
    "Your note",
    key="note_box",
    max_chars=advisor.MAX_INPUT_CHARS,
    height=140,
    placeholder="For example: sofa deep clean in September, AC serviced last summer, guests in two weeks",
    help=f"Up to {advisor.MAX_INPUT_CHARS} characters. English, Hindi or Hinglish is fine.",
)
st.caption("Please don't type phone numbers, emails or addresses. If you do, they're removed before the AI sees the note, and the note itself is never stored.")
st.button("Make my plan", type="primary", on_click=request_plan, disabled=BUSY)

result = ss["result"]
ss["question_keys"] = []
notice, ss["notice"] = ss["notice"], None
if notice:
    {"warning": st.warning, "success": st.success}[notice[0]](notice[1])
if result is not None:
    if result.status != "ok":
        st.warning(result.message)
    else:
        if result.removed_personal_details:
            st.info("Some personal details were removed from your note before it was read.")
        st.markdown(f"### Your plan ({len(result.needs)} {'need' if len(result.needs) == 1 else 'needs'} found)")
        for occasion, when, items in advisor.occasion_groups(result.needs):
            parts = ", ".join(
                f"{n.need} (by {nice_date(n.do_by)})" if n.do_by and n.do_by < when else n.need for n in items
            )
            st.markdown(f"**Before {occasion} ({nice_date(when)}):** {parts}")
        for i, need in enumerate(result.needs):
            show_card(need, i, result.needs)
        if ss["question_keys"]:
            st.button("Update my plan", on_click=request_update, disabled=BUSY)
        st.caption("This is the AI's judgement, not a fact. Check it against what you know about your home.")

# The call itself runs last, after the page is drawn with everything switched off, then the page is
# redrawn.
if BUSY:
    kind, ss["pending"] = ss["pending"], None
    if kind == "plan":
        ss["answers"], ss["base_note"] = [], note
        with st.spinner("Reading your note…"):
            ss["result"] = advisor.make_plan(note)
    else:
        given = {q: ss.get(k, "").strip() for k, q in ss["question_keys"] if ss.get(k, "").strip()}
        if not given:
            ss["notice"] = ("warning", "Type an answer in at least one box first.")
        else:
            merged = dict(ss["answers"])
            merged.update(given)
            answers = list(merged.items())[-advisor.MAX_ANSWERS:]
            with st.spinner("Updating your plan…"):
                updated = advisor.make_plan(ss["base_note"], answers=answers)
            if updated.status == "ok":
                ss["answers"], ss["result"] = answers, updated
                ss["notice"] = ("success", "Updated using your answers.")
            else:  # keep the plan that is already on the page, and say plainly that the update did not happen
                ss["notice"] = ("warning", updated.message if updated.status in ("limit", "no_key", "busy", "timeout", "quota") else advisor.UPDATE_FAILED)
    st.rerun()
