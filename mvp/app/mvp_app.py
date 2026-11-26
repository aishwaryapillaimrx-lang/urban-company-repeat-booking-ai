"""MVP shell (form decided after discovery evidence).

Deliberately does nothing on a customer's behalf: no booking, no messaging,
no account action, no Urban Company scraping.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="UC repeat booking — MVP (coming)", layout="centered")
st.title("Urban Company repeat booking — MVP")
st.info(
    "The MVP form is intentionally deferred until the discovery engine evidence is in. "
    "This service exists so both public URLs are wired on Render from the start."
)
st.subheader("Hard rules baked in")
st.markdown(
    "- Must not book services\n"
    "- Must not message Urban Company or service professionals\n"
    "- Must not take any action on a customer's account\n"
    "- Must not scrape Urban Company\n"
    "- Works only from what the customer provides plus public information"
)
