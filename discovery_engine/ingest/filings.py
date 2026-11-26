"""Company filings: shareholder letters + earnings-call transcripts (source_type `nse_filing`).

Two build-time steps, both offline:

    python -m discovery_engine.ingest.filings pages   # PDFs -> page-numbered text
    python -m discovery_engine.ingest.filings facts   # curated facts -> verified company_facts.json

Company statements are **company claims**, not customer voice. They are stored as
structured facts (metric, value, period, quote, document, page), never as review-style
rows, and never mixed into review theme counts. Every fact must quote the filing
verbatim: the `facts` step locates the quote in the page text and drops (and reports)
anything it cannot find, so a misread number cannot reach the app.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from discovery_engine.config import DATA_DIR, REPO_ROOT

DOCS_DIR = REPO_ROOT / "docs"
FILINGS_DIR = DATA_DIR / "seed" / "filings"
PAGES_PATH = FILINGS_DIR / "pages.jsonl"
FACTS_PATH = DATA_DIR / "processed" / "company_facts.json"

# file name -> (doc_id, kind, period). Periods are Urban Company fiscal quarters.
REGISTRY: dict[str, tuple[str, str, str]] = {
    "shareholders_letters_and_results_Q2_FY26.pdf": ("letter_q2_fy26", "shareholder_letter", "Q2 FY26"),
    "Urban+Company+Shareholders'+Letter+and+Results+Q3+FY26.pdf": ("letter_q3_fy26", "shareholder_letter", "Q3 FY26"),
    "Urban_Company_Shareholders'_Letter_and_Results_Q4_FY26.pdf": ("letter_q4_fy26", "shareholder_letter", "Q4 FY26"),
    "Urban_Company_Shareholders'_Letter_and_Results_Q1_FY27.pdf": ("letter_q1_fy27", "shareholder_letter", "Q1 FY27"),
    "Urban_Company_Shareholders'_Letter_and_Results_Q2_FY27.pdf": ("letter_q2_fy27", "shareholder_letter", "Q2 FY27"),
    "Urban Company_Earnings call transcript_Q2 FY26.pdf": ("call_q2_fy26", "earnings_call", "Q2 FY26"),
    "UC_Earnings_call_Transcript_31012026.pdf": ("call_q3_fy26", "earnings_call", "Q3 FY26"),
    "Urban_Company_Earnings_Call_Transcript_Q4_FY26.pdf": ("call_q4_fy26", "earnings_call", "Q4 FY26"),
    "Q1_FY27_Earnings_Conference_Call_Transcript.pdf": ("call_q1_fy27", "earnings_call", "Q1 FY27"),
    "Q2 FY27 Earnings Conference Call Transcript.pdf": ("call_q2_fy27", "earnings_call", "Q2 FY27"),
}

# --------------------------------------------------------------------------- facts
# Curated from a manual read of the filings. `quote` must appear verbatim (whitespace
# and apostrophe-insensitive) in the page text; `doc` narrows the search.
FACT_SPECS: list[dict] = [
    {
        "id": "retained_share_series_9m_fy26",
        "topic": "repeat_share",
        "metric": "Share of retained users in NTV (India Consumer Services ex-InstaHelp)",
        "value": "FY22 72.1% | FY23 76.5% | FY24 79.9% | FY25 82.0% | 9M FY26 84.2%",
        "doc": "letter_q3_fy26",
        "quote": "Share of retained users in NTV 72.1% 76.5% 79.9% 82.0% 84.2%",
        "caveat": "NTV-weighted: dominated by heavy repeat users; does not give the share of new users who ever rebook. 'Retained user' is not defined in the passage.",
    },
    {
        "id": "retained_share_h1_fy26",
        "topic": "repeat_share",
        "metric": "Share of retained users in NTV (same series, H1 FY26 endpoint)",
        "value": "H1 FY26 84.9%",
        "doc": "letter_q2_fy26",
        "quote": "Share of retained users in the NTV 72.1% 76.5% 79.9% 82.0% 84.9%",
        "caveat": "Endpoint differs from the 84.2% 9M FY26 figure: the share moves by period.",
    },
    {
        "id": "retained_share_fy26_call",
        "topic": "repeat_share",
        "metric": "Share of NTV from retained users (full-year FY26, call)",
        "value": "83%",
        "doc": "call_q4_fy26",
        "quote": "83% of NTV now comes from retained users, a number that has only moved in one direction",
        "caveat": "Management claim. Full-year 83% vs 84.2% for 9M FY26 in the letter.",
    },
    {
        "id": "retained_share_fy26_letter",
        "topic": "repeat_share",
        "metric": "Share of NTV from retained users (FY26 vs FY22, letter)",
        "value": "83% in FY26, up from 72% in FY22",
        "doc": "letter_q4_fy26",
        "quote": "In FY26, 83% of NTV came from retained users, up from 72% in FY22",
        "caveat": "Matches the figure the problem brief cites (~84%).",
    },
    {
        "id": "ntv_retention_improved",
        "topic": "cohort_retention",
        "metric": "Service NTV retention trend",
        "value": "improved YoY for the 3rd consecutive year",
        "doc": "letter_q4_fy26",
        "quote": "Service NTV retention improved YoY for the 3rd consecutive year, even as new user acquisition scaled",
        "caveat": "Directional claim; no absolute level given in this sentence.",
    },
    {
        "id": "cohort_y1_sep25",
        "topic": "cohort_retention",
        "metric": "Cohort NTV in year after acquisition, as % of acquisition-year NTV (Sep'25 cohort)",
        "value": "Y1 88.7%",
        "doc": "letter_q2_fy27",
        "quote": "Sep25 100.0% 88.7%",
        "caveat": "NTV-based, not user-based: a cohort's later-year spend as % of its acquisition-year spend (values >100% mean the cohort spends more in aggregate).",
    },
    {
        "id": "cohort_y1_sep24",
        "topic": "cohort_retention",
        "metric": "Same measure, Sep'24 cohort",
        "value": "Y1 78.3% | Y2 79.9%",
        "doc": "letter_q2_fy27",
        "quote": "Sep24 100.0% 78.3% 79.9%",
        "caveat": "Same as above.",
    },
    {
        "id": "cohort_y1_sep23",
        "topic": "cohort_retention",
        "metric": "Same measure, Sep'23 cohort",
        "value": "Y1 75.2% | Y2 71.6% | Y3 80.0%",
        "doc": "letter_q2_fy27",
        "quote": "Sep23 100.0% 75.2% 71.6% 80.0%",
        "caveat": "Same as above.",
    },
    {
        "id": "cohort_y1_sep22",
        "topic": "cohort_retention",
        "metric": "Same measure, Sep'22 cohort",
        "value": "Y1 72.8% | Y2 69.7% | Y3 71.2% | Y4 82.1%",
        "doc": "letter_q2_fy27",
        "quote": "Sep22 100.0% 72.8% 69.7% 71.2% 82.1%",
        "caveat": "Same as above.",
    },
    {
        "id": "cohort_y1_sep21",
        "topic": "cohort_retention",
        "metric": "Same measure, Sep'21 cohort",
        "value": "Y1 80.7% | Y2 72.1% | Y3 74.7% | Y4 78.4% | Y5 91.4%",
        "doc": "letter_q2_fy27",
        "quote": "Sep21 100.0% 80.7% 72.1% 74.7% 78.4% 91.4%",
        "caveat": "Same as above.",
    },
    {
        "id": "cohort_y1_sep19",
        "topic": "cohort_retention",
        "metric": "Same measure, Sep'19 cohort (weakest first year)",
        "value": "Y1 67.8% | Y2 75.2% | Y3 91.2%",
        "doc": "letter_q2_fy27",
        "quote": "Sep19 100.0% 67.8% 75.2% 91.2%",
        "caveat": "Same as above.",
    },
    {
        "id": "cohort_structural_claim",
        "topic": "cohort_retention",
        "metric": "Management reading of cohort improvement",
        "value": "NTV retention for TTM cohorts indicates growth is structural",
        "doc": "letter_q2_fy27",
        "quote": "the improvement in NTV retention for trailing twelve month cohorts indicates that the growth is structural",
        "caveat": "Company claim.",
    },
    {
        "id": "transacting_users_q2_fy27",
        "topic": "scale",
        "metric": "Annual transacting users (consolidated)",
        "value": "almost 10 million, +34.5% YoY",
        "doc": "call_q2_fy27",
        "quote": "annual transacting users grew 34.5% to reach almost 10 million",
        "caveat": "Consolidated, includes international and Native.",
    },
    {
        "id": "transacting_users_q4_fy26",
        "topic": "scale",
        "metric": "Transacting user base (FY26)",
        "value": "8.4 million, +24% YoY",
        "doc": "call_q4_fy26",
        "quote": "Our transacting user base grew 24% to 8.4 million",
        "caveat": "Consolidated.",
    },
    {
        "id": "instahelp_retention",
        "topic": "instahelp",
        "metric": "InstaHelp monthly user retention and frequency",
        "value": "30-33% monthly retention; retained users ~2.5 orders/month",
        "doc": "letter_q4_fy26",
        "quote": "Monthly user retention is between 30-33%, and retained users place around 2.5 orders per month",
        "caveat": "InstaHelp is excluded from the brief's core metric.",
    },
    {
        "id": "native_renewal",
        "topic": "repeat_share",
        "metric": "Native device customers renewing through UC at first replacement cycle",
        "value": "75%",
        "doc": "call_q4_fy26",
        "quote": "75% of customers whose devices have hit the first replacement cycle are renewing through UC",
        "caveat": "Early cohort, Native devices only; not home-services bookings.",
    },
    {
        "id": "subsidy_repeat_users",
        "topic": "competition",
        "metric": "Where industry discounts are going (management view)",
        "value": "subsidising orders largely of repeat users",
        "doc": "call_q1_fy27",
        "quote": "artificially subsidising orders largely of repeat users",
        "caveat": "Management characterises industry spend, including UC's own. The solution may not use discounts (brief constraint).",
    },
    {
        "id": "market_unorganised",
        "topic": "market",
        "metric": "Market structure",
        "value": "unorganized and fragmented; <1% online penetration",
        "doc": "call_q2_fy26",
        "quote": "The Indian home services market remains unorganized and fragmented, with less than 1% online penetration",
        "caveat": "Implies most demand is served off-platform (local providers) - the silent-leaver pool.",
    },
    {
        "id": "penetration_top8",
        "topic": "market",
        "metric": "TTM penetration in largest categories, top 8 cities",
        "value": "below 10%",
        "doc": "letter_q2_fy27",
        "quote": "TTM penetration in our largest categories in top 8 cities remains below 10%",
        "caveat": "",
    },
    {
        "id": "tier2_repeat_lever",
        "topic": "repeat_share",
        "metric": "Management view on next lever in Tier 2 cities",
        "value": "repeat behaviour via assortment beyond base SKUs",
        "doc": "letter_q2_fy27",
        "quote": "The next lever is repeat behaviour: expanding assortment beyond base service SKUs in these cities",
        "caveat": "Company framing is assortment-led; the brief requires a customer-side solution.",
    },
]


# ------------------------------------------------------------------------- helpers
def _norm(text: str) -> str:
    text = text.lower().replace("’", "").replace("ʼ", "").replace("'", "")
    return re.sub(r"\s+", " ", text).strip()


def extract_pages() -> int:
    try:
        import pypdf
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("pypdf is required (pip install -r requirements-prep.txt)") from exc

    FILINGS_DIR.mkdir(parents=True, exist_ok=True)
    rows = 0
    with PAGES_PATH.open("w", encoding="utf-8") as out:
        for path in sorted(DOCS_DIR.glob("*/*.pdf")):
            if path.name not in REGISTRY:
                print(f"[filings] skipping unregistered file: {path.name}")
                continue
            doc_id, kind, period = REGISTRY[path.name]
            reader = pypdf.PdfReader(str(path))
            for number, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                out.write(
                    json.dumps(
                        {
                            "doc_id": doc_id,
                            "kind": kind,
                            "period": period,
                            "file": path.name,
                            "page": number,
                            "text": text,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                rows += 1
            print(f"[filings] {doc_id}: {len(reader.pages)} pages")
    print(f"[filings] wrote {rows} pages -> {PAGES_PATH}")
    return rows


def _load_pages() -> list[dict]:
    if not PAGES_PATH.exists():
        raise FileNotFoundError(f"{PAGES_PATH} missing; run `filings pages` first")
    # iterate the handle, not str.splitlines(): page text may contain U+2028/form feeds
    with PAGES_PATH.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def build_facts() -> tuple[list[dict], list[str]]:
    pages = _load_pages()
    normalised = [(row, _norm(row["text"])) for row in pages]
    verified: list[dict] = []
    failed: list[str] = []
    for spec in FACT_SPECS:
        needle = _norm(spec["quote"])
        hits = [row for row, text in normalised if row["doc_id"] == spec["doc"] and needle in text]
        if not hits:
            failed.append(f"{spec['id']}: quote not found in {spec['doc']}")
            continue
        page = hits[0]
        verified.append(
            {
                "id": spec["id"],
                "topic": spec["topic"],
                "metric": spec["metric"],
                "value": spec["value"],
                "period": page["period"],
                "doc_id": page["doc_id"],
                "kind": page["kind"],
                "file": page["file"],
                "page": page["page"],
                "quote": spec["quote"],
                "caveat": spec["caveat"],
                "claim_type": "company_claim",
                "source_type": "nse_filing",
            }
        )
    return verified, failed


def write_facts() -> int:
    verified, failed = build_facts()
    FACTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    FACTS_PATH.write_text(
        json.dumps({"n_facts": len(verified), "facts": verified}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[filings] verified={len(verified)} failed={len(failed)} -> {FACTS_PATH}")
    for message in failed:
        print(f"[filings] NOT VERIFIED: {message}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Urban Company filings -> page text and verified facts")
    parser.add_argument("stage", choices=["pages", "facts", "all"])
    args = parser.parse_args(argv)
    code = 0
    if args.stage in ("pages", "all"):
        extract_pages()
    if args.stage in ("facts", "all"):
        code = write_facts()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
