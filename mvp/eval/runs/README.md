# Evaluation runs

Each file here is one run of the MVP advisor over one of my scenario sets. The score is how often the card's decision and date agree with my labels. It does not measure whether people rebook more.

The first 21 test notes and their labels are mine, written before any run. The 10 holdout notes and their draft labels were written with AI help; I reviewed and confirmed all 10 labels without change.

The labels are kept outside the repo. Only the notes (`mvp/eval/mvp_scenario_inputs.csv`, `mvp/eval/mvp_holdout_inputs.csv`) and the model's results are here.

## The runs

Baseline is the set of 21 notes. Holdout is the set of 10 notes. The model is `claude-haiku-5-5` (haiku) or `claude-sonnet-5-5` (Sonnet 5.5).

| File | Set | Model | What changed before this run | Decision-and-date score |
|---|---|---|---|---|
| `results_baseline_2026-12-11.csv` | baseline, 21 notes | haiku | Before any fix | 49 of 87 (56%) |
| `results_holdout_before_fixes_2026-12-11.csv` | holdout, 10 notes | haiku | Before any fix | 24 of 42 (57%) |
| `results_baseline_after_fixes.csv` | baseline, 21 notes | haiku | After the first six fixes | 59 of 87 (68%) |
| `results_holdout_after_fixes.csv` | holdout, 10 notes | haiku | After the first six fixes | 29 of 42 (69%) |
| `results_baseline_round3.csv` | baseline, 21 notes | haiku | Round 3 fixes | 63 of 87 (72%) |
| `results_holdout_round3.csv` | holdout, 10 notes | haiku | Round 3 fixes | 32 of 42 (76%) |
| `results_baseline_round4.csv` | baseline, 21 notes | haiku | Round 4 fixes | 65 of 87 (75%) |
| `results_holdout_round4.csv` | holdout, 10 notes | haiku | Round 4 fixes | 32 of 42 (76%) |
| `results_baseline_round5.csv` | baseline, 21 notes | haiku | Round 5 fixes | 66 of 87 (76%) |
| `results_holdout_round5.csv` | holdout, 10 notes | haiku | Round 5 fixes | 29 of 42 (69%) |
| `results_baseline_round5_sonnet.csv` | baseline, 21 notes | Sonnet 5.5 | Run after the Sonnet request fix. One baseline note failed in all 3 runs. | 70 of 87 (80%) |
| `results_holdout_round5_sonnet.csv` | holdout, 10 notes | Sonnet 5.5 | Run after the Sonnet request fix | 36 of 42 (86%) |
| `results_baseline_round7_sonnet.csv` | baseline, 21 notes | Sonnet 5.5 | Round 7 fixes. The invented-date rule wrongly rejected two real dates. | 78 of 87 (90%) |
| `results_holdout_round7_sonnet.csv` | holdout, 10 notes | Sonnet 5.5 | Round 7 fixes. The invented-date rule wrongly rejected two real dates. | 30 of 42 (71%) |
| `results_baseline_round8_sonnet.csv` | baseline, 21 notes | Sonnet 5.5 | Round 8, the final run | 82 of 87 (94%) |
| `results_holdout_round8_sonnet.csv` | holdout, 10 notes | Sonnet 5.5 | Round 8, the final run | 33 of 42 (79%; 93% if two arguable labels are accepted) |

The decisions behind each round are in `docs/decision_log.md`.

## How to run

Set the key for the current PowerShell window only, with a masked prompt. The key is never written to a file.

```powershell
$secure = Read-Host "API key" -AsSecureString
$env:CLAUDE_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
```

Choose the model. If `MVP_MODEL` is not set, the default is `claude-haiku-5-5`.

```powershell
$env:MVP_MODEL = "claude-sonnet-5-5"
```

Run the baseline set and the holdout set. Each note runs 3 times by default.

```powershell
python -m mvp.eval.run_scenarios --input mvp/eval/mvp_scenario_inputs.csv --output mvp/eval/runs/results_baseline_NAME.csv
python -m mvp.eval.run_scenarios --input mvp/eval/mvp_holdout_inputs.csv --output mvp/eval/runs/results_holdout_NAME.csv
```

The script will not overwrite an existing output file unless you add `--force`. `--runs N` changes the number of runs per note. `--dry-run` uses a fixed fake model, so it needs no key and costs nothing. The script prints the model name at the start and at the end.

## How to read a row

There is one row per need per run. The columns are:

| Column | Meaning |
|---|---|
| `id` | Scenario id from the input file |
| `run` | Run number for that note |
| `need` | The need the advisor found |
| `decision` | `now`, `later`, `skip` or `ask` |
| `reminder_date` | The date, for a `later` card |
| `category` | `cycle`, `repair`, `occasion`, `urgent`, `one-off want`, `unclear` or `off-topic` |
| `confidence` | `high`, `medium` or `low` |
| `reason` | The reason as the app shows it |
| `question` | The question on the card, if any |
| `assumed` | The "assumed" line, if any |
| `status` | `ok`, or the status of a failed run |
| `error` | The error class and status, and for a failed answer the reason class. Never any note text. |
| `pii_leak` | Whether personal details from the note appear in the output |
| `n_from_model` | Needs the model returned |
| `n_kept` | Needs kept by the evidence check |
| `n_dropped` | Needs dropped by the evidence check |
| `drop_classes` | Why they were dropped, as counts |
| `model` | The model used for the run |
| `n_removed_after_check` | Needs removed by a later rule |
| `removed_classes` | Why, as counts |

Older files have fewer columns. The first six runs stop at `pii_leak`. Round 4 adds the four `n_` and `drop_classes` columns. From round 5 the `model` column and the last two columns are there too.
