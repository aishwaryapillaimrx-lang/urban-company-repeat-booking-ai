# Interview guide (draft, 2026-12-03)

About 45 minutes, one respondent at a time. It covers every prompt in `problem_statement.md` Part 3
and feeds the falsification test in `docs/decision_log.md` D11.

## Rules for the interviewer

1. **Do not name the hypothesis** ("do you forget when to rebook?") before the respondent has had the
   open question. Leading questions would make the test meaningless.
2. **Ask open first, probe second, and write down which one it was.** For the D11 test, the same answer
   counts differently if it came unprompted or only after a probe.
3. Ask for **specific recent events**, not general opinions ("tell me about the last time...").
4. Do **not** raise discounts, coupons, memberships or prices. If the respondent raises price, record
   it and ask what they did, but do not steer toward it. (Solutions are out of scope; the brief bans
   framing around offers.)
5. Do not ask for screenshots, invoices, addresses, phone numbers or booking IDs. If offered, decline.
6. Silence is fine. Wait a few seconds before the next question.
7. Record the **total number of bookings** and who made each one (questions in section 7).

## 0. Opening (3 min)

- Thank them. Explain the aim: understanding how households deal with home services, not testing them
  and not selling anything.
- Confirm: audio recorded only for notes and deleted afterwards; they can skip any question or stop at
  any time; nothing identifying goes in the write-up; no documents needed.
- Ask for verbal consent to record.

## 1. Household and who books (5 min)

- Tell me about your home: who lives there, and how things like repairs and cleaning get sorted out.
- Who usually deals with that? Does it change?
- Does anyone else in the household book services too?

*Why:* D8 (household booker). Note whether the person who answers is the one who booked.

## 2. Home services in general (5 min)

- Think of services like AC servicing, deep cleaning, pest control, plumbing. Which of these do you
  plan ahead, which do you only deal with when something goes wrong, and which do you avoid?
- Give me an example of each.
- How do you decide it is time to do one?

*Why:* Part 3's "planned, reactive or avoided"; engine question 2 (how people decide a service is needed).

## 3. The anchor booking (8 min)

Use the first booking they completed in the last 6 months.

- How did you come to book it? What happened just before?
- How did you find Urban Company? Did you consider anything else?
- Walk me through what happened from booking to the professional leaving.
- What did you expect to happen after the service was done? Did anything happen?
- How did you feel at the end?

*Why:* Part 3 prompts one and two; engine question 1 (expectations after completion).

## 4. What came next (10 min) — the core of the test

- After that booking, what other home needs came up in your household? Tell me about each.
- For each one: what did you do, who did you turn to, and why that person or service?
  (Listen for: local providers, neighbours, family, WhatsApp groups, other apps.)
- Did you book on Urban Company again? If yes: what led you to it? If no: what happened instead?

**Open question, then silence:**

- **When you did not book again, what would you say was the reason?** (Write down exactly what they say,
  and mark **UNPROMPTED**.)

**Only after they have answered, probe each of these, marking **PROBED** if the answer first appears here:**

- Was there a moment you thought "I should do that again"? When, and what happened?
- How did you know it was time? Who reminded you, if anyone?
- When the need came up, how did you decide who to call?
- Did you think of Urban Company at that moment? If not, what did you think of?

*Why:* the D11 hypothesis (timing, or not knowing who to call). Keep unprompted and probed answers apart.
Also engine questions 3 and 5 (who or what they turn to; what they do outside the app).

## 5. What would have made the difference (5 min)

- Looking back, what would have made it easier to get that second thing done?
- Anything that stopped you from booking again?
- Was there anything, for the services you did not book again, that went wrong? (Ask this late and
  neutrally, so we can separate "nothing went wrong" cases.)

*Why:* Part 3's last prompts; the brief wants reasons for customers where nothing went wrong.

## 6. Contrast (3 min, if time and if they used a personal service)

- For something like a salon or grooming visit, how does deciding to rebook differ from the household
  services we discussed?

*Why:* the personal-service comparison in D8 and the "same problem?" check in D11.

## 7. Facts to confirm before closing (3 min)

- In the last 6 months, how many completed bookings in total? Which services, and who in the
  household made each one?
- Did the second booking, if any, happen within about 3 months of the first? (Re-check the screener
  answer; correct the tracking sheet if memory has changed it.)

## 8. Close (2 min)

- Anything we did not ask that you think matters?
- Thank them. Remind them about deletion of the recording.

---

## Capture sheet (fill straight after each interview, within the hour)

| Field | Notes |
|---|---|
| Respondent code | |
| Anchor service and months ago | |
| Total bookings (6 mo), who booked each | |
| Rebooked in 90 days (confirmed) | |
| Slot (A / B / C, see screener) | |
| Reason for not rebooking, **unprompted** (verbatim) | |
| Timing or "who to call" raised? | unprompted / probed / no |
| Main reason in their own view | |
| Who or what they turned to instead | |
| Anything that went wrong (late question) | |
| Two best quotes | |
| Surprises | |

## After the interviews

1. Fill the D11 test from the capture sheets, counting **only slot A respondents** (household periodic
   service, did not rebook), and report unprompted and probed separately.
2. Write down where interviews **validated or challenged** the engine (Part 4). Engine claims to test:
   - public posts over-represent complaints, so silent leavers differ from what the reviews say (D7);
   - AC and repairs show the weakest stated rebooking (D7); did respondents give need-cycle or
     household reasons rather than service problems? (D8)
   - reminder and timing themes are rare in public data (2.2%); are they common here?
3. Add the result as D12 in `docs/decision_log.md` before changing the segment or committing.
