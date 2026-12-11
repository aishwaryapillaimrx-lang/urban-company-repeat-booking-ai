# MVP plan: need-timing advisor

Status: final. This plan was written before the build. Each feature below is marked "built" or "not built" after checking the code. The current record of choices is [`decision_log.md`](decision_log.md).

The first 21 test notes and their labels are mine, written before any run. The 10 holdout notes and their draft labels were written with AI help; I reviewed and confirmed all 10 labels without change.

## What it is, in one line
A web page where someone types what home services they have had and what is coming up. The AI model splits the note into separate needs and, for each one, decides whether to nudge, when, and why. It gives a plan of cards. It never books, never contacts Urban Company or a professional, and never touches an account.

Calendar file and draft message: not built (see "What is built").

## Why this and not something else
- Problem (`problem_definition.md`): for household periodic services, nobody owns the "time again" moment. Price and local providers matter at least as much.
- The MVP targets the timing slice only, for short-cycle and occasion-driven needs. It does not address price.
- Claim: it tests whether the AI model's judgement is good and useful. It does not claim that people rebook more.
- Form from the brief: an AI-powered workflow, deployed as a standalone page.

## Decisions
- Text input first, because the model's judgement is what is being tested and voice adds accuracy risk and hosting work.
- Model: `claude-haiku-5-5` by default, chosen because it is cheap and is already used in the engine. The environment variable `MVP_MODEL` overrides it (PowerShell: `$env:MVP_MODEL = "claude-sonnet-5-5"`; unset or empty means the default). It is read on every call, named at the start and end of each eval run, and written to the `model` column of the results CSV and to the request log. The deployed MVP uses `claude-sonnet-5-5`. The key is a secret environment variable, with a daily request cap.
- The look is my own: plain and neutral, with the line "An independent prototype, not affiliated with Urban Company". No Urban Company colours or logo, so nobody mistakes it for an official product.
- No login, no email, no account, to keep personal data out of the test.

## The real task a mentor can do in two minutes
"Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping." The page returns, for each need: act now, plan for a date, or nothing to schedule, with a reason.

## What is built

| Feature in the plan | Status |
|---|---|
| Typed note, up to 800 characters, Hinglish and messy text | Built |
| Split into needs (cycle, occasion, repair and others) | Built |
| Decision per need: now, later with a date, skip, or ask a question | Built |
| One-line reason and a confidence level | Built |
| Window flag (does the next need fall inside 90 days of the last service) | Built |
| Follow-up questions with "Update my plan" | Built |
| Request log (counts and classes only, never the note text) | Built |
| Input cap and daily request cap | Built |
| "Independent prototype" line | Built |
| Four example notes that fill the note box | Built |
| Calendar file download | Not built |
| Draft message to self or family, copy button | Not built |
| Link to a public service page | Not built |
| Feedback buttons per need ("right / too early / too late / not needed") | Not built |
| Optional city, household size and pets inputs | Not built. Household facts the note states (small children, pets, a large family) are read from the note instead. |
| Voice input | Not built |
| Seasonal and festival calendar | Not built as a calendar. Some table entries carry a seasonal target month, and occasions in the note are linked to services. |
| Logging of edits and calendar downloads | Not built, because there is no calendar file and no editing |

## Inputs
- Typed text, up to 800 characters, in English, Hindi or Hinglish. Built.
- Optional city, household size and pets: not built.
- Voice, turned into text: not built.

## The AI decisions
1. **Split** the note into needs. Built.
2. **Decide** for each need: `nudge_now`, `nudge_later(date)`, `skip(reason)` or `ask_followup(question)`. Built. The app computes dates and decides now or later from the history; the model reports what the note says.
3. **Explain** with a one-line reason and a confidence level. Built.
4. **Window flag**. Built.
5. **Output tools** (`make_calendar_file`, `draft_message_to_self_or_family`, `link_to_public_service_page`): not built. The code is restricted so that it cannot send anything or book anything, and a test checks this.

## Grounding (no scraping, no made-up cycles)
- `mvp/services_cycles.json` is filled. It has 7 services, each with a typical range and the public page it came from. The app never fetches Urban Company pages at runtime.
- Bathroom and kitchen deep cleaning rest on one source each, and the table marks their trust as low.
- If the table has no range for a service, the app says "no typical range known" and does not guess.

## What it must never do
Book, message Urban Company or professionals, log in or act on an account, scrape, store audio, store emails, or claim that a reminder will make someone rebook.

## What gets logged
Per request: time, input length, needs found, decision, confidence, status, and diagnostic counts. The full note text is never stored. Delete the logs after the test period.

## How it was tested
1. **Scenario set, labelled by me before any prompt tuning.** 21 baseline notes, mixing clean and messy: Hinglish, a repair-only note, an occasion-only note, a long-cycle service outside 90 days, a note with nothing to schedule. Plus 10 holdout notes.
2. **Score** agreement on decision and date, 3 runs per note.
3. **People test:** at least 3 people use it with a real note of their own. No results are recorded in this repo.

## Results
The runs and their scores are in [`mvp/eval/runs/README.md`](../mvp/eval/runs/README.md). The final run on `claude-sonnet-5-5` agrees with my labels on 82 of 87 decisions and dates on the baseline set (94%) and 33 of 42 on the holdout set (79%). These scores measure agreement with my labels, not whether people rebook more.

## Risks that still apply
- Cycle estimates come from public pages, not from Urban Company data. The app shows a confidence level.
- Existing Urban Company annual plans may already serve this segment. I have not checked their uptake.
- Cost and abuse on a public link: input cap and daily request cap.
- Selection: testers are likely to be Urban Company users already.
- Personal data: people describe their homes. The app removes personal details before the model call and keeps no raw text.
- Known weaknesses are listed in the README.

## Not claimed
Any change in rebooking.
