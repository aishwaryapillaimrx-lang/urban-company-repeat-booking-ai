# Deck working notes — Urban Company repeat booking

> Running findings log for deck preparation. Updated as the build progresses; newest entries at the bottom of the changelog. **Not the deck itself.** Every number here is traceable to a file in this repo (path given) or a filing page.
> Last updated: 2026-11-27.

## Deck rules (from `problem_statement.md` §6)

- **10 slides max**, including the title slide. **No fellow name anywhere** (also keep it out of every linked artefact).
- Each slide **title = the key message**, not a label.
- Colour-blind-safe palette; readable text. **Min font 14 pt** (Slides/PPT).
- Hyperlink supporting artefacts and check that the reader has access. File < 40 MB. File name `NL_UrbanCompany.pdf`.
- Must communicate: metric decomposition, discovery findings, user research, target segment, root cause + problem definition, solution rationale, MVP + user testing, success metrics, risks and limitations.
- Engine needs a **1-slide explanation** in the deck. Bias handling must be visible.

## Proposed slide map (draft — evidence status per slide)

| # | Draft key message (to be rewritten once evidence lands) | Evidence status |
|---|---|---|
| 1 | Title | n/a |
| 2 | Repeat customers drive ~84% of value, yet nobody can say what separates the customers who return from those who don't | **Ready** (filings, verified) |
| 3 | The 90-day rebook metric breaks into [outcomes/behaviours TBD]; only some are influenceable from the customer's side | Not started (Part 2) |
| 4 | Discovery engine: how it gathers, themes, quantifies, and checks itself | Engine built to Phase 4; golden-set + UI pending |
| 5 | What 2,390 public voices say about rebooking — and what they cannot say | **Partial** (see Findings §3) |
| 6 | Bias handling: loud complainers and silent leavers | **Partial** (flags exist; silent-leaver evidence thin) |
| 7 | Primary research validated / challenged the engine | Not started (5–6 interviews needed) |
| 8 | Problem definition + target segment + root cause | Not started |
| 9 | MVP + user test results | Not started |
| 10 | Success metrics, guardrails, risks | Not started |

---

## 1. Data gathered (for the Evidence Log and slide 4/5)

Curated seed: **2,390 unique public items**, collected 2026-11-26/27. Source: `discovery_engine/data/seed/real/collected.jsonl`. Authors hashed; nothing personal in the repo. Details and permission notes: `discovery_engine/data/sources_manifest.md`.

| Source | Rows | How collected | Notes |
|---|---|---|---|
| Google Play (India, English) | 1,293 | `google-play-scraper` | Unofficial scraper, ToS risk accepted |
| App Store (India) | 513 | 50 RSS (`mosthelpful`) + 463 from owner-captured newest-500 feed | RSS `mostrecent` was empty; ratings are inconsistent with text in places |
| YouTube comments | 584 | Data API v3, 15 on-topic videos, top-level comments | Noisy, Hinglish-heavy; 2 videos supply 200 comments (one is about the water-purifier product) |
| Shareholder letters (5) + earnings calls (5) | 10 PDFs, 310 pages | Public filings, Q2 FY26–Q2 FY27 | Company claims — kept **separate** from customer voice |
| Reddit | 0 | — | No API credentials obtained; web access blocked |
| Trustpilot | 0 | — | Excluded (WAF block + terms); a stated limitation, since the brief lists it |
| Complaint forums, other public conversations | 0 | — | Not yet attempted; SerpApi discovery trial pending |
| X / Twitter | 0 | — | Excluded (robots + login wall) |

All 2,390 rows extracted with `claude-haiku-5-5` (prompt `extract-v3`), 0 heuristic fallbacks.

## 2. Company-side evidence (from the filings) — all verified to a page

File: `discovery_engine/data/processed/company_facts.json` (20 facts). Each fact's quote is checked against the cited page automatically (`python -m discovery_engine.ingest.filings facts`); anything unverifiable is dropped.

**Repeat share of value (supports slide 2).** India Consumer Services ex-InstaHelp, "share of retained users in NTV":

| FY22 | FY23 | FY24 | FY25 | 9M FY26 |
|---|---|---|---|---|
| 72.1% | 76.5% | 79.9% | 82.0% | 84.2% |

- Source: Q3 FY26 letter p.17. H1 FY26 endpoint is 84.9% (Q2 FY26 letter p.17); the Q4 FY26 call says "83% of NTV now comes from retained users" (p.2). Quote whichever period you cite; do not mix.

**Cohort NTV retention (Q2 FY27 letter p.5).** Each cohort's later-year NTV as % of its acquisition-year (Y0 = 100%) NTV:

| Cohort (TTM to Sep) | Y1 | Y2 | Y3 |
|---|---|---|---|
| Sep'19 | 67.8% | 75.2% | 91.2% |
| Sep'21 | 80.7% | 72.1% | 74.7% |
| Sep'22 | 72.8% | 69.7% | 71.2% |
| Sep'23 | 75.2% | 71.6% | 80.0% |
| Sep'24 | 78.3% | 79.9% | — |
| Sep'25 | 88.7% | — | — |

- Reading: a cohort typically spends ~70–90% in year 2 of what it spent in year 1, then partly recovers. The newest cohort (Sep'25, 88.7%) is the strongest recent first-year figure shown; management reads this as growth being "structural".
- Other verified facts: InstaHelp monthly user retention 30–33% with ~2.5 orders/month for retained users (Q4 FY26 letter p.13); annual transacting users "almost 10 million" (Q2 FY27 call p.2); market "unorganized and fragmented, with less than 1% online penetration" (Q2 FY26 call p.3); TTM penetration in largest categories in the top 8 cities "below 10%" (Q2 FY27 letter p.6).

**What the filings do NOT give us (important for slides 3 and 5):**
1. **No customer-level 90-day rebook rate.** The brief's metric is the share of anchor customers who rebook within 90 days. Company figures are NTV-weighted (dominated by heavy repeat users) and annual. They cannot tell us what fraction of new users ever return.
2. **"Retained user" is not defined** in the passages found. Check the definition before quoting it as "repeat customers".
3. **Essentially nothing on switching to local providers.** Only a general statement that the market is unorganised. The silent-leaver pool is not measured by the company.
4. **Company claims, not ground truth.** Label as such on any slide.
5. Minor inconsistency to be careful with: 83% (full-year FY26, call) vs 84.2% (9M FY26, letter).

## 3. Discovery-engine findings so far (customer voice)

Source: `discovery_engine/data/processed/extractions.jsonl`, `insights.json`, `bias_report.json`.

**Rebook intent is rarely stated.** Of 2,390 items: 84 say they will rebook (yes), 239 say they will not (no), the rest are unclear (~86%).

| Source | n | stated yes/no | negative emotion |
|---|---|---|---|
| Play Store | 1,293 | 13% | 47% |
| App Store | 513 | 24% | 58% |
| YouTube | 584 | 6% | 30% |

- **Implication for the deck:** app reviews and comments are written about a job that went wrong or very right. They carry little on *why a satisfied customer did or didn't come back* — which is exactly the brief's hard case ("even when nothing went wrong"). This is evidence that **primary research is necessary**, not just a formality, and it is a finding in its own right.
- App Store reviews are the most informative source for rebooking statements; YouTube the least (also contains partner/provider voices and product-category chatter).
- Category is missing for ~96% of rows (`category=None` for 2,300 of 2,390) — a known extraction weakness; fix before showing per-category cuts.
- Theme/cluster results are **stale**: embeddings and clusters were built on the first 1,343 rows and have not been re-run on the 2,390.

## 4. Bias handling (slide 6)

- **Loud complainers:** engine reports negative share per source and flags review platforms above a 0.70 threshold. Note the flag **cleared** after adding 463 newer App Store reviews (the earlier 50 "most helpful" were more negative) even though App Store negative emotion is still 58% vs YouTube 30%. Revisit the threshold logic before presenting; "no flag" is not the same as "no skew".
- **Silent leavers:** 12 proxy mentions (switching to a local/private provider or competitor) across 2,390 items — a lower bound with unknown error. The filings note a <1% online-penetration, fragmented market, which suggests most demand is served off-platform. Interviews and Reddit/forum discovery are the way to strengthen this.
- **Company-vs-customer contrast:** ~84% of NTV from retained users (company) alongside 47–58% negative sentiment in reviews. Both can be true because reviews self-select for strong feelings; show them side by side with that caveat.

## 5. AI Evidence Log candidates (rejections / corrections — need 2–3)

Collected as they happen so none are forgotten:

1. **Misattributed source caught by automated check (2026-11-27).** A quote about the market being "unorganized and fragmented" was first filed under the Q3 FY26 call; the verifier found it only in the Q2 FY26 call and rejected it until corrected. Shows why every filing fact is verified against page text.
2. **Excel "manual tagging" was keyword + star-derived (2026-11-26).** The tagged workbook's sentiment is derived from the star rating, so its zero rating/sentiment mismatches were circular; 14 of 256 positive-labelled reviews have clearly negative text (e.g. a booking cancelled without refund, rated 5 stars). The Excel labels were therefore **not imported** as ground truth.
3. **Bias flag silently cleared after adding data (2026-11-27).** The App Store over-representation flag disappeared once more reviews were added; flagged for review rather than accepted as "bias resolved".

Golden set (~20 hand-labelled items), agreement rate, and failure list: **not built yet** (Phase 6). Candidate seed: the Excel tags, after hand review.

## 6. Open items that block specific slides

- Re-run embeddings + clusters on all 2,390 rows (slide 5).
- Fix category extraction (slide 5 per-category cuts).
- Silent-leaver evidence: SerpApi discovery trial → manual capture of Reddit/forum threads (slide 6).
- Golden set + evaluation (slide 4 and Evidence Log).
- Engine UI is a stub; mentors need a publicly testable walkthrough (deliverable 1).
- 5–6 interviews, mix of rebookers/non-rebookers, >1 category, total bookings recorded (slide 7).
- Nothing is committed to git yet.

## Changelog

- **2026-11-26** — Seed 1,343 → 1,806 (App Store Excel, 463 net new). Excel tags reviewed and not imported.
- **2026-11-27** — YouTube comments added (584) → 2,390 rows, all extracted with Haiku. Filings ingested: 10 PDFs, 310 pages, 20 verified facts. This file created.
