# Decision log

Rule: update this file **before every commit** that changes a model, parameter, threshold or
theme. Each entry says what I chose, what else I considered, the evidence, the cost, and
a deck pointer. Facts are from files in this repo; anything not measured is marked
*(not measured)* or *(for me to confirm)*.

Last updated: 2026-12-12.

| # | Title | Area |
|---|---|---|
| D1 | Embedding model: MiniLM → `intfloat/multilingual-e5-large` | engine |
| D2 | Number of themes: k = 10 (was 18 in the deck, 12 in the earlier sweep) | engine |
| D3 | Themes found (k = 10) and how to use them | engine |
| D4 | Why short comments sit in a separate bucket (T00), and why it does not hurt the analysis | engine |
| D5 | Order of work and what is not yet done | engine |
| D6 | Scope of the core segment: Native products excluded (my decision, 2026-11-29) | research |
| D7 | Definition of a "successful repeat booking" in the evidence (my decision, 2026-11-29: include proxies) | research |
| D8 | Fit of the brief's metric by service type (my observation, 2026-12-01) | research |
| D9 | Who is speaking: respondent-role tagging for T01, T02, T07 (2026-12-01) | engine |
| D10 | Role tagging extended to T03-T06, T08, T09 (2026-12-03) | engine |
| D11 | Provisional target segment: household periodic services (2026-12-03) | research |
| D12 | Discovery-engine dashboard: how it presents the evidence (2026-12-08) | engine |
| D13 | Hand check of the AI's reading on 20 comments (2026-12-10) | engine |
| D14 | Interviews done; D11 test could not be run; problem definition drafted (2026-12-10) | research |
| D15 | Deployment choices for the discovery engine (2026-12-11) | engine |
| D16 | MVP stage 1: need-timing advisor, built text-only (2026-12-11) | MVP |
| D17 | Advisor: making the plan more useful without breaking the rules (2026-12-11) | MVP |
| D18 | Advisor: reminder dates and badges are computed, not taken from the AI (2026-12-11) | MVP |
| D19 | Advisor: time words resolved in code, reasons checked against the badge, occasions kept separate (2026-12-11) | MVP |
| D20 | Deploying the advisor as a second Render service (2026-12-11) | MVP |
| D21 | One-off wants are their own category in the advisor | MVP |
| D22 | Fewer pointless questions, an update that cannot hang silently, and steadier answers | MVP |
| D23 | Telling failures apart: a safe log line, three messages, and one retry | MVP |
| D24 | An evaluation runner, so I can score the advisor on my own scenarios | MVP |
| D25 | Fix: every live model call was failing because of the temperature setting | MVP |
| D26 | Keep the before-fix evaluation results, and make the runner safe to rerun | MVP |
| D27 | Repairs: "Book it soon", and never "already happening" unless the note says so | MVP |
| D28 | A seasonal reminder date must stay inside the service's own cycle range | MVP |
| D29 | Household factors shorten the cycle | MVP |
| D30 | My own stated cycle beats the table | MVP |
| D31 | Occasion cards, and needs the note never named | MVP |
| D32 | The same note gives the same cards, and a new home gets a question | MVP |
| D33 | A need is kept if the note really contains the words it quotes, in any language | MVP |
| D34 | Habits and feelings are not repairs | MVP |
| D35 | Dates with no year, and dates that cannot be right | MVP |
| D36 | Occasion wording from a short label, an undated occasion asks when, and priorities beat a skipped one-off | MVP |
| D37 | One automatic retry when the model's answer is unusable | MVP |
| D38 | An empty but valid answer asks a question; only a real failure retries | MVP |
| D39 | Diagnostics: did the model leave a need out, or did the check drop it? | MVP |
| D40 | Extraction instruction: one entry per need, never merged or skipped | MVP |
| D41 | Occasion words inside a service name, known-date festivals, and vague requests | MVP |
| D42 | The model name is set by an environment variable | MVP |
| D43 | A general planning question is not off topic | MVP |
| D44 | A need the check kept is never lost to a later rule | MVP |
| D45 | Why every call on claude-sonnet-5-5 returned BadRequestError 400 | MVP |
| D46 | An unusable model answer now says why, by class only | MVP |
| D47 | More room for the model's answer | MVP |
| D48 | One retry when the answer was cut off or came back as plain text | MVP |
| D49 | A last-done date the note never gives is unknown, so ask | MVP |
| D50 | A service done recently, inside its cycle, is "later", not "now" for an occasion | MVP |
| D51 | D49 rejected real dates; the list of what counts as a time is wider | MVP |
| D52 | A clearer subtitle and four invented example notes | MVP |
| D54 | The typed note was lost on redraw, so the box starts empty and stays enabled | MVP |
| D53 | Repo cleanup: folders, requirements, docs voice, comments | repo |

---

## D1. Embedding model: MiniLM → `intfloat/multilingual-e5-large`

| | Before | Now |
|---|---|---|
| Model | `paraphrase-multilingual-MiniLM-L12-v2` | `intfloat/multilingual-e5-large` |
| Dimensions | 384 | 1,024 |
| Backend | fastembed (ONNX) | fastembed (ONNX) |
| Model size on disk | ~33 KB cache entry (quantized, small) | **2.1 GB** |
| Rows embedded | 3,413 | 3,413 |
| Time to embed (CPU) | not recorded | 25.8 min |
| Committed vector files | 5 MB `.npy`, 28 MB `.jsonl` | 14 MB `.npy`, 69 MB `.jsonl` |

**Why changed:** my decision to move to a larger multilingual model for the Hindi/Hinglish
and English mix. *(I still need to confirm the exact reason; it was decided in a session that was
killed and is not in the repo.)* e5 models need a `passage: ` / `query: ` prefix; `embed.py`
already adds it.

**Evidence that it helped (limited):** on the same 2,130 clustered rows at k=10, seed
stability (ARI) rose from 0.745 to 0.794. Silhouette fell from 0.0996 to 0.0814, but
silhouette is **not comparable across different embedding spaces**, so I do not read it as
worse. I did **not** run a head-to-head quality check (e.g. hand-judging neighbours).
Say "stability improved"; do **not** say "better themes" without that check.

**Cost / risk to state honestly:**
- **Render runtime conflict (OPEN):** the runtime must embed user queries with the *same*
  model as the corpus. e5-large is 2.1 GB; the Render free tier has 512 MB RAM
  (`docs/engine_build_plan.md` §1). It cannot load there. Options: (a) keep e5-large for the offline
  corpus and pre-embed all queries/golden-set questions offline; (b) go back to MiniLM for
  anything that runs live; (c) use a paid tier. **Not decided.** Until it is, RAG answers
  (Phase 5+) cannot use these vectors live.
- `docs/engine_build_plan.md` §1 still says MiniLM; update it when D1's open point is settled.

**Engineering fixes made while doing it (`embed.py`):** fastembed's default batch of 256
ran out of memory on e5-large (ONNX tried to allocate 2.3 GB); batch size is now 16, with a
progress line every 64 rows. A leftover job from the killed session was also eating ~10 GB
RAM and was stopped.

**Deck pointer:** methodology / slide 5 footnote. One line: "multilingual e5-large embeddings
(1,024-dim), chosen for Hindi/Hinglish coverage; clustering stability 0.79 at k=10."

---

## D2. Number of themes: k = 10 (was 18 in the deck, 12 in the earlier sweep)

Sweep on e5-large vectors, 2,130 substantive rows, 5 seeds (`data/clusters/k_sweep.json`):

| k | Silhouette | Stability (ARI) | Largest cluster | Smallest cluster |
|---|---|---|---|---|
| 8 | 0.087 | 0.77 | 19.4% | 168 |
| **10** | 0.081 | **0.79** | 14.1% | 125 |
| 12 | 0.076 | 0.68 | 12.8% | 120 |
| 14 | 0.075 | 0.72 | 12.1% | 94 |
| 16 | 0.071 | 0.59 | 10.8% | 64 |
| 24 | 0.060 | 0.54 | 5.9% | 52 |
| 32 | 0.057 | 0.49 | 5.8% | 25 |

**Why 10:** highest stability (themes reproduce across random seeds), near-top silhouette, no
cluster over 15%, smallest cluster still 125 rows. k=8 scores slightly higher on silhouette
but has one cluster of 19.4%. k=12 (the pick on the old MiniLM vectors) loses stability on
e5-large (0.68). Higher k keeps splitting the same topics and gets unstable.

**Caveat:** all silhouette scores are low (< 0.09). This is normal for short, noisy review
text; do not present clusters as sharply separated. They are for exploration; every number
on a slide comes from the code-based counts.

**Deck impact:** the deck notes previously said "18 topical clusters"; updated to 10.

---

## D3. Themes found (k = 10) and how to use them

LLM labels (Claude Sonnet 5.5), written in **one call over all clusters** with each cluster's
8 comments nearest its centroid + top tags/categories, distinct names enforced (prompt
`cluster-label-v2`). The earlier per-cluster labelling used the first 6 rows and produced
overlapping or mismatched names.

| Theme | Rows | Label | Main source | Use for customer-experience evidence? |
|---|---|---|---|---|
| T01 | 348 | Cancelled bookings and unhelpful bot-only support (merged T01+T10 after review) | Google Play / App Store | Yes (has InstaHelp rows) |
| T02 | 199 | YouTube chatter: fraud doubts and product pricing | YouTube 70% | Weak (discussion) |
| T03 | 239 | Water purifier/AC buyer questions and warranty | Reddit 38%, YouTube 31% | Partly (Native product, not core) |
| T04 | 262 | Reddit thread replies, links and affiliate recommendations | Reddit 76% | No (chatter) |
| T05 | 275 | No-show professionals (city wording dropped after review) | Mixed | Yes, but impure (see review) |
| T06 | 179 | Praise for polite, punctual, skilled professionals | Google Play 67% | Yes (positive) |
| T07 | 216 | Debate on maid labour, wages and treatment | Reddit 78% | No (InstaHelp, excluded from core metric) |
| T08 | 151 | Cockroach control advice and pest treatment tips | Reddit 99% | No (advice, not UC experience) |
| T09 | 261 | Worst-service reviews: payment taken, no customer care | Google Play 61% | Yes |
| T00 | 1,283 | Short or generic comments (< 60 chars) | rule-based | See D4 |

**Key finding for the deck:** about 40% of the clustered rows (T02, T03, T04, T07, T08) are
forum/video discussion rather than customer experience. Embeddings group by *where text came
from* as well as by topic. The customer-experience evidence is T01, T05, T06, T09 (after the T01+T10 merge).
**Do not quote T02/T04/T07/T08 as "what customers complain about."**

**Human review done (2026-12-01).** I rated 133 of 160 quotes in `evidence_log/theme_review.xlsx`.
Decisions are stored in `data/clusters/theme_review.json` and re-applied by
`cluster/review.py` every time the clustering runs, so a re-run cannot undo them (a decision is
skipped with a warning if the cluster sizes it was made against have changed).
- **Merged T10 into T01** (both about cancellations and the AI/bot support wall): 348 rows, now 9
  themes plus T00. The merged label ("Cancelled bookings and unhelpful bot-only support") is mine;
  I said to merge but did not write the label.
- **T05 relabelled "No-show professionals"** (my note: city mentions do not belong in this theme).
  Rows are not moved: my notes flag about 4 positive reviews and a product complaint among
  the 16 sampled, so the theme is impure. Fit was 6 of 16 sampled quotes.
- **Use-types** (customer experience / discussion / Native / InstaHelp) are proposals from the AI model that I
  did not object to. The 'Final use' column in the workbook is still empty.
- **T04 and T08 confirmed as Discussion / off-topic by me (2026-12-01).** Their quotes were only
  partly rated (4 and 1 of 16), so this rests on my notes ("not related to UC", "doesn't add
  value to my data") and my confirmation, not on a full rating.

**What the review found (use in the deck):**
1. **Core vs edge quality:** the 8 comments closest to a cluster's centre fit its label far better
   than 8 random ones (T01 8 vs 3 of 8, T03 5 vs 2). Fit out of 16 sampled: T06 16, T09 15, T01 11,
   T10 9, T07 8, T03 7, T02 6, T05 6. Say "themes are indicative; exemplars are the cleaner end".
2. **Out-of-scope rows leak into customer-experience themes.** InstaHelp comments sit inside T01 and
   T06. Category-level counts (D6, D7) are unaffected because they filter by category, but any
   theme-level view includes them.
3. **Worker and ex-employee voices are mixed in** (T02 and T07; I flagged about 3 of 16 sampled
   in T02). The extractor has no customer-or-worker flag, so worker comments may be counted as
   customer evidence in the statistics too. A keyword check found only 8 rows, but that check is
   known to miss Hinglish worker comments, so **the true share is unknown**. Tagged for T01, T02 and T07 in D9
   (not yet for the other themes).

---

## D4. Why short comments sit in a separate bucket (T00), and why it does not hurt the analysis

**Rule:** rows with text under 60 characters (`--min-chars 60`, `cluster.py`) go to bucket T00
and are not clustered. Median comment length is 92 characters, so 1,283 of 3,413 rows (38%)
fall under the cut.

**Why:** comments like "excellent service 👏" or "price is high but the work is good" are
nearly identical in embedding space. Left in, they form large sentiment blobs ("good",
"worst") that hide the topic themes.

**Where the short rows come from:** Google Play 49%, YouTube 47%, App Store 32%, Reddit 21%.

**Why it does not distort the analysis:**
1. **Counts do not use clusters.** `quantify/counts.py` computes every figure (barriers, intent,
   category, source splits) from each row's own extracted fields. Short rows are counted in
   full. T00 only changes the *themes view* in the Streamlit app (`engine_app.py` is the only
   reader of `theme_map.json`).
2. **They still carry theme signal:** 65% have a non-"other" theme tag (86% for longer rows).
3. **Limits (state these):**
   - Only 37% of short rows have a known service category (68% for longer rows).
   - Only **2%** state a rebook intent (19% for longer rows). So rebook-intent figures come
     almost entirely from longer comments; short rows add volume, not intent evidence.
   - The themes view covers 62% of rows (2,130 of 3,413).

**Alternatives rejected:** lowering the cutoff to ~30 chars (noisier clusters, more
sentiment blobs) and assigning short rows to the nearest cluster (makes the chart look
complete but gives themes with little basis).

**Deck pointer:** a limitations line: "Themes cover the 62% of comments long enough to
cluster; the other 38% are counted in all statistics but not assigned a theme."

---

## D5. Order of work and what is not yet done

- `insights.json` / `bias_report.json` were **not** re-run for this change; they do not depend
  on clusters (D4), so they stay valid.
- Not yet: human merge/split pass on labels, a decision on the Render/e5-large conflict (D1),
  a head-to-head embedding quality check.

---

## D6. Scope of the core segment: Native products excluded (my decision, 2026-11-29)

**Decision:** the core segment is the five home-service categories: cleaning, AC/appliance,
pest control, repairs/handyman, salon/beauty/wellness. **InstaHelp** and **Native products**
(Urban Company's own water purifiers, smart locks and filter changes) are kept out.

**Where each exclusion comes from (say this precisely in the deck):**
- InstaHelp: excluded by the **brief** (`problem_statement.md`, metric definition).
- Native: excluded by **my scoping choice**, not by the brief. The brief is silent on it.

**Why:** the metric counts a customer who books another *service* within 90 days of an anchor
booking in a core category. Buying or maintaining a purifier or lock is a product purchase,
and its main complaints (warranty, spare parts, filter replacement) are the things the brief
already tells us not to count (redos, warranty claims).

**What it costs:** Native is a visible part of the data (145 rows with a category from the
comment's own words; lowest stated-rebook "yes" at 4%), so I lose some evidence about
Urban Company's product side. Report Native separately as context if useful.

**Deck pointer:** scope slide: "Core = 5 service categories. InstaHelp excluded per the brief;
Native products excluded as a product line, by my choice."

**Open (step 3):** definition of a successful repeat booking when 87% of rows have unclear
intent; and whether the segment axis is service category (proposed default).

---

## D7. Definition of a "successful repeat booking" in the evidence (my decision, 2026-11-29: include proxies)

**The gap:** the brief's metric is behavioural (a customer completes another booking within 90
days of an anchor booking). I only have public text, so I **cannot observe bookings**. Anything
I compute is a *proxy*. Never present it as the metric itself.

**Definition (code: `discovery_engine/quantify/repeat_signal.py`).** Every row gets a signal and a
tier, and tiers are always reported separately:
- **Tier A, explicit:** the extractor's `intent_to_rebook` is `yes` (will use again) or `no`
  (will not / has stopped).
- **Tier B, behavioural proxy (approved by me):** no explicit statement, but the person describes
  what they did.
  - *Repeat:* wording tied to using the service repeatedly ("used it three times", "every month I
    book", "I have called them a lot of times", "regular customer", "2nd/3rd time I booked").
  - *Lapse:* explicit stopping or refusing ("uninstalled", "stopped using", "do not use Urban
    Company", "deleted the app").
- **None:** no usable signal. Never imputed. Star rating and sentiment are **not** used to infer
  intent.

**Headline measure:** *won't-rebook share* = lapse / (repeat + lapse) among rows with a signal,
with a 95% Wilson interval, **always shown beside coverage** (share of rows with any signal).
Secondary: negative-emotion share over all rows (many more rows, but a mood, not an intent).
The headline is quoted on **Tier A alone**; **A + B is the sensitivity check** (below).

**Proxies I tested and dropped (and why):**
| Proxy | Why dropped |
|---|---|
| Long customer tenure (`tenure` = 3-12m / 12m+) as "repeat" | Spot-check: most matches were not about Urban Company tenure (an AC "purchased 8 years ago") or were complaints ("not the first problematic experience"). |
| `switching_local` theme tag as "lapse" | It marks talk about local alternatives, often favourable to UC ("definitely better than random local guys"), not stopping use of the platform. |
| Generic "multiple times" / "1st time" wording | Matched app bugs, DIY product attempts, and first-time users. Rules now require a verb of using/booking/calling before the count. |
| Praise or high star rating as "will rebook" | Sentiment is not intent; would be my guess, not data. |

**Quality of the proxies that remain (measured):** on core rows, Tier B adds only **11 rows**
(10 repeat, 1 lapse) on top of 180 Tier-A rows. Reading every one: about **6 correct, 4 wrong, 1
ambiguous**, so precision is roughly **55-60%**. Wrong ones: "staff always call at the last minute",
"booked 5 times and every time cancelled" (attempts, not completed bookings), and "used the gel many
times" (a product). Treat Tier B as colour, not as measurement.

**Effect on the result (core own-text rows, won't-rebook share, 95% interval):**

| Category | Tier A only | A + B | Coverage |
|---|---|---|---|
| AC / appliance | 75% (61-85), n=44 | 73% (59-84), n=45 | 29% to 30% |
| Repairs / handyman | 74% (55-87), n=27 | 70% (52-83), n=30 | 25% to 28% |
| Cleaning | 49% (35-63), n=47 | 45% (32-59), n=51 | 19% to 20% |
| Salon / beauty / wellness | 49% (33-64), n=35 | 47% (32-63), n=36 | 28% to 29% |
| Pest control | 41% (25-59), n=27 | 38% (23-56), n=29 | 12% to 12% |
| **All core** | 58% (50-65), n=180 | 55% (48-62), n=191 | 21% to 22% |

**Finding for the deck:** adding the proxies moves no category by more than 4 points and changes no
ranking. Coverage goes from 21% to 22%. **The proxies do not rescue the 78% of comments with no
signal; the conclusion rests on Tier A either way.** That robustness is itself worth one line.

**Rules that keep comparisons honest:**
1. Only rows whose category comes from their own words (`category_basis` text/llm), not thread context.
2. Core = the five service categories (D6): 863 rows.
3. Compare categories **within the same source** wherever possible; sources differ a lot in tone.
4. Cells under 15 rows are indicative only; always show intervals.

**Reading the results honestly:**
- AC and repairs are weakest on both measures, and the negative-emotion gap holds **inside each
  source** (app stores: AC 79% / 86% vs cleaning 48% / 60%; repairs 74% / 79%).
- AC is clearly worse than pest control on stated intent (intervals do not overlap). AC vs cleaning
  and salon is suggestive only. Repairs overlaps with most (small base).
- **Correction to an earlier remark:** "pest control looks healthy" is not supported. 95% of its
  rows (220 of 232) are Reddit, and Reddit is mild in *every* category (AC on Reddit: 39% negative).
  Pest control has no app-store evidence here, so it cannot be ranked against the others.
- Reddit is 55% of core rows (478 of 863); only about 16% of Reddit rows name Urban Company, so
  part of this evidence is about the category as much as the platform.

**Deck pointers:**
- Say "stated intent" every time, with coverage beside any intent number.
- One line on robustness: "Adding behavioural proxies changed no category by more than 4 points."
- Headline candidate: "AC/appliance and repairs show the weakest stated rebooking and the most
  negative sentiment, consistently across app stores." Do not rank pest control.
- Limitations: "The brief's metric is behavioural; this is a text-based proxy covering the ~21% of
  comments that state an intent."

**Decision: I do not link comments written by the same person into a customer history.**
The data carries a hashed author ID. I deliberately do not use it to treat two comments by one
author as "booked again within 90 days". Reasons:
- A comment is not a booking. Two posts by the same person in one thread are a conversation, and
  the dates are comment dates, not booking dates.
- It would not find real repeat customers. Of 3,044 distinct authors, 164 appear more than once
  (533 rows): 137 on Reddit, 24 on YouTube, only 3 on Google Play. Repeat customers do not write a
  review for each booking. 156 of the 164 fall inside 90 days only because they sit in the same thread.
- Author IDs are hashed per platform, so the same person on Reddit and Google Play looks like two people.
- The author field is kept for internal traceability only (`ingest/records.py`); following
  individuals through it would go against how I said I handle the data.

So every comment is used as a single piece of evidence. Actual repeat behaviour (total bookings,
booked again within 90 days or not) comes from the 5 to 6 interviews (Part 3), not from public
comments. **Deck pointer:** limitations line: "I do not build per-person histories from public
comments; repeat behaviour is taken from interviews."

---

## D8. Fit of the brief's metric by service type (my observation, 2026-12-01)

**Observation (mine):** the metric counts a *customer* booking again within 90 days. For household
services, a different person in the same household may make the next booking (for example one
person books pest control this month and another books it two months later). If "customer" means
an account, that second booking is not a repeat for the first person, so the metric understates
repeat demand. For personal services such as salon or grooming, the person is the unit and the
metric fits.

**What the brief says and does not say:**
- `problem_statement.md` counts "every customer" once and never defines customer as account, phone
  number or household. I do **not** know how Urban Company counts it internally. Do not claim either way.
- Part 2 of the brief itself asks whether the metric behaves differently by "service category, city
  or household type", so raising this is within the brief.

**Fit by service type (my reading, not a measured result):**

| Service type | Unit that has the need | Fit of a per-customer 90-day metric |
|---|---|---|
| Salon, grooming, massage | The individual | Good |
| Pest control, deep cleaning, AC servicing, repairs/handyman | The household (whoever is home books) | Weak |

**Two further weaknesses of the metric (same reasoning):**
1. **Need cycles do not match a 90-day window.** Annual AC servicing, a pre-summer deep clean or
   half-yearly pest control can be fully satisfied with no booking in 90 days. A missing repeat can
   reflect timing, not dissatisfaction.
2. **"Any category" counts as a repeat.** A pest-control customer who later books a salon service
   counts. This inflates the metric relative to satisfaction with one service and rewards general
   app loyalty.

**Effect on how I read my own results (D7):**
- AC/appliance and repairs came out weakest on stated rebooking. Part of that could be need-cycle
  timing and household booking patterns, not only dissatisfaction. My measure is stated intent,
  not 90-day behaviour, so it is less exposed, but the deck should say so.
- Pest control cannot be ranked from my data anyway (95% Reddit, see D7).

**Implications for the interviews (Part 3):** ask who in the household usually books, whether
anyone else has booked the same service, and how long since the last real need, in addition to
total bookings and whether they rebooked within 90 days. Cover at least one personal service and
one household service so the contrast can be shown.

**Not checked:** whether my comments show household or multiple-booker behaviour. The extractor
has no household field. A keyword pass (family, landlord/tenant, "my wife booked") could test this
if the point needs evidence on a slide.

**Deck pointers:**
- Limitations / insight slide: "The 90-day per-customer metric fits personal services well and
  household services poorly: the need belongs to the home, bookings may come from different
  people, and need cycles are often longer than 90 days."
- Use it to justify why the target segment and the interview mix include both service types.

---

## D9. Who is speaking: respondent-role tagging for T01, T02, T07 (2026-12-01)

**Why:** the extractor has no customer-versus-worker flag, and my theme review found
ex-employee and worker comments inside T02 and T07. Worker complaints (commission, pay) are not
customer evidence about rebooking and could be counted as if they were.

**What was run:** `discovery_engine/extract/respondent_role.py`, Claude Haiku 5.5, 8 comments per
call, on the **763 rows in T01 (348), T02 (199) and T07 (216)**. Output goes to
`data/processed/respondent_roles.jsonl`; `extractions.jsonl` is not modified. Only these three
themes were tagged (my scoping choice, to limit API cost). Cost: two runs of 96 calls each.

**Roles:** customer, worker (current or former UC professional/partner/employee), prospective_worker
(asks to join), prospective_customer (asks about booking, prices, buying), bystander (no own use, no
worker link), unclear.

**Prompt v1 had a flaw, fixed in v2.** It had no role for a would-be customer, so people asking "can
I install the Native M1?" or "what are the charges?" were tagged prospective_worker (about 12 of 26
wrong). Adding `prospective_customer` fixed it: all 14 remaining prospective_worker rows read as real
applicants. Rule kept in the prompt: call someone a worker only if the text itself shows they work or
worked for UC.

**Result (763 rows):** customer 373 (49%), bystander 296 (39%), prospective customer 39, unclear 26,
worker 15 (2%), prospective worker 14 (2%).

| Theme | Customer | Bystander | Worker or applicant |
|---|---|---|---|
| T01 | 84% | 11% | 1% + 1% |
| T02 | 23% | 47% | 12% (10 workers, 14 applicants) |
| T07 | 16% | 76% | 1% |

**Quality (checked by reading every worker and applicant row):**
- Worker precision is high: about 15 of 16 rows read as genuine workers.
- Recall is imperfect: of the 4 rows I flagged as ex-employee comments, the tagger caught the
  2 that say outright "I worked there" / "I am an AC expert at UC" and missed the 2 where worker status
  is only implied (tagged bystander and unclear). Expect under-counting.
- One duplicated comment appears twice in T01 (the "Rs 36 per job" comment); the data has some
  duplicate rows.

**Effect on the analysis:**
- Small. Only **2 of the 29** worker-type rows state a rebooking intent, and only **6** fall in the five
  core categories (none with stated intent). The D7 won't-rebook figures (Tier A) are essentially unaffected.
  Negative-emotion shares are touched by at most a row or two per category.
- **Larger finding:** 39% of rows in these themes are bystanders, and 56 of the 169 core rows inside them
  (33%) are not customer or prospective-customer voices.

**Do bystanders distort the D7 numbers? (checked 2026-12-01)**
- Bystanders state a rebooking intent less often than customers (17% vs 30% of tagged core rows).
  8 bystander rows state an intent.
- Removing every tagged bystander, worker and applicant from the core rows moves the won't-rebook share
  by 5 points or less per category: AC 75% to 77%, repairs 74% to 73%, cleaning 49% to 50%, salon 49% to
  50%, pest control 41% to 36%, all core 58% to 58%. No ranking changes.
- **Limit of that check:** only 169 of the 863 core rows were tagged, and they hold only 40 of the 180
  stated-intent rows. The other themes (T03-T06, T08, T09) are untagged.
- **Where the stated-intent rows sit:** for AC, repairs, cleaning and salon, 96-100% of them are in
  customer-experience themes (mostly app reviews), so bystander contamination is unlikely to be large.
  **For pest control, 23 of 27 (85%) sit in the discussion themes (T08 and T04, Reddit advice threads),
  which are untagged and probably bystander-heavy.** Its 41% rests on weak ground.
- **Conclusion:** the AC / repairs headline in D7 holds up. Pest control must not be ranked or quoted;
  this independently confirms D7's earlier reason (95% Reddit, no app-store evidence). The remaining
  gap is the untagged customer-experience themes, assumed to be mostly customers because they are
  app-store reviews; this was not measured.

**Not done / open:**
- Other themes (T03-T06, T08, T09) and the 1,283 short comments are untagged; short "I want to join"
  comments probably sit in T00.
- The role tags are not yet used in `insights.json`; counts still include every role.

**Deck pointer:** "Public comments include workers, would-be workers and bystanders. I tagged who is
speaking in the three most mixed themes: workers are about 2% there and barely affect the rebooking
numbers; bystanders are the larger share (39%)."


---

## D10. Role tagging extended to T03-T06, T08, T09 (2026-12-03)

**Why:** D9 tagged only T01, T02 and T07 and left the rest open. This finishes the numbered themes so
the claim "I checked who is speaking" covers every theme except the short-comment bucket (T00).

**What was run:** the same script and prompt as D9 (`respondent-role-v2`, Haiku 5.5, 8 per call) on
**1,367 rows** (171 calls). `respondent_role.py` now merges by `record_id` when it writes, because it
used to overwrite the file. `respondent_roles.jsonl` has **2,130 rows** (T01-T09, not T00).

| Theme | Customer | Bystander | Worker or applicant |
|---|---|---|---|
| T03 | 56% | 25% | 0 |
| T04 | 10% | 66% | 1 |
| T05 | 77% | 14% | 3 |
| T06 | 70% | 22% | 1 |
| T08 | 27% | 69% | 0 |
| T09 | 82% | 12% | 1 |

**Findings:**
- **7 worker-type rows in 1,367** (6 workers, 1 applicant asking for a registration-fee refund). None
  states a rebooking intent, so the D7 figures are unchanged. Across all 2,130 rows: 21 workers and
  15 applicants.
- The customer-experience themes (T03, T05, T06, T09) are 56-82% customers. D9 had assumed this for
  the app-review themes without measuring it; it now holds.
- The pest-control discussion themes are bystander-heavy (T04 66%, T08 69%), which supports the D9
  warning that pest control's stated-intent figure must not be ranked or quoted.

**Quality:** only the 7 worker-type rows were read (all plausible). The customer and bystander tags
in the new themes were **not** spot-checked; D9's recall caveat (implied worker status is missed)
applies here too.

**Process note:** a first summary of this run said "3 worker-type rows". That was wrong: the listing
had crashed on a `₹` character halfway through. The correct count is 7.

**Decision: stop here.** D9 showed that removing every non-customer voice moves no category by more
than 5 points, and this run found nothing that changes that. T00 (1,283 short comments) is not tagged
and is not worth the extra calls. Role tags are still not used in `insights.json`.

**Deck pointer:** "I tagged who is speaking across all numbered themes. Workers are under 2% of
rows and none state a rebooking intent; bystanders are the large share in discussion threads."

---

## D11. Provisional target segment: household periodic services (2026-12-03)

**Status: provisional.** I agreed with the approach and the reasoning below. The choice is
confirmed or rejected after the 5 to 6 interviews (Part 3), and Part 4 (problem definition) and the
MVP form are fixed only after that.

**Decision:** segment = households that use **periodic services (AC servicing, deep cleaning)**.
Opportunity hypothesis: **the household does not know when the need will return, or who to call when
it does.** At least one personal service (salon) stays in the interview mix as a contrast (D8).

**How it was chosen (the method was set before looking at which option won):**
- *Gates (all must pass):* (1) there is a customer-side lever, with no discounts, pricing or
  professional-earnings change; (2) the problem is not "bad experience" and holds where nothing went
  wrong; (3) respondents can be found for 5 to 6 interviews across more than one category.
- *Ranking criteria:* headroom, evidence strength, clarity of the mechanism, fit with an MVP that books
  nothing and messages no one.

| Criterion | What it asks | Evidence I have | How solid |
|---|---|---|---|
| Headroom | How many customers could rebook but do not? | Stated won't-rebook shares (D7); need-cycle reasoning (D8) | Weak: bookings cannot be observed, so headroom is inferred |
| Evidence strength | Do the data point the same way, and are the samples usable? | Sample sizes and sources per category (D7) | Good for AC and cleaning; pest control unusable |
| Mechanism clarity | Can I name a root cause that is not "bad service"? | Mostly absent from public data (reminder and timing themes 2.2%) | Interviews must supply it |
| MVP fit | Can an AI tool help without booking or messaging anyone? | Judgement, not data | A first-pass view; challenge it |

**How the reasoning went (kept so the path can be audited):**
1. The first read of the numbers favoured **AC and repairs** (weakest stated rebooking, most negative
   sentiment). That was set aside because the brief rules out a "bad experience" framing and D8 says
   part of the gap could be need-cycle timing.
2. I then asked for a rational method rather than a pick, so the **gates and criteria were
   written down first** and the options scored against them.
3. I asked whether to interview before choosing. Decision: **choose provisionally first**,
   because the brief orders it that way and because "validated or challenged" needs a hypothesis
   written beforehand. The risk is handled by the falsification test below.
4. A draft multiple-choice question put to me was declined; I asked for the method
   instead. The scoring in the table is therefore a first-pass scoring, agreed in principle by me,
   not scored independently.

| Option | Gates | Headroom | Evidence | Mechanism | MVP fit |
|---|---|---|---|---|---|
| Household periodic (AC servicing, deep cleaning) | Pass | Plausible (D8) | Good | Candidate | Strong |
| AC and repairs only | Weak on gate 2 | Strongest numbers | Good | Mostly "bad experience" | Medium |
| Salon | Pass | Low | Thin | Unclear | Medium |
| Cross-category, by behaviour | Pass | Unknown | Hard to evidence | Fits the brief's questions | Medium |

AC and repairs have the weakest stated rebooking (D7: 75% and 74% won't-rebook), but that comes from
complaint-heavy app reviews, and the brief says not to frame the problem as a bad experience. So that
result is **not** used as the reason for the choice.

**Limits of the evidence (state these):**
- **Headroom is inferred, not measured.** I cannot observe bookings (D7). It rests on the need-cycle and
  household-booker reasoning in D8.
- The mechanism ("does not know when or who") is **not found in the public data**: reminder and
  timing themes are only 2.2% of rows and switching to local providers 5.3%. Silent non-rebookers leave
  little trace. The interviews have to supply this.
- MVP fit and mechanism clarity are judgements, not measurements.
- The data cannot tell us how large each category is in Urban Company's customer base.
- Pest control cannot be ranked (D7, D9).

**Falsification test (written before the interviews; thresholds are proposed and I should
confirm them before the first interview):**
- Look only at respondents who used a household periodic service and did **not** rebook within 90
  days. Record whether each one raises timing or "who to call" as a reason **unprompted** or only
  **when probed**. Count the two separately.
- **Supported:** at least half of them, and at least 2 people, give it as a reason. Say how many were
  unprompted.
- **Rejected:** none of them do, or their main reason is service experience or price. Then reconsider
  the segment and the opportunity.
- **Mixed (1 person, or only when probed):** report as weak support and do not lock the segment.
- If fewer than 3 such respondents are found, the test cannot be run. Say so instead of stretching it.
- Also compare against salon non-rebookers: if they cite the same reason, the problem is not specific
  to household services.

**Interview mix (from D8):** include who in the household usually books, whether anyone else booked the
same service, and the time since the last real need. Record total bookings per respondent. Collect no
screenshots, invoices, addresses or phone numbers.

**Deck pointer:** "I chose household periodic services as a provisional segment: need cycles are long,
the household books, and the metric fits them worst. I wrote the test that could prove me wrong
before the interviews."


## D12. Discovery-engine dashboard: how it presents the evidence (2026-12-08)

No data or numbers changed. This records why the dashboard is shaped the way it is.

- **Five tabs:** Summary, Opportunity areas, Compare services, Read the comments, Can we trust this?
  Earlier tabs (metric breakdown, interviews to test, AI evidence log, how it works, answers to the brief)
  were not deleted. They live in `retired_tabs.py` and as snapshots in `docs/deck_material/`.
- **Confidence labels** ("fairly confident" / "we suspect" / "only interviews can answer") replace
  technical terms. Reason: business readers should see how sure I am, not statistical vocabulary.
  Internal words (tier, Wilson, D-numbers, T-numbers) are kept off the surface and a test guards this.
- **Two counts (193 and 180) are both shown and labelled.** 193 = core service, any basis; 180 = the
  comment's own text names the service. Hiding one would look like a mismatch.
- **Funnel steps are different cuts, not strict subsets**, and are labelled that way.
- **Opportunity areas are ordered by evidence, then "nothing went wrong", then comment count. No scores.**
  Reason: a score would imply precision I do not have. The two opportunities that apply when nothing went
  wrong are the least measured, and the tab says so.
- **Local-provider numbers carry a note** explaining the three different counts (AC/repairs mentions, all
  mentions, clear leavers).
- **Read tab shows a fixed-seed random sample (seed 42)**, not "clearest first". Reason: confidence
  ordering favoured clear, mostly negative comments and made the first page unrepresentative. A fixed
  seed keeps it identical on every visit. A "Five main services only" checkbox (off by default) was added.
  Long comments are cut at a word boundary with an ellipsis.
- **Compare table shows whole-number percentages** (display only).
- **Tests:** data tests pin the numbers; app tests check structure, wording and the above behaviour.
- **Comment search is ranked keyword search (BM25), not "every word must match".** Reason: natural phrases
  such as "not booking again" returned almost nothing because no single comment contained every word.
  Now comments matching more of the words rank first, and comments matching only some still appear after
  them. The results line reads "Showing the best matches first (N comments match at least one word)".
  When no comment contains every word, the caption says "Closest matches" so the reader knows it is a
  partial match.
- **Small suffix-stripper for word variants** (refund / refunded / refunds, cancel / cancelled /
  cancellation, booking / booked). Reason: people write the same idea in different forms, and exact-word
  matching split the evidence. It is deliberately tiny (a few suffix rules, no dictionary).
- **Small words are ignored** (the, to, of, my, and similar). A search made only of such words still runs.
- **Why not embeddings:** a keyword search needs no embedding model, so it runs inside Render's 512 MB free
  plan (the e5-large model used for themes is too large to load there). It is plain standard-library
  Python, adds no dependency, and takes about 0.2 seconds on the first search.
- **Unchanged:** filters, data and numbers. The old test that asserted the every-word rule was replaced
  by tests for ranking, the no-exact-match case, word variants and filters.
- **Layout tidy-up (display only):** the page is wider (content capped at 1400px, centred) with less empty
  space at the top and slightly tighter gaps between sections. The Sources tile now shows "4" with the
  caption "public sources, plus company filings", matching the other two tiles. The "Try a word" buttons
  sit closer together. The Opportunity table keeps a minimum width and scrolls sideways on narrow screens
  instead of squeezing its six columns. Checked at 1400px, 1100px and phone width. No data or numbers changed.
- **Footer link:** the footer's "Full evidence log" now links to the shared Google document instead of
  saying "[link coming]". Reason: the dashboard should point readers to the evidence behind the numbers.
  The link text is "open the document" so the footer stays short. No data or numbers changed.

## D13. Hand check of the AI's reading on 20 comments (2026-12-10)

I hand-labelled 20 comments before seeing the AI's labels, so my answers could not be shaped by its
answers. Then I compared the two. The AI agreed with me on 19 of 20 for what the person says they'll do,
on 14 of 20 for the service, and on 11 of 18 for who is writing. With 20 comments this is too small to be
an accuracy rate. It shows the kinds of mistakes the AI makes, not how often it makes them, and the
dashboard says so.

My first pass treated a bad service experience as "will not use again". That goes against the engine's own
definition (D7): a rebooking signal needs the person to say what they will do next, not just that
something went wrong. I corrected my labels to follow D7. Both versions are kept in the workbook
(`evidence_log/golden_set_labels.xlsx`) so the correction can be seen, not hidden.

The AI's two main mistakes: it sometimes named a service from the surrounding thread instead of the
comment itself, and it sometimes credited intent that was about a different provider. Both are reasons to treat service splits and the stated-intent
share as direction, not exact. No existing numbers changed. The "Can we trust this?" tab and the footer
now say the 20-comment check is done.


## D14. Interviews done; D11 test could not be run; problem definition drafted (2026-12-10)

Seven people filled in the two written forms (3 rebookers, 4 non-rebookers; salon, cleaning, pest control and
repairs). The coded answers are in `research/interview_coded_responses.xlsx`. The raw form exports are not
committed (they carry timestamps).

**D11 test: not run.** The rule written before the interviews needed at least 3 household-periodic
non-rebookers (AC or deep cleaning). I have 2 (004 and 007). Counting 006 (pest control, which D11 does not
name) would make 3, and the result would still only be "mixed": 007 raised forgetting unprompted, 004 raised
who-to-call only when asked and gave cost as the reason, 006 raised neither. The hypothesis stays a
hypothesis. I did not stretch the rule to get an answer.

**What the interviews did show.** Six of seven rated the booking 4 or 5, so a bad experience is not the
reason (consistent with D7). Cost or a cheaper local provider came up for three (001, 002, 004). Repairs and
plumbing went to local providers (consistent with the engine's AC and repairs figures). Only one person (007)
said, unprompted, that they forgot to schedule the service. Four of seven booked around an occasion.

**Corrections to the data.** Two forms contradicted themselves and were corrected with the participants: 006
and 002 did not make a second booking. A participant coded "Pri" was recoded 005. 006's interval since the last
booking is unconfirmed. Part 1 of the form asked "how do you decide it is time", so Part 1 answers on timing
are partly probed, not fully unprompted.

**Problem definition.** Drafted in `docs/problem_definition.md`. It is framed as: nobody owns the "time again"
moment for household periodic services. It says plainly that price and local alternatives matter at least as
much, and that the 90-day window undercounts long-cycle services such as AC.

**Not decided yet:** the MVP. Candidate direction is a need-timing advisor (decides whether to nudge, when and
why). It tests the quality of the AI's judgement, not whether people rebook more.

**On the dashboard (2026-12-11):** the third Summary column was renamed from "Only interviews can answer"
to "What 7 interviews added" and now reports the four findings above in plain words, with a line saying
it is a small sample and pointing here. No other numbers changed.

## D15. Deployment choices for the discovery engine (2026-12-11)

**Free tier, no secrets.** The engine runs on Render's free plan (512 MB). At runtime it only reads files
committed under `discovery_engine/data/`. It uses no LLM and no API key, so `render.yaml` sets only
`PYTHON_VERSION`. The old Groq and model variables were left over from the extraction pipeline, which
runs offline and has already written its output to the repo.

**Keyword search at runtime.** The comment search is ranked keyword search (D12), not embeddings. The
embedding model used for the topics is too large to load on 512 MB, and the topics are already computed
and committed. Peak memory in a clean test (fresh install, tracked files only, all five tabs and three
searches) was about 199 MB on Windows with Python 3.14. The real figure on Render (Linux, Python 3.11)
may differ, so check the Render dashboard after the first deploy.

**Separate engine requirements.** `requirements-engine.txt` lists only streamlit, pandas and altair.
`requirements.txt` stays for the rest of the project and still carries the LLM client and embedding
packages, which the engine never loads. Reason: smaller, faster build and no unused packages on the server.

**MVP service removed for now.** The MVP is only a stub, so the `uc-repeat-booking-mvp` block was taken
out of `render.yaml`; a Blueprint now creates only the engine. A comment marks where to re-add it.

**Known limits.** Free services sleep when idle, so the first visit can take about a minute. Memory grows a
little with each open session. No data or numbers changed.


## D16. MVP stage 1: need-timing advisor, built text-only (2026-12-11)

Stage 1 of `docs/mvp_plan.md` is built in `mvp/`: one page, one AI call (claude-haiku-5-5, key read from the
environment), one card per need with the decision first and the reason visible, and a note on whether the
next need falls inside 90 days of the last service. It is judged on the quality of the AI's timing
judgement, not on whether people rebook more.

**Rules that code enforces, not only the prompt.** A reactive need (broken or urgent) is always "skip",
because the person already knows. A repeating service with no entry in `services_cycles.json` gets "no
typical range known" and no guessed date; a "remind later" without a date from the person's own note becomes
a follow-up question. The file started empty on purpose and I fill it from public sources.

**Personal details.** Phone numbers, emails and address-like text are removed before the AI sees the note,
scrubbed again from the AI's answer, and never logged. This is best effort, so the page also asks people
not to type them. The note text is never stored: the log keeps one line per request with time, input length,
needs found, decisions and types only, in `mvp/logs/` (git-ignored).

**Limits.** 800 characters, and a daily request cap (default 100, set by `MVP_DAILY_LIMIT`) kept in a small
file. Empty, off-topic, over-limit and API-error cases each show a plain message.

**Cannot book or contact anyone.** The code imports no network, email or messaging library; a test checks
this. The only outbound call is the single AI request. The page says it is an independent prototype, with
neutral styling and no Urban Company colours or logo.

**Not yet:** feedback buttons, calendar file, deploy (stage 2); the 20-scenario score (stage 3); user tests
(stage 4). The MVP service is not in `render.yaml` yet (D15).


## D17. Advisor: making the plan more useful without breaking the rules (2026-12-11)

General changes to the MVP, none tuned to one example. The rules in `docs/mvp_plan.md` still hold: it never
books or contacts anyone, never invents a cycle range, removes personal details, caps input and requests, and
logs no note text.

- **Follow-up answers.** Every question card has an answer box, and an "Update my plan" button re-runs the plan
  with the answers added to the note. Answers are cleaned of personal details, capped at 200 characters each
  (the 800-character cap stays on the note), and never logged; only a count is.
- **Cross-need reasoning.** When the note has a dated occasion and also names repeating services, the AI can
  link a service to it ("worth doing before the occasion, by roughly this date"). Code accepts a link only if
  the plan contains a dated occasion, keeps the date on or before it, and keeps any reminder date on or before
  the "do by" date. The timing comes from the occasion date, so no typical range is needed or invented.
- **No plan made only of questions.** A question now comes with a best-effort plan and a plainly stated
  assumption, marked "assumed". Code drops an assumed plan that states no assumption, and an assumed reminder
  date for a repeating service with no known range is replaced by "skip" (no guessed date).
- **No pointless questions.** The AI must say whether the answer would change the plan. If not, code drops the
  question and shows the decision with its assumption. A linked service never asks about its cycle.
- **Reactive needs** stay "skip", but the reason now says it is a repair already happening, not something to
  schedule, instead of saying a reminder "adds nothing".
- **The 90-day window line** shows only for repeating needs that have both dates.

**Limit.** There is no automatic retry if the AI returns only bare questions; the prompt and the display rules
carry that. Whether the AI follows them is for the stage 3 scoring to show.


## D18. Advisor: reminder dates and badges are computed, not taken from the AI (2026-12-11)

The first real runs showed the AI saying "remind now" for a sofa cleaned three months earlier. The fix is to
stop trusting the AI's wording for timing.

- **The badge comes from the date.** "Remind you now" only when the reminder date is today or within 14 days;
  otherwise "Remind you later", always with the date, written like "1 Feb 2027" (never ISO). This applies to
  the "if you don't answer" assumed plan too.
- **Computed dates.** For a service with a typical range in `services_cycles.json`, the reminder is the last
  service plus the shortest typical range (a sofa cleaned in mid-September 2026 gives mid-March 2027). The AI
  only reports the service history; the dates are worked out in code. A service with no entry still gets no
  guessed date.
- **Seasonal services.** If an entry has `seasonal_target_month`, the reminder is four weeks before the first
  day of the next such month after the service could be due again (an AC serviced in summer 2026, target March,
  gives 1 Feb 2027). Four weeks is the lower end of "about 4 to 6 weeks"; in a leap year it lands on 2 Feb.
- **Questions only when they matter.** When the last service is only known roughly ("September"), the AI gives
  an earliest and latest date. Code works out the plan for both. If they give the same badge and dates within
  about a month, no question is asked; the plan is shown with the assumption (for example "Assuming the last
  service was around 15 Sep 2026"). If they would differ, the question stays, with a best-effort plan.

**Limits.** The 14-day, 28-day and 31-day thresholds are my choices, not evidence. A service whose history is
fully unknown still gets a question when it is seasonal, since the answer would change the plan. Whether the
AI reports service history accurately is for the stage 3 scoring.


## D19. Advisor: time words resolved in code, reasons checked against the badge, occasions kept separate (2026-12-11)

The AI was reading "last summer" as the wrong year and writing reasons that disagreed with the badge. Code now
owns those decisions.

- **Relative time words are resolved in code** (`mvp/logic/timewords.py`): "last summer", "last year", "last
  month", "N weeks ago", "in two weeks", "next month", "in September". The resolved meaning is added after the
  note for the AI, which only has to copy the phrase into `time_phrase`. If the AI gives dates for a phrase the
  app recognises, the app's dates win. The card shows the reading, for example *Assuming "last summer" means
  summer 2026.* "Last summer" is the most recent summer that has already passed.
- **Seasons are my definition for India:** summer 1 Mar to 30 Jun, monsoon 1 Jul to 30 Sep, winter 1 Nov to the
  end of Feb. These are not from a source.
- **Two readings, one question at most.** An unqualified month ("in September") could be the one just gone or
  the one coming. For a service with a known range, code works out the badge for both. It asks "Do you mean June
  2026 or June 2027?" only if the badges differ; otherwise it uses the past reading and shows the assumption.
- **The reason cannot contradict the badge.** For "Remind you later", any month, day or year in the reason that
  differs from the badge date makes code rebuild the sentence from that date. "Overdue" is allowed only with
  "Remind you now". For "now" I only flag wording that points later ("due in March"); history such as "serviced
  in June" is kept, because rewriting it would throw away useful context. That is a judgement call.
- **An occasion is its own card.** The prompt says so, and a test checks it. A service linked to an occasion
  shows as a short question on the occasion's card, "Do you want any sofa deep clean before guests visiting?",
  with an answer box that feeds the update button.

**Limits.** Phrase matching covers a fixed list of patterns; other phrasing ("end of last monsoon", "around
Diwali") falls back to the AI's own dates. The 14-day and one-month thresholds from D18 still apply.

**Follow-up to D19: rebuilt reasons keep their context.** When a reason is rebuilt to match the badge, it is
composed from what the date rests on instead of saying only "Reminder set for <date>": the assumed last
service (or that none was mentioned), the typical range from the cycles file, and for a seasonal service the
seasonal reason from the file. Example: "Last done in September 2026, typical range 180 to 365 days, so the first
useful reminder is mid-March 2027." The reminder is written as early, mid or late in a month, because the exact
date is already on the badge. A date that comes only from an occasion or from the note says so instead. The
rebuilt text is deliberately allowed to mention the last-service month; only the AI's own reasons are checked
against the badge date.


## D20. Deploying the advisor as a second Render service (2026-12-11)

`render.yaml` now has two free web services built from the same branch: the engine (D15) and the advisor.
The advisor installs `requirements-mvp.txt` (streamlit and the Anthropic client) and starts with Streamlit on
`$PORT`, headless, on 0.0.0.0. Settings: `PYTHON_VERSION` 3.11.9 (same as the engine), `CLAUDE_API_KEY` as a
secret entered in the Render dashboard (`sync: false`, so it is never in the file), and `MVP_DAILY_LIMIT` 100.

**Checks before deploying.** `.env` is git-ignored and was never committed (only `.env.example`, which has no
values). A scan for key-shaped strings found none in the working tree or in any of the 35 commits. A clean copy
of the tracked files, installed from `requirements-mvp.txt` only, started with the Render command and showed
the friendly "no API key" message without a key, at about 80 MB peak (measured on Windows, Python 3.14).
Page tests confirm that a missing key, the daily cap and an AI failure each show a plain message, never an
error box or details.

**Limits.** The daily counter and the request log are files on Render's temporary disk, so a restart or
redeploy resets them. Free services sleep when idle. The cap is global, not per person. The live model has not
yet been run through the deployed page.

**Follow-up to D20: daily cap raised to 300.** I raised `MVP_DAILY_LIMIT` from 100 to 300 in the Render dashboard.
`render.yaml` now says 300 too, because a Blueprint sync re-applies the file's value and would otherwise reset the
dashboard setting to 100. The code's own default is still 100 and applies only when the variable is not set. At
300 requests a day, every plan or update is one Anthropic request, so the spending limit on the Anthropic account
matters more.

## D21. One-off wants are their own category in the advisor

**What I changed.** The advisor now has a fourth type, "one-off want": something I say I want done that does not
repeat and is not an emergency (a long-broken cabinet door, organising help). Before this, such items were pushed
into "repair already happening", which was wrong for something that has been waiting for months.

**Rules.** With a deadline (an occasion date or a date stated in the note) the card says "Remind you now" with
"You want this done before <occasion> on <date>, so book soon." Without a deadline it says "Nothing to schedule":
"No repeat cycle. Book it when you're ready." The words "already happening" stay only for urgent breakdowns (a leak,
a dripping tap, no power) where no earlier action is described. A one-off never gets a cycle, a typical range or a
window line, and nothing is added to `services_cycles.json`.

**Why.** The old label told me a months-old problem was "already happening", which is not true. Giving one-offs a
deadline-driven plan matches how I actually use a reminder: before the occasion, not on a cycle.

**Tests.** Hinglish note with guests: cabinet door, organising help and sofa all "Remind you now"; the tap still
"Nothing to schedule"; no-deadline and stated-date cases; no cycle on one-offs. 87 tests pass.

## D22. Fewer pointless questions, an update that cannot hang silently, and steadier answers

**Questions.** I stopped the occasion card asking "Do you want any X before <occasion>?" about a service that is
already in my plan, because that need already has its own card, so the question felt like the app had not read my
note. The occasion card now asks only about services the note did not mention (up to three, offered by the AI).
A need that is linked to an occasion gets its own question on its own card: "Can <need> wait until after
<occasion>?". It is not asked when the need is already overdue by its own cycle, because then waiting is not a real
option and the answer would change nothing.

**Answers change the card.** "not this week" moves the need to next Monday. "after the guests" (or a plain yes)
moves it to the day after the occasion. A plain "no" changes nothing. The code works out these dates itself, and
falls back to the date the AI gives for other wording. A put-off need always shows "Remind you later" with its date,
even when the date is within 14 days, because "Remind you now" next to "not this week" would contradict what I said.
This is the one exception to the 14-day rule from D18. After a good update the page says "Updated using your answers."

**Why the update could show the spinner and then nothing.** I could not reproduce this with a real key, so this is
my best explanation, not a confirmed one. (1) The model call allowed 30 seconds and one retry, so a slow call could
sit for over a minute. (2) Streamlit stops the running script when another box or button is touched, so typing in
a box or clicking again while a call was running threw the finished result away. (3) A failed update replaced the
plan with an error, so the page looked emptied. Fixes: one attempt with a 25-second limit; the buttons and boxes are
switched off while a call runs; a failed or timed-out update keeps the earlier plan and says "I couldn't update the
plan, please try again."; and a failed call is given back to the daily cap, so failures do not use it up.

**Consistency.** Plan and update calls now ask for temperature 0. If the model refuses that setting, the call is
repeated once without it. `python -m mvp.tools.consistency "<note>" -n 10` runs one note N times and reports how often
each need got the same decision, so I can measure it instead of guessing. It makes real calls and uses its own counter.

**Not checked.** Whether the real model accepts temperature 0, and the switched-off buttons in a real browser, since
the tests use a fake AI and Streamlit's test runner. I should try both once on the deployed app.

## D23. Telling failures apart: a safe log line, three messages, and one retry

**Why.** When the live app said "Something went wrong", I could not tell a busy AI from a billing problem from a
bug, and the log line said only "error". I wanted to diagnose failures without ever storing anything private.

**Log.** A failed call now adds one field to the request's log line: the error class name and the HTTP status code,
for example `RateLimitError 429`, `APIStatusError 400` or `APITimeoutError`. Never the error message, the note, the
answers or any key. A request is one log line however many attempts it took.

**Messages.** Busy, rate limited (429, 503, 529) or timed out: "The AI is busy, please try again in a minute." A limit
or billing problem (402, or a 400/403 that mentions credit or billing): "This demo has reached its limit for now."
Anything else: "Something went wrong while making your plan. Please try again in a minute." The billing check reads the
error text only to pick the message; the text is never shown or logged. This is separate from my own daily cap, which
keeps its own message. A failed update still says "I couldn't update the plan, please try again." unless the failure
was busy or a limit.

**Retry.** A busy, rate-limit or timeout error is retried once after 3 seconds. Other errors are not retried, because
a bad key, a billing problem or a bad request will fail the same way again. The worst case is two 25-second attempts
plus the wait, about 53 seconds, which is long for a free-tier demo but still ends in a visible message.

**Cap.** A failed call, including one that failed after its retry, is not counted against the daily cap (from D22).

**Not checked.** The status codes and class names are the ones I expect from the Anthropic library. The tests use stand-in
errors with the same names and codes, so I should look at the first real failure line in the log to confirm the
format, and in particular how a real billing problem shows up.

## D24. An evaluation runner, so I can score the advisor on my own scenarios

**What it is.** `mvp/eval/run_scenarios.py` reads `mvp/eval/mvp_scenario_inputs.csv` (id, note, assumed_today), runs
each note `--runs` times (default 3) and writes `mvp/eval/results.csv`: one row per need per run, with the decision
(now, later, skip, ask), the reminder date, the category (cycle, one-off want, occasion, urgent, off-topic), the
confidence, the reason as the app shows it, any question, any "assumed" line, a status and error column, and a
personal-detail check. `--dry-run` uses a fixed fake AI so the script and the CSV format can be tested with no key.

**Why this way.** It calls the same `make_plan` as the app, so the scoring covers the same personal-detail removal,
time-word resolution, rules and reason rebuilding, with the same model and temperature. The date comes from each row's
`assumed_today`, which `make_plan` already accepted, so no change to the advisor was needed. A scenario that depends on
"last summer" or "in two weeks" is only meaningful against a fixed date.

**Safe by design.** The key is read from the environment only and never printed; no file with keys is read. The daily
cap is bypassed with its own counter and the app's request log is not written (a temporary folder is used and deleted).
A failed call writes only the error class and status code in the row, for example `RateLimitError 429`, and the run
carries on. The script prints a separate count of model calls at the end. The count is per call to the model
function, so the one automatic retry on a busy error (D23) is not counted separately.

**Personal-detail check.** For every row, the script looks for any phone digit sequence (the whole number or a typed
group) and any flat or building name or number from the raw note, anywhere in the rendered output of that run. It writes
yes, no, or n/a when the note has nothing to look for. It is a plain text check, so it can miss a differently spelled
leak, and it can flag a harmless match such as a building name that is also an ordinary word.

**Not done.** I did not open the inputs file or run it against the real model; the tests cover the dry run, the CSV
format, error rows and the check. `results.csv` is not git-ignored, so I should decide whether to commit it.

## D25. Fix: every live model call was failing because of the temperature setting

**What happened.** My first real run of the scenario runner (D24) made 63 calls and all 63 failed. The results file
showed `TypeError` on every row, which is the error class the D23 log line is meant to give me. The cause was my D22
change: I passed `temperature=0` straight to the SDK, but the installed SDK (2.20.0) has no temperature argument, so
the call failed before it was sent. The tests missed it because they used a stand-in client that accepts any
argument. This also means the deployed MVP would have failed on every request since D22, so I must not leave that
version deployed.

**Fix.** The temperature is now sent in the request body. If the model refuses it (a 400 that names temperature), the
call is repeated once without it, and the app remembers the refusal so later calls do not waste an attempt. Either way
the call goes through. I added a test that checks the installed SDK accepts every argument the app sends, and one for
the refusal path, so a stand-in client cannot hide this again.

**What I still do not know.** Whether the model accepts temperature 0 or refuses it. If it refuses, answers are not
forced to be steady, and I should measure consistency with `mvp/tools/consistency.py` instead of assuming it.

## D26. Keep the before-fix evaluation results, and make the runner safe to rerun

**What changed.** I am about to change six behaviours of the advisor (D27 to D32). So that I can compare before and
after, I kept the current results as `results_baseline_2026-12-11.csv` (my main scenario set) and
`results_holdout_before_fixes_2026-12-11.csv` (the holdout set), and committed the two input files with them. The
runner now takes `--input` and `--output` (the old `--inputs` and `--out` still work) and refuses to overwrite an
existing output file unless `--force` is given. `results.csv` is now git-ignored as the scratch file, as are Excel lock
files (`~$*`). Dated or labelled `results_*.csv` files stay tracked (now in `mvp/eval/runs/`).

**Why.** The scratch `results.csv` gets overwritten on every run, so without a copy the before picture would be gone
the first time I reran it. Refusing to overwrite by default stops me losing a labelled result by accident.

**Rule for the fixes.** I fix each behaviour by a general rule, with my own invented test notes, and I run the real
scenario sets myself, so the tests cannot quietly tune the advisor to the scenarios.

## D27. Repairs: "Book it soon", and never "already happening" unless the note says so

**What changed.** A repair or fault with no deadline (a rattling fan, a door off its hinge, a slow drain, a flickering
light) now gets "Remind you now" with the line "Book it soon." Before, such things were skipped with a line saying
the repair was "already happening", which nothing in the note had said. There is a new type, "repair", for faults
that are not emergencies. A repair is skipped only when the note itself says someone is already booked or coming
(the model must flag it, and the code checks that the note really has booking wording; a claim without it is
ignored). Emergency wording (water leaking, sparking, a gas smell, no power, not working at all) gets "now" with an
Urgent flag. The code recognises that wording itself, so a plain repair that is really an emergency is still caught.
The reason is written by the code, so it always matches the decision.

**This replaces** the rule from D21 that kept "already happening" for urgent breakdowns: an urgent breakdown now says
"This looks urgent, so book it now." A repair with a deadline (an occasion or a date) keeps the deadline reason.

**Why.** "Already happening" told me nothing was needed for something I had never arranged, which is the opposite of
helpful. A reminder is useful exactly when I have not yet done anything about a fault.

**Not done.** A note with several repairs where only one is arranged relies on the model flagging the right one; the
code can only confirm that booking wording exists somewhere in the note.

## D28. A seasonal reminder date must stay inside the service's own cycle range

**What changed.** For a seasonal service (the AC, with a target month), the code now works out earliest_due (last
done plus the shortest typical range) and latest_due (last done plus the longest). The reminder is the seasonal date
(four weeks before the target month) that falls inside that window. If the nearest seasonal date is before
earliest_due, or the window misses the season, the reminder is earliest_due. It is never later than latest_due.
Before, a service last done in December skipped to the next February, which could be more than a year later and past
its own longest range. A "later" date that somehow falls outside the window is also clamped back into it, and a past
date simply means the service is already due, which shows as "now". A reminder that is not in season no longer talks
about the season in its reason.

**Why.** The table's range is the only grounded fact about when a service is due. A seasonal preference may choose
a date inside it, but may never override it.

**Tests.** Every ninth day across two years of last-done dates and three assumed todays, the edge cases of the nearest
season being too early, the clamp itself, and "last summer" and "last winter" with no year.

**Not done.** The seasonal rule uses one target month per service, as before; AC's second service after the monsoon
is not modelled.

**Addendum to D28.** A reminder date that the code computes (from the last service and the range) now always gets a
reason the code writes, instead of the model's wording. That keeps the reason matched to the badge and the date, and the
same on every run.

## D29. Household factors shorten the cycle

**What changed.** When the note states a household factor (small children, pets, a large family, heavy daily use, a
dusty area, an older building, a ground floor, drains nearby, heavy cooking, a recent move, a renovation), the cycle is
shortened for every service whose entry in `services_cycles.json` lists that factor. The factors are found by plain
pattern matching anywhere in the note, not only in the service's sentence, and "no pets" does not count; the model's own
list is added too. The plain-words `shorter_if` text in the file is now also written as `shorter_if_rules` (factors
and days), where each number comes from that text (sofa 180, AC 180, pest control 90, bathroom 7) or, where the text
says only "more often", from the lower bound (kitchen 90, whole home 180). The range becomes at most that many days.
The reason says so: "With pets and small children I'm using the shorter cycle (about every 180 days)." If that makes the
service due, the badge is "now", because it comes from the date as always.

**Why.** The table already says these households need a shorter cycle; ignoring a stated fact would give the same
answer to a home with toddlers and to one without.

**Honest limit.** For most services the shorter figure equals the lowest figure in the table, which the reminder already
used. So the date itself moves only where the factor is shorter than that (the bathroom, 7 days against 14), or where it
changes the seasonal choice (the AC with heavy use). In the other cases the reason says the shorter cycle applies, but
the date is the same. I wrote "shorter cycle", not "due sooner", for that reason. Smokers are recognised but no
service lists them, so they change nothing until a source says which service they affect; I did not invent one.

## D30. My own stated cycle beats the table

**What changed.** When the note says how often I have a service done ("every two weeks", "weekly", "monthly", "every
3 months", "once a month", "twice a year", and the Hinglish and Hindi forms "har do hafte", "har mahine", "mahine mein
ek baar", "हर महीने", "हर दो हफ्ते"), the code turns that wording into days and uses it instead of the table's range:
next date = last done + my cycle. The date is worked out in code, the badge comes from that date (now if it is due
today or overdue, otherwise later with the date), and the reason always shows the real date, for example "You do this
every 2 weeks. Last done on 8 Dec 2026, so the next one is due on 22 Dec 2026." If the last date is missing, the card
asks "When did you last have it done?" and states what it assumes meanwhile. A service the table does not know can
have an own cycle too, because the cycle then comes from me, not from a guess. A cycle tied to an occasion date still
follows the occasion.

**How the wording is matched to a service.** The model may quote my words; the code parses the quote itself and
accepts it only if the note contains the same cycle. Without a quote, the wording has to sit in the same sentence as the
service, and the one nearest to the service's name wins, so "the sofa every two weeks, the AC once a year" gives each
its own cycle.

**Why.** If I say I do something monthly, a table range of six to twelve months is plainly wrong for me.

**Not done.** Household factors (D29) and the seasonal choice (D28) do not apply to an own cycle, because my own
schedule is the more specific fact. Phrases like "every few weeks" are not parsed.

## D31. Occasion cards, and needs the note never named

**What changed.**
- An occasion (guests, a festival, a move, a party) is not a service. Its card never carries a "now" or "later" badge.
  The code makes it "Skip - covered by the services above" whatever the model says, and the card lists the related
  needs, each of which already has its own card ("Related needs, each with its own card above: ..."). If no service is
  related, it says there is nothing to schedule. Occasion cards now come after the service cards.
- A need may exist only if the note names it. For a service in `services_cycles.json`, the note must contain one of its
  aliases (a new `aliases` list in the file); for anything else, a meaningful word of the need's name must appear in
  the note. A multi-word alias needs its words close together in one sentence, so "Pest control did the kitchen and
  bathrooms" is one pest-control need: the note never asks for a bathroom clean or a kitchen clean. Two needs for the same
  service are merged. An occasion is checked against its own words or a word of the same kind (guests, a move, a
  festival).
- Questions on the occasion card are only about services the note did not mention, in friendly words from the file
  (`ask_name`), never raw ids: "Do you want a bathroom deep clean before the relatives visit?". The grammar and the capitals
  are fixed ("the relatives visit", "New Year", "an AC service"). If a service already has its own card, or the note
  names it, it is never asked about. At most three are asked.
- If nothing the model reports is named in the note, the answer is the polite off-topic message and no cards.

**Why.** An occasion with a "now" badge told me to act on a party. Cards for services I never mentioned made the plan
look wrong, and a question about a service already in the plan made it look as if the note had not been read.

**Risk I am accepting.** The name check can drop a real need if I describe it in words the aliases do not cover (a
regional word, or a spelling I did not list). That fails safe, since a missing card is easy to notice, but it means the
alias lists need to grow with what the scenarios show. A note in a language the aliases do not cover can end up as
"I can only help with home-service timing".

**Tests.** Short placeholder notes in the old tests now go through a line that names the services, because the check
would otherwise drop their needs; the new tests in `test_mvp_rules.py` use invented notes of their own.

## D32. The same note gives the same cards, and a new home gets a question

**What changed.**
- **Temperature 0** for plan and update calls was already set in D25 (sent in the request body, because the installed
  SDK has no temperature argument). This change makes the rest of the pipeline steady too.
- **Normalise before deciding.** Service keys are matched whatever their spelling ("Sofa-Deep-Clean"). A service the
  table knows gets one canonical name (the file's `card_name`), so "couch deep cleaning" and "Sofa deep clean" are the same
  card. Other names get single spaces, no trailing full stop and a capital first letter. Dates are read from several
  spellings ("2027-03-01", "1 March 2027", "01/03/2027") into real dates, and an impossible date is ignored. Cards come in
  one fixed order (services, repairs, one-offs, occasions, each by name), not in the order the model happened to list them.
- **Confidence is computed, not reported.** It is "low" when the card asks a question, "medium" when the plan rests on an
  assumption or a rough date, and "high" when the date came from exact dates, my own cycle or a code rule. The model's own
  confidence only fills in the cases the code has no view on. Before, the same note could be "high" one run and "low" the
  next.
- **Reasons** for computed dates, repairs, one-offs and occasions are already written by the code (D27 to D31), so the
  words are the same on every run. A reason on a card the code cannot compute (for example a service with no known range)
  is still the model's wording and can differ between runs.
- **A new home or a finished renovation.** If the note says I have just moved in or a renovation has just finished, and it
  names nothing to schedule, I get one card with one question about my priorities ("What matters most to get sorted first
  in your new home: a deep clean, pest control, or something else?") plus a stated assumption, instead of a skip. If the
  note also names services, they get their own cards and there is no extra question.
- **Chit-chat and weather** keep the polite message, now starting "I can only help with home-service timing", and create
  no cards, even if the model returns some by mistake.

**Why.** I want to be able to measure whether the advisor is consistent. That is only possible if the sources of
needless variation (wording, order, spellings, the model's mood) are removed in code, so that what is left is the model's
real uncertainty.

**Test.** Two outputs that differ in wording, order, name spelling, key spelling, date format and confidence, but state the
same facts, produce identical plans field by field.

**Not done.** I have not run the real model on any scenario; the six fixes are tested with a mocked model only. The
model can still disagree with itself about facts (what the last service date was, whether something is a repair or an
emergency), and the code cannot fix that.


**Addendum to D31.** A service tied to an occasion now also gets a reason written by the code ("Worth doing before the
relatives visit on 20 Dec 2026, so book soon."), and the one-off and repair reasons use the same corrected wording, so
"before guests visiting" no longer appears anywhere.


## D33. A need is kept if the note really contains the words it quotes, in any language

**What.** The D31 name check (does the note name the service?) hid real needs, mostly in Hinglish and Hindi, where the
person never uses my alias words. I replaced it with an evidence check:
- The model gives each need and occasion `evidence`: the exact words from the note, at most about 12 words, in the
  note's own language and script.
- Code compares the evidence with the note after Unicode NFC, lower case and removing punctuation. A substring match or a
  close fuzzy match (difflib ratio 0.85 on the best window of words) keeps the need. No evidence, or evidence the note
  does not contain, drops it. The log gets only the reason class and a count (`no_evidence`, `evidence_not_found`), never
  any note text.
- If every need would be dropped, the best matches (score of at least 0.6) are kept instead. If none is that close, one
  question card asks which service I mean.
- Alias lists no longer decide anything. They only help to name a known service and to merge duplicates.
- The off-topic message is shown only when the model itself marks the note off topic.
- A service the note says was done but not when ("had a deep clean sometime this year") gets a question, "When was it last
  done?", with the assumption that it is due now. It is never skipped and never off topic.

**Why.** Dropping a real need is worse than keeping a doubtful one: the person sees an empty or refusing answer for a
perfectly good note. Evidence is checked against the note's own words, so it works in every script without any word list.

**Test.** Invented notes in Hindi only, Hinglish, and English with a misspelt service word keep their needs. An invented
need with no evidence is dropped and only its class is logged. Two runs that differ only in the order of the model's needs
give identical plans. Unclear "done sometime" notes give the question in all three languages.

**Not done.** The model can still quote wrongly on purpose to pass the check, and a mocked test cannot show how often it
quotes badly. The real model has not been run.


## D34. Habits and feelings are not repairs

**What.** A card can be a repair, a breakdown or urgent only if its evidence names a concrete fault or object (broken,
leaking, noisy, stuck, not working, a tap, a door...), in English, Hinglish or Hindi. A habit or a feeling ("I never
remember to book things", "I am always late booking", "main hamesha bhool jaati hoon", "चिंता रहती है") makes no repair card.
Instead there is one question card: "Which services do you most often forget to book?", with the assumption that nothing
is due until I say which. A repair-typed card with no fault and no habit wording becomes a plain one-off. Urgent needs a
concrete fault plus emergency wording (or the model's urgent flag); the type "breakdown" alone no longer means urgent.

**Why.** Turning "I worry about being late" into an urgent repair is a false alarm that makes the advisor look unreliable.

**Test.** Habit notes in all three languages, as repair, breakdown or one-off, give only the question; two habits give one
question; real faults still give repair and urgent cards; a stuck door is "Book it soon", not urgent.

**Not done.** The fault word lists are not complete in Hinglish and Hindi; the model's evidence decides what gets checked.


## D35. Dates with no year, and dates that cannot be right

**What.** When the note gives a day and a month only ("5 Dec", "20 January ko", "5 दिसंबर") and the model's date has that
same day and month, the code chooses the year. For when something was last done it is the most recent such date on or
before today. For something still to come (an occasion, a deadline, a wait-until date) it is the next such date on or
after today. So in late December "5 Dec" is this year, and in early January "28 Dec" is last year, not eleven months ahead.
- A last-done date after today, or more than three years before today, is not believed. The card asks "When was it last
  done? The date in your note doesn't look right." with the assumption that it is due now. The same check applies to a
  person's own stated cycle.
- A due date can never be earlier than the last-done date.

**Why.** The model often guesses a year, and one wrong year turns an overdue service into one due next year, or the
reverse. The year is arithmetic, so the code does it.

**Test.** Today in late December and early January, in English, Hinglish and Hindi; future and over-old last-done dates;
an own cycle with a future date; a floor on the due date; "last summer" and "last winter" from four different todays.

**Not done.** A date with a month only ("in March") still uses the earlier time-word rules (D14), and a yearless date
whose day and month the model got wrong is left as the model gave it.


## D36. Occasion wording from a short label, an undated occasion asks when, and priorities beat a skipped one-off

**What.**
- The model gives each occasion a short label (two to four words, such as "the festival", "your guests' visit", "the New
  Year party"). The code builds every question and reason from it: "Do you want a bathroom deep clean before the
  festival?". Brackets, dates and repeated words are stripped, festival names get their capitals, and suggested service
  names lose tails such as "before the festival". So "before the deep clean before the festival", "before the guests
  visiting on the 20th" and "relatives' visit (guests)" cannot appear.
- A service wanted before an occasion that has no date is not skipped. The occasion card asks one question, "When is
  <the occasion>?", and the services tied to it wait with no question of their own. With a date, the occasion is still
  the deadline, as before.
- Just moved in, a finished renovation, or "I don't know what needs doing" (English, Hinglish, Hindi) gives one priorities
  question, even when the note has a one-off want that would only be skipped. A one-off is skipped only when it is a
  specific named job with no deadline and none of this wording.

**Why.** The old wording was built from whatever name the model gave, so it doubled up; and a skipped card is a poor answer
to someone who has just said they do not know where to start or when their event is.

**Test.** Label tidying, undated occasions in three languages, a dated occasion unchanged, and the priorities card with a
skippable one-off in all three languages plus a plain one-off still skipped.

**Not done.** The label depends on the model; with none, the old name-based wording is used, tidied by the same rules.


## D37. One automatic retry when the model's answer is unusable

**What.** If the model's answer is not valid (bad JSON, the wrong shape, needs missing their name, type or decision, or no
needs at all while not marked off topic), the app asks once more. The retry is not counted against the daily cap. If the
second answer is also unusable, the person sees "Something went wrong, please try again." and never an empty plan; the
failed run is given back to the cap. The log keeps only the error class (`InvalidStructure` or `JSONDecodeError`) and a
count of retries, never any text. A note marked off topic by the model is not retried.

**Why.** A model that sometimes returns nothing made whole evaluation runs unusable; a second try usually fixes it and the
person never sees the glitch.

**Test.** A model that fails once and then succeeds (four kinds of bad answer); one that fails twice; the cap being given
back; an off-topic answer making one call only.

**Not done.** Two bad answers in a row still end in the message. There is no third try, to keep cost and wait time down.


## D38. An empty but valid answer asks a question; only a real failure retries

**What.** D37 treated "the model returned no needs and did not say off topic" as a failure, so a note like "all fine at home,
should I plan anything?" was retried and then answered with "Something went wrong". Nothing had failed. Now a failure is only
invalid structure: bad JSON, no "needs" list, or entries none of which is usable. Those retry once, then show the friendly
error. A valid empty list gives one question card, "Which home services are you thinking about, and when were they last
done?", in English, Hinglish or Hindi depending on the note, and no retry.

**Why.** An error message on a perfectly good note makes the app look broken and wastes a model call; a question is the
helpful answer.

**Test.** Empty valid answers for notes in three languages (one call, one question card); invalid JSON twice, and a missing
"needs" list twice, still end in the friendly message.

**Not done.** Language is guessed from the script and a short list of common Hinglish words; a note in another language
gets the English question.


## D39. Diagnostics: did the model leave a need out, or did the check drop it?

**What.** Every plan result now carries counts: needs the model gave, needs kept by the evidence check, needs dropped by
it, and the drop classes (`no_evidence`, `evidence_not_in_note`) with counts. The eval runner adds four columns at the end of
its CSV: `n_from_model`, `n_kept`, `n_dropped`, `drop_classes`. Existing columns are unchanged. The class formerly called
`evidence_not_found` is now `evidence_not_in_note`.

**Why.** The same note sometimes gave a need in one run and not in another, and from the output alone I could not tell whether
the model omitted it or my check removed it.

**Test.** A mocked model gives three needs, one with invented evidence: 3 from the model, 2 kept, 1 dropped, class
`evidence_not_in_note`; the numbers reach every CSV row of that run, and no note or evidence text is in the diagnostics.

**Not done.** Needs removed by other rules (habit cards, merging duplicates) are not counted as dropped by the check.


## D40. Extraction instruction: one entry per need, never merged or skipped

**What.** One short rule was added to the model's instruction, and nothing else in it was changed: list every separate
service, repair or occasion the person mentions, one entry each; do not merge two services into one entry; do not leave a
service out because another is more urgent; an occasion (guests, festival, party, visit) is always its own entry in addition
to any services.

**Why.** Eval runs showed needs missing in some runs of the same note. With D39 I can tell whether the model or my check
removed them; this rule addresses the model side.

**Test.** The instruction text contains each of these rules.

**Not done.** A prompt cannot guarantee the model obeys; only the real eval sets can show whether omissions went down.


## D41. Occasion words inside a service name, known-date festivals, and vague requests

**What.**
- Occasion words inside a service name or the quote behind it ("deep clean before the festival", "Diwali se pehle sofa",
  "त्योहार से पहले सोफे की सफाई") now count as an occasion with no date, as long as the note gives no date for it. That used
  to fall through to a "one-off want" skip. The occasion gets one card with one question and the service card waits; the
  service's name loses the "before ..." tail.
- The question depends on the occasion. A general or unnamed one ("the festival", "the party", "your guests' visit") asks
  "When is the festival?", built from its label. A named festival with a widely known date or season (Diwali, Holi, Eid,
  Christmas, New Year and the like) asks "When do you want this done by?", never "When is Diwali?".
- A vague request with no named service ("someone to help organise the house", "need help with a few things", "get the house
  sorted", and the Hinglish and Hindi equivalents) is not a service or a fault, so it never becomes a "now" or "book soon" card,
  even with a deadline. One card asks "What kind of help do you want: cleaning, pest control, a repair, organising, or
  something else?" A named service ("organising help for the wardrobe") or a fault is unaffected.

**Why.** Skipping "sofa clean before the festival" tells someone nothing is needed when what is missing is one date, and an
urgent-looking card for "help with a few things" invents a service the person never named.

**Test.** Named and unnamed festivals in English, Hinglish and Hindi; a dated occasion still the deadline; vague requests with
a deadline in three languages as one-off and cycle types; a named service still "now".

**Not done.** The vague-request and occasion-word lists are not complete, and occasion labels from Hinglish and Hindi use a small
word map; anything outside it keeps the model's own label.


## D42. The model name is set by an environment variable

**What.** `MVP_MODEL` chooses the model; unset or empty it is `claude-haiku-5-5`, so the deployed app behaves as before. It is
read at call time, used by the advisor's call and so by the eval runner. The runner prints the model at the start and end of
each run and adds a `model` column as the last CSV column. The request log gets the model name (the name only).

**Why.** To compare models on the same scenario sets without editing code or redeploying.

**Test.** The default is haiku; an override is honoured, also empty means default; the call is made with the override; the log
and the CSV carry the name.

**Not done.** The name is not validated: a wrong name shows up as the model call failing.


## D43. A general planning question is not off topic

**What.** The instruction now says off topic is only for notes with nothing to do with the home or home services (weather, news,
chit-chat, general knowledge); a general question about planning, scheduling or maintaining the home ("should I plan
anything?") is not off topic and gets an empty needs list. As a code guard, if the model marks a note off topic but the note
contains a home word (a short list in `rules.py`, English, Hinglish and Hindi: home, house, flat, service, clean, repair, plan,
ghar, makan, घर, सर्विस, सफाई and similar), the answer is treated as a valid empty one: the same single question card as in D38.

**Why.** "Everything is fine, should I plan anything?" is a reasonable home question; refusing it with "I can only help with
home-service timing" is wrong and unfriendly.

**Test.** Planning questions in three languages give the ask card whether the model says off topic, off topic with no list, or
empty; weather, news and chit-chat in three languages still give the polite message; the list is short and in one place.

**Not done.** A chit-chat note that happens to contain a home word ("it is raining at home") now gets the ask card, not the polite
refusal. I judged that the cheaper mistake.


## D44. A need the check kept is never lost to a later rule

**What.** A note said the sofa and the carpets get dirty fast because of pets. The model returned two needs and the evidence
check kept both, yet one card was shown. The cause was my own rule from D33: a need with no service key took its key from its
quote, the quote named the sofa, and so the carpet need was merged into the sofa card as a duplicate. A service is now known only
by its own name; its quote never decides which service it is. The household-factor handling, the habit and vague-request cards
and the occasion grouping were checked and did not remove it.
- A service with no known cycle and no last-done date now becomes a question card ("When was it last done?", assuming it is due
  now), not a removed or guessed one. With a last date it is still shown, with no invented cycle.
- The diagnostics gain `n_removed_after_check` and `removed_classes`, counts and class names only (`duplicate_merged`,
  `habit_not_a_fault`, `vague_request`, `situation_replaced`), and the eval CSV gets two more last columns with them.

**Why.** Something the person named must not vanish silently, and I need to tell a merge from a drop.

**Test.** Two services sharing a household factor in three languages give two cards, the unknown one asking; a service with a
date but no cycle is shown; real duplicates give one card and one counted merge; habit and vague removals are counted by class.

**Not done.** Two different services whose names both match the same table service are still merged, as designed.


## D45. Why every call on claude-sonnet-5-5 returned BadRequestError 400

**What I found.** The log kept only "BadRequestError 400", so the API's reason was invisible. From the Anthropic API documentation
for the newest models (Sonnet 5.5, Opus 5.5, Fable and Mythos), two things the app always sent are rejected with a 400: a
non-default `temperature` (the app sent 0, as a body field) and a forced `tool_choice` (`type: "tool"`, which makes the model
call my one tool). D25's retry only handled the temperature message, and even after it dropped temperature the forced
`tool_choice` still failed, so every call failed. `top_p`, `max_tokens` and the other options are accepted. I could not run the
live model to confirm the exact wording, so the fix does not depend on it.

**What changed.**
- The log's `error` field and the eval CSV's `error` column now keep the API's own message (the "message" of the error body, which
  describes what is wrong, not the request), after the class and status, cut to 200 characters and with personal details removed.
  Never the note, the prompt or any response content.
- For the models the docs list (Sonnet 5.5, Opus 5.5, Fable, Mythos) the request is sent without `temperature` and with
  `tool_choice: auto`, plus one sentence in the instruction telling the model to answer by calling the tool. The Haiku request is
  unchanged: temperature 0 and a forced tool.
- For any other model, a 400 whose message names `temperature` or `tool_choice` drops that parameter and retries (each at most
  once per model, remembered afterwards), and the request log records `param_dropped` with the parameter names. A 400 about
  anything else is not retried.

**Test.** Mocked client: Sonnet gets no temperature and an auto tool choice, Haiku is unchanged; two successive 400s drop two
parameters and the third call works, with the names logged and remembered; any other 400 makes one call and keeps its message in
the log and the CSV; no note text in either.

**Not done.** I have not seen the live 400 text. If the next run still fails, the `error` column now says why.


## D46. An unusable model answer now says why, by class only

**What.** When an answer cannot be used, the reason is recorded in the request log (`error`) and the eval CSV (`error` column) as
class names only: the stop reason (`end_turn`, `max_tokens`, `tool_use`...), whether a tool call was present, and whether its
JSON came through as an object, for example `stop_reason=max_tokens tool_call=yes json_parsed=yes`. For a tool call that parsed
but had the wrong shape it is preceded by `InvalidStructure`. No response text and no note text is ever recorded.

**Why.** "bad_output" alone did not say whether Sonnet was cut off, answered in prose, or sent a malformed shape, and the fix
differs for each.

**Test.** A prose-only answer, a tool call with the wrong shape, and a cut-off answer give the expected classes in the log and in
the CSV, and none contains any answer or note text.

**Not done.** This only records the reason; D47 and D48 act on it.


## D47. More room for the model's answer

**What.** The request allowed 1500 tokens for the answer. A long note in mixed languages with many needs, each with quoted
evidence, reasons and dates, can need more, and an answer cut off mid-JSON is unusable. The limit is now 4096 for every model.

**Why.** Sonnet runs failed on long notes, and the stop reason class (D46) showed cut-off as a possible cause. A higher limit costs
nothing unless the model uses it.

**Test.** Every model is sent 4096; an answer that stops at the limit is reported with the class `max_tokens`.

**Not done.** A note that needs even more still fails; D48 retries once with a higher limit.


## D48. One retry when the answer was cut off or came back as plain text

**What.** If the model's answer stopped at the token limit (`stop_reason` `max_tokens`), the call is repeated once with a higher
limit (8192). If it answered in plain text with no tool call, which can happen when the tool choice is "auto" (Sonnet 5.5 and
similar models, D45), the call is repeated once with an added instruction to answer only by calling the tool. Each repeat is
logged as `model_retries` with the class name only, and the failure after it keeps the D46 reason class. These repeats are inside
the one model call, so they use no extra daily-cap count, and they come on top of the structural retry of D37.

**Why.** Both are known ways a capable model returns nothing usable, and both usually succeed on a second try.

**Test.** A cut-off answer followed by a good one gives a plan, with the second request at 8192; a text-only answer followed by a
good one gives a plan, with the tool-only instruction on the second request only; two bad answers in a row end in the explained
failure with no further calls.

**Not done.** A note that needs more than 8192 tokens still fails.


## D49. A last-done date the note never gives is unknown, so ask

**What.** For a repeating service, a last-done date from the model is kept only if the note itself could be its source: a month
name that matches (English, Hinglish or Hindi), a matching year, a numeric date, or a concrete span ("last month", "two weeks
ago", "pichle mahine", "दो महीने पहले", a season the code resolves itself). Vague wording such as "sometime this year", "a while
ago", "kabhi", "कुछ समय पहले" gives no time, so any date the model wrote for it was invented: the date is dropped and the card asks
"When was it last done?" with the assumption that it is due now. It is never skipped and never off topic.

**Why.** A made-up date turns "I don't remember" into a confident "later" card with a wrong date.

**Test.** Vague notes in English, Hinglish and Hindi with an invented model date give the ask card; notes with a month, a year, a
numeric date or a span keep their date.

**Not done.** The check looks at the whole note, so with several services a month named for one can make an invented date for
another look supported. Many old tests used placeholder notes with no months; their notes now name the months they use.


## D50. A service done recently, inside its cycle, is "later", not "now" for an occasion

**What.** A repeating service tied to an occasion used to be a "now" card by default. If the note says the service itself was done
recently, so that its next date from the cycle table is still in the future, the occasion alone is no reason to repeat it. It is
planned from its own cycle: "later", with the cycle date and the code-written reason ("Last done in November 2026, typical range
180 to 365 days, so the first useful reminder is early May 2027."). It no longer carries the occasion link, the deadline or the
"can this wait?" question. A service that is already due, or that has no known last date or cycle, is handled as before.

**Why.** "Clean the sofa before the guests" for a sofa cleaned last month sends someone to book something they do not need, and
contradicts the cycle the rest of the app applies.

**Test.** A sofa cleaned in November with guests on 20 December, in English, Hinglish and Hindi, is "later" with the cycle date;
a sofa long overdue and one with no last date are still "now" for the occasion.

**Not done.** The person may still want it done for the guests; the card does not offer that, since the aim is advice on timing.


## D51. D49 rejected real dates; the list of what counts as a time is wider

**What.** D49 treated only month names, years, numeric dates and a few spans as a time, so real dates such as "last wk",
"pichle hafte", "kal", "diwali ke time" or "garmi mein" were thrown away and the card asked a pointless question. Now a last-done
date is kept if the note has any of: a month name or numeric date; a relative word or abbreviation ("yesterday", "last week/wk/
mth", "N days/wks/weeks/mths/months ago", "pichle hafte/mahine/saal", "kal", "parson", "पिछले हफ्ते/महीने/साल", "कल", "दो हफ्ते
पहले"); a named festival or season ("Diwali", "Holi", "Eid", "Christmas", "New Year", "summer", "winter", "monsoon", "last
summer", "garmi", "sardi", "barsaat", "गर्मी", "सर्दी", "दिवाली"). The list is one short block in `rules.py`. Only truly vague
wording stays unsupported: "sometime this year", "a while ago", "kuch samay pehle", "कुछ समय पहले", "I don't remember".
- A card whose date is dropped now says "I don't know when this was last done, so I can't tell yet whether it is due." and
  never claims a recent service.
- A model-written reason may say "just done" or "recent" only if the last-done date is within 14 days; otherwise it is
  replaced by a neutral reason built from the plan, or by the unknown-date wording when there is no date.

**Why.** Rejecting a real date is as bad as accepting an invented one, and a reason that says "just cleaned" for a six-week-old or
unknown date misleads.

**Test.** For each kind (relative word, abbreviation, festival, season) in English, Hinglish and Hindi the date is kept; vague
notes in all three languages ask and say the date is unknown; "just done" survives only within 14 days.

**Not done.** A festival or season word names a time but not which year; the model's date is kept as given, then the usual checks
(not in the future, not older than three years) apply.


## D52. A clearer subtitle and four invented example notes

**What.** The page title stays "Home-service timing advisor". The line under it now reads "A concept for Urban Company. An independent
prototype, not affiliated with or endorsed by Urban Company." and nothing else on the page uses Urban Company's name, logo, colour or
font. "I only advise: I never book anything and never contact anyone." is unchanged. A row "Try an example (invented)" has four buttons
labelled English, Hinglish, Hindi and Missing detail; each only fills the note box with an invented note and makes no model call.
The note box, the character counter, the privacy sentence and the "Make my plan" path are unchanged, so an example is limited to 800
characters, has personal details removed and counts against the daily cap exactly like a typed note. The buttons are Streamlit's
standard buttons: text labels (not colour alone), the theme's own contrast, and they stack on a narrow phone screen. They are switched
off while a plan is being made.

**Why.** Visitors do not know what to type, and a non-English or incomplete example shows what the advisor does with mixed language
and missing details. The clearer subtitle states the independence more plainly.

**Test.** The page shows the new subtitle, the row and the four labels; each example fills the box with the exact text and makes no
model call and no plan; a chosen example still stops at a daily cap of zero when "Make my plan" is pressed. Existing app tests now find
"Make my plan" by its label, because the example buttons come before it.

**Not done.** I did not check the page on a real phone; the layout relies on Streamlit stacking its columns on narrow screens.

---

## D53. Repo cleanup: folders, requirements, docs voice, comments (2026-12-12)

**What.** Dated and round results moved to `mvp/eval/runs/` with a README that lists every run and score. The duplicate holdout results file was deleted after an identical hash check. The deck notes were deleted, and the first build plan moved to `docs/engine_build_plan.md` with a note that it is historical. `requirements.txt` now lists everything needed to run the engine, the MVP and the tests; Render still installs only `requirements-engine.txt` and `requirements-mvp.txt`. The README was rewritten, `docs/mvp_plan.md` now marks each feature built or not built, and the docs were put in one voice. Comments in the code were cut to the ones that explain why.

**Why.** A reader should find the results, the plan and the run commands without asking me. The README states only what I checked.

**Kept on purpose.** `mvp/tools/consistency.py` stays because a test and D26 still use it.

**Test change.** One test now clears `CLAUDE_API_KEY` first. It passed only when that variable was unset, and a clean install that loads `.env` set it.

**Not changed.** No behaviour, no numbers, no dates in earlier entries.

---

## D54. The typed note was lost on redraw, so the box starts empty and stays enabled (2026-12-12)

**What I saw.** While testing, I typed a new note and pressed "Make my plan". The page planned a sample note instead of mine.

**What I could and could not show.** I wrote a test with `AppTest` and a fake `make_plan`: set the box, press the button, check which note was planned. It passed on the old code, so `AppTest` cannot show this bug. It sets the box value directly and has no browser. The cause is therefore from reasoning, not from a failing test. While a call ran, the page was redrawn with the note box switched off, and the box's starting text was also set through session state. A switched-off box in a real browser can fall back to the stored value, which was a sample note. I could not check this in a browser, so I do not know the cause for certain. The fix removes both conditions, so a typed note has nothing left to be overwritten by.

**What I changed.**
- The note box is no longer switched off while a call runs. The buttons still are, so clicks cannot stack up.
- The box starts empty, with the placeholder "For example: sofa deep clean in September, AC serviced last summer, guests in two weeks". Only the sample buttons put text in it.
- An empty note on "Make my plan" shows the existing friendly message and makes no model call.
- The caption above the buttons now reads "Not sure what to type? Tap a sample note to fill the box. Nothing is sent until you press Make my plan." The buttons are "Sample note: English", "Sample note: Hinglish", "Sample note: Hindi" and "Sample note: unclear". They still only fill the box.

**Tests.** A test that a typed note is the one planned (it passes before and after, for the reason above), a test that the empty box gives the message and makes no call, and the page tests updated for the new labels and the empty box. 203 tests pass.

**Not done.** I have not confirmed the fix in a browser. If a typed note is still lost, the next step is to put the box and the button in one form.
