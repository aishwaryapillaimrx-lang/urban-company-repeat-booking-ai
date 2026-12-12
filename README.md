# Urban Company: repeat booking within 90 days

This repo is a case study on why Urban Company customers do or do not book another service within 90 days. It has a discovery engine that shows what public comments support, and an MVP that tells a person when a home service is due again.

## Links

| What | Where |
|---|---|
| Live discovery engine | https://uc-discovery-engine-p62z.onrender.com |
| Live MVP | https://uc-repeat-booking-mvp.onrender.com |
| AI Evidence Log | https://docs.google.com/document/d/1Hcps3hU6kbLSQFWkMQdUQKlWriYpn0BI8gz-MvT5Xeg/edit?usp=sharing |

## Folders

| Folder | What is in it |
|---|---|
| [`discovery_engine/`](discovery_engine/) | The Streamlit engine and the pipeline that built its data |
| [`mvp/`](mvp/) | The home-service timing advisor (Streamlit app, rules, cycle table) |
| [`mvp/eval/`](mvp/eval/) | Test notes and the script that scores the advisor |
| [`docs/`](docs/) | Decision log, problem definition, MVP plan, deck notes |
| [`research/`](research/) | Screener, interview guide, coded interview answers |
| [`evidence_log/`](evidence_log/) | Source access records and hand-check workbooks |
| [`tests/`](tests/) | Tests for the engine and the MVP |

## What the MVP does

A person types a short note about the home services they have had. The MVP says whether a reminder would help and when. It only advises. It never books a service, never contacts anyone and never saves the note. The request log keeps counts only.

Try it: the page has four sample-note buttons (English, Hinglish, Hindi, and one with a missing detail). Each button only fills the note box. Then press "Make my plan".

### How a request flows through the MVP

```mermaid
flowchart TD
    A["Typed note"] --> B["Length check"]
    B --> C["Personal details removed"]
    C --> D["Daily cap check"]
    D --> E["Model splits the note into needs, each with a quote"]
    E --> F["Code checks each quote against the note"]
    F --> G["Code decides now, later, skip or ask and computes dates"]
    G --> H["Plan cards, each with a reason"]
    H -.-> I["Never books or contacts anyone"]
```

### How the discovery engine works

```mermaid
flowchart TD
    A["Public sources: Google Play, App Store, Reddit, YouTube"] --> B["Collected comments"]
    B --> C["Model reads each comment into fixed fields"]
    C --> D["Embeddings group comments into themes"]
    D --> E["Code counts and compares"]
    F["Company filings: curated facts"] --> G
    E --> G["Committed data files"]
    G --> H["Streamlit tabs"]
```

## Run it on your computer

Python 3.11 or newer. One setup for everything:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Engine (needs no key):

```powershell
streamlit run discovery_engine/app/engine_app.py
```

MVP. Set the key for this window only, with a masked prompt. Never put it in a file:

```powershell
$secure = Read-Host "API key" -AsSecureString
$env:CLAUDE_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
streamlit run mvp/app/mvp_app.py
```

Tests (no key needed):

```powershell
python -m pytest -q
```

Evaluation run (details in [`mvp/eval/runs/README.md`](mvp/eval/runs/README.md)):

```powershell
python -m mvp.eval.run_scenarios --dry-run --output mvp/eval/results.csv --force
python -m mvp.eval.run_scenarios --input mvp/eval/mvp_scenario_inputs.csv --output mvp/eval/runs/results_baseline_NAME.csv
```

The first command uses a fake model and costs nothing. The second calls the real model.

Rebuilding the engine data from scratch needs `requirements-prep.txt` and a private `.env` with API keys. That file is never committed. `.env.example` lists the names.
The embedding vectors are not committed; `discovery_engine/cluster/embed.py` regenerates them.

## Configuration

| Setting | What it does | Where it is set |
|---|---|---|
| `CLAUDE_API_KEY` | Key for the MVP's model calls | Render dashboard (secret); locally an environment variable |
| `MVP_MODEL` | Model the MVP uses. Default `claude-haiku-5-5`. The deployed MVP uses `claude-sonnet-5-5`. | Environment variable. On Render, set in `render.yaml`. |
| `MVP_DAILY_LIMIT` | Model requests allowed per day. 300 on Render. | `render.yaml` |
| `PYTHON_VERSION` | Python version for both Render services. 3.11.9. | `render.yaml` |

## Evaluation results

The MVP was run on 21 baseline notes and 10 holdout notes, 3 runs each. The score counts how often the card's decision and date agree with my labels.

| Set | First run (haiku, before any fix) | Final run (Sonnet 5.5) |
|---|---|---|
| Baseline, 21 notes | 49 of 87 (56%) | 82 of 87 (94%) |
| Holdout, 10 notes | 24 of 42 (57%) | 33 of 42 (79%; 93% if two arguable labels are accepted) |

These scores measure agreement with my labels, not whether people rebook more. Every run and what changed is in [`mvp/eval/runs/README.md`](mvp/eval/runs/README.md).

## Deploying to Render

`render.yaml` creates two free web services from the same branch.

- `uc-discovery-engine` installs `requirements-engine.txt` and needs no secrets.
- `uc-repeat-booking-mvp` installs `requirements-mvp.txt` and needs the secret `CLAUDE_API_KEY`, entered in the Render dashboard. `render.yaml` sets `MVP_MODEL` to `claude-sonnet-5-5` and `MVP_DAILY_LIMIT` to 300.

The daily counter lives on Render's temporary disk, so a restart resets it. Free services sleep after inactivity, so the first visit can take about a minute.

## Known limits

- A note with toddlers or pets gets the normal sofa cycle, not a shorter one, because no source gives a number.
- The invented-date check reads the whole note. In a note with several services, one service's month can make another service's invented date look supported.
- Questions are in English, even for Hindi and Hinglish notes.
- A chit-chat message that contains a home word gets a clarifying question, not a refusal.
- The cycle table has no entry for some services. Bathroom cleaning and kitchen cleaning rest on one source.

## Documents

| Document | What it is |
|---|---|
| [`problem_statement.md`](problem_statement.md) | The original case brief |
| [`docs/problem_definition.md`](docs/problem_definition.md) | The problem as I defined it |
| [`docs/mvp_plan.md`](docs/mvp_plan.md) | What the MVP is, what is built and what is not |
| [`docs/decision_log.md`](docs/decision_log.md) | Every choice and why |
| [`docs/engine_build_plan.md`](docs/engine_build_plan.md) | Historical plan for the engine build |
| [`docs/deck_material/`](docs/deck_material/) | Metric breakdown and other tab content moved out of the engine |
| [`research/`](research/) | Interview screener, guide and coded answers |
| [`evidence_log/`](evidence_log/) | Source access log, terms review, hand-check workbooks |

## Licence

MIT. See [`LICENSE`](LICENSE).
