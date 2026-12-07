# Deck material

Content moved out of the engine app when it was cut from ten tabs to five, so it can be reused in the deck and the
evidence document. Written 2026-12-08 from the engine data; numbers are a snapshot.

| File | What it holds | App code kept in `discovery_engine/app/retired_tabs.py` |
|---|---|---|
| `metric_breakdown.md` | The tree of what has to be true for a repeat booking | `metric_breakdown()` |
| `interviews_to_test.md` | What only interviews can answer, with an empty Result column | `interviews_to_test()` |
| `evidence_log_material.md` | AI evidence log, topics, who is writing, indirect signals | `ai_evidence_log()` |
| `engine_how_it_works.md` | The full "How it works" text and topics | `how_it_works()` |
| `answers_to_the_brief.md` | The brief's eight questions, with examples | `answers_to_the_brief()` |

The live app keeps a short "How it works" strip, a one-line version of the evidence log, and short cards for the questions.
