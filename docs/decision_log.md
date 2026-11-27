# Decision log — discovery engine (deck prep)

Rule: update this file **before every commit** that changes a model, parameter, threshold or
theme. Each entry says what we chose, what else we considered, the evidence, the cost, and
a deck pointer. Facts are from files in this repo; anything not measured is marked
*(not measured)* or *(owner to confirm)*.

Last updated: 2026-11-28 (branch `worktree-k-sweep`).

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

**Why changed:** owner decision to move to a larger multilingual model for the Hindi/Hinglish
and English mix. *(Owner to confirm the exact reason; it was decided in a session that was
killed and is not in the repo.)* e5 models need a `passage: ` / `query: ` prefix; `embed.py`
already adds it.

**Evidence that it helped (limited):** on the same 2,130 clustered rows at k=10, seed
stability (ARI) rose from 0.745 to 0.794. Silhouette fell from 0.0996 to 0.0814, but
silhouette is **not comparable across different embedding spaces**, so we do not read it as
worse. We did **not** run a head-to-head quality check (e.g. hand-judging neighbours).
Say "stability improved"; do **not** say "better themes" without that check.

**Cost / risk to state honestly:**
- **Render runtime conflict (OPEN):** the runtime must embed user queries with the *same*
  model as the corpus. e5-large is 2.1 GB; the Render free tier has 512 MB RAM
  (`implementation.md` §1). It cannot load there. Options: (a) keep e5-large for the offline
  corpus and pre-embed all queries/golden-set questions offline; (b) go back to MiniLM for
  anything that runs live; (c) use a paid tier. **Not decided.** Until it is, RAG answers
  (Phase 5+) cannot use these vectors live.
- `implementation.md` §1 still says MiniLM; update it when D1's open point is settled.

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

**Deck impact:** `deck/deck.md` previously said "18 topical clusters"; updated to 10.

---

## D3. Themes found (k = 10) and how to use them

LLM labels (Claude Sonnet 5.5), written in **one call over all clusters** with each cluster's
8 comments nearest its centroid + top tags/categories, distinct names enforced (prompt
`cluster-label-v2`). The earlier per-cluster labelling used the first 6 rows and produced
overlapping or mismatched names.

| Theme | Rows | Label | Main source | Use for customer-experience evidence? |
|---|---|---|---|---|
| T01 | 223 | Repeated booking cancellations, no human support | Google Play 59% | Yes |
| T02 | 199 | YouTube chatter: fraud doubts and product pricing | YouTube 70% | Weak (discussion) |
| T03 | 239 | Water purifier/AC buyer questions and warranty | Reddit 38%, YouTube 31% | Partly (Native product, not core) |
| T04 | 262 | Reddit thread replies, links and affiliate recommendations | Reddit 76% | No (chatter) |
| T05 | 275 | No-show professionals plus mixed city experiences | Mixed | Yes |
| T06 | 179 | Praise for polite, punctual, skilled professionals | Google Play 67% | Yes (positive) |
| T07 | 216 | Debate on maid labour, wages and treatment | Reddit 78% | No (InstaHelp, excluded from core metric) |
| T08 | 151 | Cockroach control advice and pest treatment tips | Reddit 99% | No (advice, not UC experience) |
| T09 | 261 | Worst-service reviews: payment taken, no customer care | Google Play 61% | Yes |
| T10 | 125 | Unreliable UC and useless AI support bot | Mixed | Yes |
| T00 | 1,283 | Short or generic comments (< 60 chars) | rule-based | See D4 |

**Key finding for the deck:** about 40% of the clustered rows (T02, T03, T04, T07, T08) are
forum/video discussion rather than customer experience. Embeddings group by *where text came
from* as well as by topic. The customer-experience evidence is T01, T05, T06, T09, T10.
**Do not quote T02/T04/T07/T08 as "what customers complain about."**

**Human pass still needed** before quoting any theme label on a slide (plan item).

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
