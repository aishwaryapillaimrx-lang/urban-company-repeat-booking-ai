# MVP plan: need-timing advisor

## What it is, in one line
A web page where someone types what home services they've had and what's coming up. The AI splits it into separate needs and, for each one, decides whether to nudge, when, and why. It gives a plan, a calendar file and a draft message. It never books, never contacts Urban Company or a professional, and never touches an account.

## Why this and not something else
- Problem (docs/problem_definition.md): for household periodic services, nobody owns the "time again" moment. Price and local providers matter at least as much.
- The MVP targets the timing slice only, for short-cycle and occasion-driven needs. It does not address price.
- Claim: it tests whether the AI's judgement is good and useful. It does not claim that people rebook more.
- Form from the brief: an AI-powered workflow, deployed as a standalone page.

## Decisions
- Text input first, because the AI's judgement is what is being tested and voice adds accuracy risk and hosting work. Voice comes after the core works.
- Model: claude-haiku-5-5 by default, chosen because it is cheap and is already used in the engine. The environment variable `MVP_MODEL` overrides it (PowerShell: `$env:MVP_MODEL = "claude-sonnet-5-5"`; unset or empty means the default). It is read on every call, named at the start and end of each eval run, and written to the `model` column of the results CSV and to the request log. The key is a secret environment variable, with a daily request cap.
- The look is my own: plain and neutral, with the line "An independent prototype, not affiliated with Urban Company". No Urban Company colours or logo, so nobody mistakes it for an official product.
- No login, no email, no account, to keep personal data out of the test.

## The real task a mentor can do in two minutes
"Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping." The page returns, for each need: act now, plan for a date, or nothing to schedule, with a reason.

## Inputs
- Typed text, up to about 800 characters. Hinglish and messy text must work.
- Optional: city (for season), household size, pets.
- Later stage: voice, turned into text, with the transcript shown for correction.

## The AI decisions (each is a logged tool choice)
1. **Split** the note into needs, each labelled cycle-based, occasion-based or reactive.
2. **Decide** for each need: `nudge_now`, `nudge_later(date)`, `skip(reason)` or `ask_followup(question)`.
3. **Explain** with a one-line reason and a confidence level.
4. **Window flag**: does the next need fall inside 90 days of the last service?
5. **Output tools**: `make_calendar_file`, `draft_message_to_self_or_family`, `link_to_public_service_page`.

## Grounding (no scraping, no made-up cycles)
- `services_cycles.json`: a small hand-made table of service types, a typical range, and the public page each came from. I fill it from public sources before launch. The app never fetches Urban Company pages at runtime.
- If the table has no range for a service, the AI says "no typical range known" and does not guess.
- Seasonal and festival context comes from a short fixed calendar I maintain (stage 3).

## What it must never do
Book, message Urban Company or professionals, log in or act on an account, scrape, store audio, store emails, or claim that a reminder will make someone rebook.

## What gets logged
Per request: time, input length, language mix, needs found, decision and tool chosen, confidence, whether the user edited anything, whether they downloaded the calendar file, and a one-tap "right / too early / too late / not needed" per need. Do not store the full input text. Delete the logs after the test period.

## How to test it
1. **Scenario set (20), labelled by me before any prompt tuning.** Mix clean and messy: Hinglish, a reactive-only note, an occasion-only note, a long-cycle service outside 90 days, a note with nothing to schedule. For each need, label nudge or skip and roughly when.
2. **Score** agreement on nudge versus skip, timing within a tolerance fixed in advance, and list every failure with a reason, as for the engine.
3. **User test (Part 6):** at least 3 people use it with a real note of their own. Record what they did, what they changed and the per-need feedback.

## Draft success metrics (Part 7)
- Leading: share of needs where the user marks the timing "right".
- Tool-choice accuracy: agreement with my labels on nudge, skip and ask-followup.
- Over-nudging rate: share of nudges marked "not needed" (guardrail; set the limit before testing).
- Guardrails: no booking or contact actions occur; response time; failed requests.
- Not claimed: any change in rebooking.

## Draft risks (Part 8)
- Cycle estimates are model judgement, not data: show source and confidence.
- Existing Urban Company annual plans may already serve this segment; check their uptake before assuming reminders add value.
- Cost and abuse on a public link: input cap, daily request cap, spending limit.
- Selection: testers are likely to be Urban Company users already.
- Voice accuracy in Indian English and Hinglish is unproven (later stage).
- Personal data: users describe their homes. Keep no raw text, no emails, no audio.

## Build stages
**Stage 1: core on text (must have)**
One page, one AI call returning structured needs, result cards with reasons, the window flag, `services_cycles.json` (empty for now), input and daily caps, logging, and tests with a fake AI response.

**Stage 2: make it testable (must have)**
Feedback buttons per need, calendar file download, copy-message button, the independent-prototype line, and a working deploy as a separate Render service with the API key as a secret.

**Stage 3: score and fix (must have)**
Run the 20 scenarios, record failures and corrections, update the evidence log.

**Stage 4: user tests (must have)**
At least 3 people, results recorded.

**Stage 5: extras (only if time allows)**
Seasonal and occasion calendar, voice input with transcript correction, shareable household plan, check-in email.

## Minimum that still satisfies the brief
Stages 1 to 4 and the paperwork: a deployed text advisor, the 20-scenario score, 3 user tests, success metrics and risks. Everything in stage 5 is optional.