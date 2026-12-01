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
| 5 | What 3,400 public voices say about rebooking — and what they cannot say | **Partial** (see Findings §3) |
| 6 | Bias handling: loud complainers and silent leavers | **Partial** (flags exist; silent-leaver evidence thin) |
| 7 | Primary research validated / challenged the engine | Not started (5–6 interviews needed) |
| 8 | Problem definition + target segment + root cause | Not started |
| 9 | MVP + user test results | Not started |
| 10 | Success metrics, guardrails, risks | Not started |

---

## 1. Data gathered (for the Evidence Log and slide 4/5)

Curated seed: **3,413 unique public items**, collected 2026-11-26/27 (Reddit threads saved 2026-11-27). Source: `discovery_engine/data/seed/real/collected.jsonl`. Authors hashed; nothing personal in the repo. Details and permission notes: `discovery_engine/data/sources_manifest.md`.

| Source | Rows | How collected | Notes |
|---|---|---|---|
| Google Play (India, English) | 1,293 | `google-play-scraper` | Unofficial scraper, ToS risk accepted |
| App Store (India) | 513 | 50 RSS (`mosthelpful`) + 463 from owner-captured newest-500 feed | RSS `mostrecent` was empty; ratings are inconsistent with text in places |
| YouTube comments | 584 | Data API v3, 15 on-topic videos, top-level comments | Noisy, Hinglish-heavy; 2 videos supply 200 comments (one is about the water-purifier product) |
| Shareholder letters (5) + earnings calls (5) | 10 PDFs, 310 pages | Public filings, Q2 FY26–Q2 FY27 | Company claims — kept **separate** from customer voice |
| Reddit | 1,023 (posts + comments from 36 threads, two batches) | Threads found via SerpApi (URLs only); owner saved each thread's `.json` from their own browser; parsed offline | No API, no automated fetching. 10 India city subs. About 20% of rows name Urban Company; second batch targeted thin categories (pest control, salon/massage, plumber/electrician, plans) and new cities. Coverage is uneven: pest control 143 rows, salon/beauty 56, plumber/electrician 36, subscriptions/AMC only 10; Kolkata 17, Pune 15, Ahmedabad 5. A few big threads dominate row counts (largest 155 rows) |
| Trustpilot | 0 | — | Excluded (WAF block + terms); a stated limitation, since the brief lists it |
| Complaint forums, other public conversations | 0 captured; ~30 candidates (consumercomplaints, mouthshut, voxya, Quora) | SerpApi discovery | Mostly payment/booking-failure complaints. Terms review done 2026-11-27: not collected (ConsumerComplaints grey; Quora/MouthShut unread) — `evidence_log/terms_review.md` |
| X / Twitter | 0 | — | Excluded (robots + login wall) |

All 3,413 rows extracted with `claude-haiku-5-5` (prompt `extract-v3`), 0 heuristic fallbacks.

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

**Rebook intent is rarely stated.** Of 3,413 items: 153 say they will rebook (yes), 283 say they will not (no), the rest are unclear (~87%).

| Source | n | stated yes/no | negative emotion |
|---|---|---|---|
| Play Store | 1,293 | 13% | 47% |
| App Store | 513 | 24% | 58% |
| YouTube | 584 | 6% | 30% |
| Reddit | 1,023 | 11% | 30% |

- **Implication for the deck:** app reviews and comments are written about a job that went wrong or very right. They carry little on *why a satisfied customer did or didn't come back* — which is exactly the brief's hard case ("even when nothing went wrong"). This is evidence that **primary research is necessary**, not just a formality, and it is a finding in its own right.
- App Store reviews are the most informative source for rebooking statements; YouTube the least (also contains partner/provider voices and product-category chatter).
- **Category (fixed 2026-11-27):** the extractor had left it empty for 97% of rows. A rule-based step (`extract/category.py`, original value kept in `category_raw`) now labels 1,917 of 3,413 rows and records the basis: **own text 1,255 (37%)**, thread/video title only 662 (19%), unspecified 1,496 (44%). Unspecified is mostly short generic app reviews ("good service") that name no service, so it cannot be fixed. Category shares use only own-text labels; context-only labels are reported separately because they are weaker (they inherit a thread's topic, e.g. an off-topic reply in a pest-control thread).
- **Themes (re-run 2026-11-28, e5-large embeddings, k=10; full reasoning in `docs/decision_log.md`):** 10 topical clusters (9 after the owner's review merged two) over the 2,130 rows of 60+ characters, plus one bucket (T00) for 1,283 short generic comments that otherwise swamp the topics. k=10 chosen from a sweep for best seed stability (0.79) with no cluster over 15%. Labels are LLM-written (one call over all clusters, distinct names enforced). **Only four themes are customer-experience evidence after review** (cancelled bookings and bot-only support [T01+T10 merged]; no-show professionals; praise; worst-service/no customer care). They still contain some InstaHelp rows, and some worker/ex-employee comments sit in the discussion themes. The other five are discussion: YouTube chatter, Reddit replies/affiliate links, maid-labour debate (InstaHelp, excluded from core), cockroach advice, and Native purifier buyer questions. Embeddings group partly by source, so do not quote those as 'what customers complain about'. Limitation line for the slide: themes cover the 62% of comments long enough to cluster; the other 38% are counted in every statistic but not given a theme. Use clusters for exploration and the code-based counts for any number on a slide.
- **Category contrasts that survive a source check** (own-text labels; AC and repairs rank worst within *every* source, not just overall). Negative emotion: AC/appliance Play 79% / App Store 86% / Reddit 38%; repairs/handyman 74% / 78% / 51%; cleaning 47% / 60% / 24%; salon 50% / 76% / 24%. Overall "will not rebook": AC 22%, repairs 19%, salon 14%, cleaning 9%. **Do not compare pest control with the others:** 94% of its rows are Reddit (people asking whether to hire), and Native is 64% YouTube. InstaHelp/maid rows (247) are outside the brief's core metric and are flagged `in_core_scope=false`.
- **Reddit adds what app stores lack — the local-vs-platform decision — but needs care:** the largest threads are about hiring maids (128 rows) and pest control (155 rows) with Pronto/Urban Company vs local help. Daily house-help is InstaHelp territory, which the brief **excludes** from the core metric, so those rows illustrate switching behaviour but must not be counted toward the core-category rebook story. Only ~16% of Reddit rows explicitly name Urban Company. Stated rebook yes/no is 11% (Play Store 13%). Reddit negative emotion is 30%, close to YouTube and well below the app stores (47-58%).

## 4. Bias handling (slide 6)

- **Loud complainers:** engine reports negative share per source and flags review platforms above a 0.70 threshold. Note the flag **cleared** after adding 463 newer App Store reviews (the earlier 50 "most helpful" were more negative) even though App Store negative emotion is still 58% vs YouTube 30%. Revisit the threshold logic before presenting; "no flag" is not the same as "no skew".
- **Silent leavers:** 17 strict proxy mentions (switching to a local/private provider or competitor) across 3,413 items — a lower bound with unknown error. A looser measure, the extractor's `switching_local` theme tag, shows the pattern clearly by source: **Reddit 10%** of rows (15% in the first batch of 18 threads; lower in the second, which targeted categories), App Store 6%, Play Store 3%, YouTube 1%. Reddit is where people discuss local-vs-platform choices; app stores barely do. The filings note a <1% online-penetration, fragmented market, which suggests most demand is served off-platform. Interviews and Reddit/forum discovery are the way to strengthen this.
- **Company-vs-customer contrast:** ~84% of NTV from retained users (company) alongside 47–58% negative sentiment in reviews. Both can be true because reviews self-select for strong feelings; show them side by side with that caveat.

## 5. AI Evidence Log candidates (rejections / corrections — need 2–3)

Collected as they happen so none are forgotten:

1. **Misattributed source caught by automated check (2026-11-27).** A quote about the market being "unorganized and fragmented" was first filed under the Q3 FY26 call; the verifier found it only in the Q2 FY26 call and rejected it until corrected. Shows why every filing fact is verified against page text.
2. **Excel "manual tagging" was keyword + star-derived (2026-11-26).** The tagged workbook's sentiment is derived from the star rating, so its zero rating/sentiment mismatches were circular; 14 of 256 positive-labelled reviews have clearly negative text (e.g. a booking cancelled without refund, rated 5 stars). The Excel labels were therefore **not imported** as ground truth.
3. **Bias flag silently cleared after adding data (2026-11-27).** The App Store over-representation flag disappeared once more reviews were added; flagged for review rather than accepted as "bias resolved".

4. **HTML-escaped text in Reddit data caught before use (2026-11-27).** Reddit's JSON HTML-escapes text, so 143 of 511 captured rows contained `&gt;`/`&amp;`. Found while sampling extracted rows; loader fixed (`html.unescape`), Reddit rows rebuilt and re-extracted, and confirmed zero escaped entities remain in `extractions.jsonl`.

Golden set (~20 hand-labelled items), agreement rate, and failure list: **not built yet** (Phase 6). Candidate seed: the Excel tags, after hand review.

## 6. Open items that block specific slides

- Human pass on the 10 clusters: check labels against the quoted comments and tag the five discussion clusters before quoting (slide 5).
- Decide how the live app embeds queries: corpus vectors are e5-large (2.1 GB) but Render free tier has 512 MB RAM (see `docs/decision_log.md` D1).
- Category for the 44% unspecified rows cannot be inferred from text; show it as 'not stated', never impute.
- Silent-leaver evidence: hand-capture the shortlisted Reddit threads (slide 6). Trial done; capture not started.
- Golden set + evaluation (slide 4 and Evidence Log).
- Engine UI is a stub; mentors need a publicly testable walkthrough (deliverable 1).
- 5–6 interviews, mix of rebookers/non-rebookers, >1 category, total bookings recorded (slide 7).
- Nothing is committed to git yet.

## 7. SerpApi trial — what it found (for slide 6 and the Evidence Log)

- **Yield:** 49 candidates are Reddit threads in India subs that mention Urban Company. Per query purpose, "silent leaver" and "rebook decision" queries returned on-topic results; "local alternatives" queries mostly did not name Urban Company (5 of 16).
- **Threads that match the brief's questions directly** (hand capture priority): a Mumbai thread asking "People who used Urban Company in the last 6 months: did you book again or not?"; a Chennai thread where the poster stopped using Urban Company because it was "very restrictive and not all jobs can be" booked; a Frugal_Ind thread using Urban Company "once a month to clean all the fans" in preference to local help; Snabbit-vs-Urban Company comparison threads (Mumbai, Delhi, Hyderabad); Gurgaon/Bangalore threads weighing monthly cleaning plans.
- **Limits to state honestly:** titles skew to complaints even in discovery queries, so captured Reddit text will repeat the loud-complainer bias unless threads are chosen for decision/comparison content; Reddit capture is manual (no API), so volume will be tens, not hundreds; some threads are years old.
- **Cost:** 16 of the 250 monthly free searches; 228 remain.

## 8. Respect for platform policy — deck highlight (slide 4, engine; backs slide 6)

**Why it can score:** the brief says "use only sources you are permitted to access" and "do not scrape logged-in Urban Company pages or the app". Evidence a reviewer can open: `evidence_log/source_access_log.md` (re-runnable: `python -m discovery_engine.ingest.verify_sources`; first checked 2026-11-26 19:38 UTC).

**Headline (use this):**
> "Of 10 sources checked, 7 block crawlers. We collected nothing by script from 5 of them, used YouTube's official API for a 6th, and made one small, disclosed exception (Apple RSS, 50 reviews). Every check is logged and re-runnable."

*(The 5 = Reddit, X, Trustpilot, Quora, Facebook. Counts come from `source_access_log.json`; re-count before printing if rows change.)*

**Proof points a reviewer can verify in the repo:**

| Claim | Where to check |
|---|---|
| Reddit, X, Trustpilot, Facebook, Quora: `robots.txt` blocks crawlers; we collected no data by script from any of them | `evidence_log/source_access_log.md` |
| Reddit threads were saved by the owner from their own browser; code only parses saved files and never calls Reddit | `ingest/connectors/reddit_manual.py` (no network imports) |
| YouTube collected through the official Data API under its quota, not by crawling | `ingest/connectors/youtube.py` |
| No calls to Urban Company's site, app or any logged-in page | code search: no `urbancompany.com` request anywhere |
| Rate limits of 2.5-4.5 s between requests on every scraper | `app_store.py`, `play_store.py` |
| Authors hashed with a local salt; no usernames in any committed file; extraction output carries no author field | `ingest/privacy.py`; `extractions.jsonl` |
| API keys read from `.env` (gitignored) and never printed in logs or errors | `youtube.py`, `serp_discovery.py` |
| Search discovery returned URLs only; snippets were never used as evidence | `serp_discovery.py` docstring; `data/discovery/` |
| Synthetic fixture rows are marked and never cited as evidence | `fixture` flag, `fixture_share = 0.0` |

**Scope decision (owner, 2026-11-27):** this is a non-commercial academic project; all collected sources are kept, including the Google Play scraper and the App Store RSS exception. Say it as: *"non-commercial research; residual terms-of-service risk accepted and disclosed; here is what a commercial version would change (section 9)."* Do not say "low risk" or "no risk": non-commercial use reduces practical exposure but does not make a site's terms inapplicable.

**Disclosed exceptions (say these yourself before a reviewer finds them):**
1. **Google Play, 1,293 rows (38% of the data), via an unofficial scraper library.** There is no official API for reading another app's reviews. `robots.txt` allows the app page but disallows a legacy reviews endpoint and is silent on the one the library uses. Terms-of-service risk was accepted and recorded.
2. **App Store RSS, 50 reviews.** `robots.txt` disallows `/*/rss/*`. One slow pass, recorded in `sources_manifest.md`. A further 463 reviews were captured by hand into a spreadsheet.
3. **Early probes.** During source verification, single requests to Trustpilot (HTTP 403) and Reddit (blocked) were made to see what was reachable; we stopped there and collected nothing. Do not claim we never requested those sites.

**Do not claim:** "everything we used was permitted", "we never touched a disallowed site", or "robots.txt compliance means legal compliance" (it is crawler-access evidence for one date; terms of service are separate. Terms were read for ConsumerComplaints only (grey: no scraping clause, but "personal use only"); Quora and MouthShut terms returned HTTP 403 to a script and are unread; see `evidence_log/terms_review.md`).

**Cost to state on the limitations slide:** respecting these policies removed Reddit crawling, X and Trustpilot (named in the brief) from the data, so public volume is smaller and skews to app stores. That trade-off was deliberate.

## 9. What would have to change to commercialize (deck: limitations / next steps)

Today the engine is built for a graduation project. A commercial version would replace grey-area collection with licensed or first-party data and add the controls a company needs. Ordered by how much each item matters.

| Area | Today (this project) | Needed for a commercial product |
|---|---|---|
| **Play Store reviews** (38% of data) | Unofficial scraper library; no official API exists for another app's reviews; ToS risk accepted | Licensed review-data provider with usage rights, or **Urban Company's own review feed via its developer-console access** (first-party) |
| **App Store reviews** | 50 via RSS (robots-disallowed) + 463 saved by hand | Apple's official App Store Connect API for the owner's app, or a licensed provider |
| **Reddit** | Threads saved by hand from the browser; no API | **Reddit's official Data API under a commercial agreement** (commercial use needs approval/licence) |
| **Trustpilot, X** | Excluded | Official business/review API partnership (Trustpilot); paid API tier (X) |
| **YouTube** | Official Data API, small quota | Same API but follow its terms on stored-data refresh/retention; request a quota extension if volume grows |
| **Company filings** | Public PDFs, quoted with page numbers | No change (public disclosures); keep quotes short and attributed |
| **Search discovery** | SerpApi free tier, URLs only | Paid plan; keep URLs-only rule |
| **First-party data (biggest upgrade)** | Public data only, as the brief requires | Inside the company: booking history, support tickets, post-service ratings and NPS. This replaces proxies with the real 90-day rebook behaviour and removes the silent-leaver blind spot |
| **Personal data** | Authors hashed with a local salt; no usernames committed | Treat pseudonymised data as personal data under India's DPDP Act: lawful basis, retention limits, deletion on request, access controls, takedown process for authors who ask |
| **Terms and legal review** | Owner-accepted risk, disclosed | Written legal review of every source's terms; per-source data-use register; remove sources that fail |
| **LLM usage** | Claude via API key in `.env` | Commercial API terms and data-handling review; secrets manager; cost and rate monitoring; model-version pinning and regression tests |
| **Quality** | ~20-item golden set (planned), manual checks | Larger labelled set, ongoing evaluation, drift monitoring, human review queue for low-confidence extractions |
| **Bias handling** | Flags + labelled proxies | Calibrate against first-party outcomes; report uncertainty on every metric |
| **Hosting** | Render free tier (cold starts, ephemeral disk) | Paid hosting with SLA, a real database, access control, audit logs, backups |
| **MVP guardrails** | Advice-only; no booking, messaging or account actions | Same hard rules, plus consent flows, opt-outs and an over-nudging monitor in production |

**One-line version for the slide:** *"To commercialise: swap scraped data for licensed or first-party data (reviews, tickets, bookings), add DPDP-compliant privacy controls, and get a legal review of every source."*

## Changelog

- **2026-11-26** — Seed 1,343 → 1,806 (App Store Excel, 463 net new). Excel tags reviewed and not imported.
- **2026-11-27** — YouTube comments added (584) → 2,390 rows, all extracted with Haiku. Filings ingested: 10 PDFs, 310 pages, 20 verified facts. This file created.
- **2026-11-27** — SerpApi discovery trial: 16 searches (of 244 left on the free plan), 142 unique candidate URLs, 125 mention Urban Company. Reddit 85 (57 in India subs), complaint/forum sites ~30, 17 on login-walled sites (Facebook/Instagram/LinkedIn) and 4 partner-side AmbitionBox pages are unusable. No evidence text is taken from SERP snippets. The 18 shortlisted threads were then saved by hand and ingested (510 rows).
- **2026-11-27** — Source-access check automated (`verify_sources.py`) and logged to `evidence_log/source_access_log.md`; deck callout drafted in §8. Reddit capture switched to owner-saved thread JSON parsed offline (`reddit_manual.py`).
- **2026-11-27** — Owner decision: keep all sources, non-commercial academic scope; added §9 commercialization path and wording guidance in §8.
- **2026-11-27** — 18 shortlisted Reddit threads saved by owner and ingested: 510 rows (HTML-entity bug fixed first) → seed 2,900, all extracted with Haiku. Reddit shows the highest `switching_local` rate (15%).
- **2026-11-27** — Terms review of Quora / MouthShut / ConsumerComplaints: ConsumerComplaints read (grey), Quora and MouthShut 403 to scripts, unread. None collected. Logged in `evidence_log/terms_review.md`.
- **2026-11-27** — Second SerpApi pass (12 targeted searches for thin categories and new cities): 77 new candidates; shortlist_2 of 18 uncaptured Reddit threads built (pest control, salon/massage, plumber/electrician, subscriptions, Pune/Kolkata/Ahmedabad). Two off-topic/rant threads dropped by hand.
- **2026-11-27** — Second Reddit batch (18 targeted threads) saved and ingested: +513 rows → Reddit 1,023, seed 3,413, all extracted with Haiku. Coverage improved for pest control and salon/massage; subscriptions/AMC and new cities remain thin. `category` still set for only 119 rows.
- **2026-11-27** — Category step added (37% of rows labelled from own text, 19% from context, 44% unspecified); embeddings re-built and clusters re-run on all 3,413 rows (18 topical clusters + short-comment bucket, `--k`/`--min-chars` options). AC and repairs rank worst within every source.

- **2026-11-28** — Embeddings changed to `intfloat/multilingual-e5-large` (1,024-dim; clustering stability at k=10 rose 0.745 to 0.794 on the same 2,130 rows); k-sweep re-run and k=10 chosen; clusters re-labelled with a stricter single-call prompt. Decisions and caveats recorded in `docs/decision_log.md`. Open: Render cannot load e5-large for live queries.
