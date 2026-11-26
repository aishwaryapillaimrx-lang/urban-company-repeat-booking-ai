"""Streamlit engine shell.

Phase 0-4 deliver the build-time pipeline and committed artefacts. This shell
makes the Render service bootable and shows the artefacts that exist; the full
insights/banner/Q&A UI lands in Phase 5.
"""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
PROCESSED = ROOT / "discovery_engine" / "data" / "processed"
THEME_MAP = ROOT / "discovery_engine" / "data" / "clusters" / "theme_map.json"


def load(path: Path):
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


st.set_page_config(page_title="UC Repeat Booking — Discovery Engine", layout="wide")
st.title("Urban Company repeat booking — discovery engine")
st.caption("Phases 0-4 build: committed seed -> extraction -> embeddings/clusters -> quantify/bias.")

insights = load(PROCESSED / "insights.json")
bias = load(PROCESSED / "bias_report.json")
themes = load(THEME_MAP)

if insights is None:
    st.warning("No build artefacts yet. Run: python -m discovery_engine.pipeline all --offline")
else:
    left, middle, right, fourth = st.columns(4)
    left.metric("Records", insights.get("n_records", 0))
    yes = insights.get("intent_to_rebook", {}).get("yes", {}).get("share", 0)
    middle.metric("Rebook intent (yes)", f"{yes:.0%}")
    right.metric("Themes", len(insights.get("themes", {})))
    fourth.metric("Fixture share", f"{insights.get('fixture_share', 0):.0%}")

    if bias and bias.get("negative_source_overrepresentation", {}).get("flag"):
        flagged = ", ".join(bias["negative_source_overrepresentation"]["flagged_sources"])
        st.warning(f"Bias: negative-source overrepresentation flagged ({flagged}). Read theme shares as directional.")

tab_insights, tab_themes, tab_bias = st.tabs(["Insights", "Themes", "Bias"])

with tab_insights:
    if insights:
        st.json(insights)
    else:
        st.info("Run the pipeline to generate insights.json.")

with tab_themes:
    if themes:
        st.json(themes)
    else:
        st.info("Run the pipeline to generate theme_map.json.")

with tab_bias:
    if bias:
        st.json(bias)
    else:
        st.info("Run the pipeline to generate bias_report.json.")
