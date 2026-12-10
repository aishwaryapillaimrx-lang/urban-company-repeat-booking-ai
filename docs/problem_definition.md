# Part 4: Problem definition (draft)

Status: draft for review. Built from the discovery engine (3,413 public comments, 4 sources, plus company filings) and 7 written interviews (3 rebookers, 4 non-rebookers). The D11 test could not be run as written (see "What the research did to the engine's findings").

## The chain, in one view

| Step | What we have | What it tells us |
|---|---|---|
| Business metric | Customers who book again within 90 days. Returning customers account for 84.2% of net transaction value (Q3 FY26 shareholder letter, p.17). | Repeat booking is where most of the value is. |
| Product outcomes | A returning customer needs to (1) have a need arise, (2) think of Urban Company at that moment, (3) choose it over alternatives, (4) complete the booking. | The metric breaks into steps, and different steps fail for different services. |
| AI discovery | Among the 180 main-service comments that say what the person will do, 58% say they will not return. AC 75% and repairs 74% are highest; cleaning 49% and salon 49% are lower. Only about 1 in 5 comments says anything about rebooking at all. | Repairs and AC lose customers to local providers. Most people who rebook, or forget to, never write about it. |
| Primary research | 7 interviews across salon, cleaning, pest control and repairs. All 7 rated their anchor experience 4 or 5 except one who rated a local provider 1. | The first booking was fine. Reasons for not rebooking were cost, local providers and forgetting, not a bad experience. |
| Problem definition | Below. | |

## The problem

**Segment.** Urban households that have booked a periodic household service on Urban Company (deep cleaning, pest control, AC servicing) and were satisfied, where the need returns on a cycle that nobody in the household tracks. Not the segment: people who need an emergency repair (they call a local plumber), and people booking salon visits (they decide when they see the mirror).

**Journey scenario.** A household books a deep clean and is happy with it. Weeks later the sofa looks dirty, or guests are coming, or pests reappear. The person is busy and not at home much. Nothing from the earlier booking reminds them that the need was coming back, so the moment passes. They clean it themselves in a hurry, call a local provider whose number they already have, or let it slide. When they do think of the service, nothing connects it to the last booking.

**Outcome we want.** The household books the same kind of service again within 90 days of the last one, when the need returns, without having to remember it or find someone.

**Root cause (current belief).** For household periodic services, nobody owns the "it is time again" moment. The customer's memory is the only trigger. Where a provider does own it (the salon professional who calls about a due hair spa), the provider is the one who rebooks, not Urban Company. Price is a second, separate reason that sits alongside this one.

How strong is the evidence for that? It is real but small:
- 007 said, unprompted, that they "forgot to schedule" sofa cleaning and covered the sofa with a throw before guests came. In the probed round they said they "did not know it was time" and that "a reminder" would help.
- 001's usual salon professional called them about a due service, and 001 asked for a reminder from UC.
- 002 asked for a "repeat the last order" option.
- 003 rebooks monthly because they remember themselves. 005 books when something breaks. Neither needed a reminder.
- 004 (deep cleaning) and 002 (salon) did not rebook because of cost, not forgetting.

So forgetting is one reason for some people, not the main reason for all. With 7 respondents and one unprompted case, it is a hypothesis worth testing with a cheap build, not an established cause.

**Workarounds people use today.** Remember it themselves (002, 003). A provider who calls them (001's salon). A local provider they already know (001, 004, 006, 007). Doing it themselves in a hurry (007). Covering it up (007). Not doing it (007).

**User value.** Not having to track a cycle, and getting the job done before it becomes urgent or embarrassing.

**Business case.** Returning customers are 84.2% of net transaction value, so each extra repeat booking in the household-periodic services adds to the largest source of value. The case needs one number we don't have yet: how often these services recur and how many first-time customers in this segment never rebook. Until we can estimate that from Urban Company data, we make no revenue claim. The risk is that reminders annoy people, which is why the success metrics in Part 7 need guardrails.

## What the research did to the engine's findings

**Validated**
- Repairs and AC lose customers to local providers. The engine's 74 to 75% "won't return" for repairs and AC fits interviews 001, 004, 006 and 007, who all used a local provider for plumbing or pest work.
- A bad experience is not the reason. The engine counts it as a separate thing from intent. 6 of 7 interviewees rated their anchor booking 4 or 5. The seventh (007) rated a local pest control provider 1, and that booking was not on Urban Company.
- Cost and local alternatives are real. Three of 7 raised price (001 on pest control, 002, 004), and four used a local provider for repairs or pest control (001, 004, 006, 007).

**Challenged**
- The comments are dominated by cancellations, no-shows and support complaints. None of these appeared in any interview. Either interviewees are a more satisfied group (they were screened as Urban Company users) or the comments over-represent bad moments.
- The engine cannot see forgetting. People who forget write no comment about it, which fits 87% of comments saying nothing about rebooking. The strongest finding from the interviews (007) is one the public data was unlikely to show.

**Could not be tested**
- D11 needed at least 3 household-periodic non-rebookers (AC or deep cleaning). We have 2 (004, 007). Counting 006's pest control would make 3, giving a "mixed" result at best. We report it as "not testable with this sample" and keep it as a hypothesis.

## What we are not claiming

- That bad service explains non-rebooking.
- That an offer or discount would fix it. Price came up, but it is a competing explanation, not our chosen lever.
- That the segment is large or that reminders work. The next stage tests the reminder idea cheaply.

## Candidate direction for the MVP (to decide, not decided)

The interviews point to a tool that owns the "time again" moment for household periodic services: after a booking, it says when the need is likely to return, and helps the user act on it. Of the four candidate families, the **next-need planner** fits best, and a light **service record** (what was done, when, by whom) supports it. The who-to-call helper and the after-service note stay as alternatives. The MVP cannot book, message Urban Company or professionals, act on accounts, or scrape, so it has to work as an advisor the user acts on.

## Limits

- 7 interviews, written forms, one analyst, self-reported answers.
- Participants were screened as Urban Company users, so non-users who left entirely are missing.
- Part 1 of the form asked "how do you decide it is time", so Part 1 answers on timing are partly probed.
- 006's interval since their last booking is unconfirmed.
