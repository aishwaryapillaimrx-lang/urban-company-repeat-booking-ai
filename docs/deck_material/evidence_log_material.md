# AI evidence log: material for the deck and the evidence document

*Snapshot written 2026-12-08 from the engine data (comments collected 2026-11-26 to 2026-11-27). This was moved out of the engine app so it can be reused in the deck. Numbers do not update by themselves.*

"Not measured" means nobody has measured it yet. "About" marks a small hand check, not a full test.

## 1. The AI evidence log, step by step

| Step | Status | What the AI did | Model and prompt | Sample size | What a human checked | Agreement or accuracy | What was corrected | Known failure modes |
|---|---|---|---|---|---|---|---|---|
| Collect | Done | No AI reads comments here. Scripts and official APIs collect them; a search service was used only to find Reddit thread links. | None | 3,413 comments from 4 sources (company filings kept apart) | I saved each Reddit thread by hand from my own browser and typed in 463 App Store reviews. Each source's rules were checked and logged. | Not applicable (no AI) | Reddit text was HTML-escaped in 143 of 511 early rows; fixed and re-read. A tagged Excel of reviews was not used because its labels came from star ratings. | Google Play (38% of the data) comes from an unofficial scraper. Trustpilot and X were left out. Reddit coverage is uneven and captured by hand. |
| Read | Done | Filled the same form for every comment: reason, what they'll do, service, mood, topics, confidence. | claude-haiku-5-5; prompt extract-v3 | 3,413 (all comments) | Checked against hand labels on 20 comments (see the last row). | See the last row | The form had no 'who is writing' field, so a separate step was added (see Check). Service is taken from the comment's own words where possible and flagged when it comes from the thread. | 44% of comments name no service, 87% say nothing about rebooking, and 44% of readings carry a low confidence score from the model itself. |
| Group | Done | Grouped comments by meaning and wrote a name for each group. | intfloat/multilingual-e5-large (10 groups); names by claude-sonnet-5-5, prompt cluster-label-v2 | 2,130 comments of 60+ characters; 1,283 short comments not grouped | I rated 133 of 160 sample comments. | Sampled comments that fit their topic: 6 to 16 of 16 per topic (lowest: the no-show topic, 6 of 16) | Two topics merged into one; one topic renamed. I confirmed two topics as chatter, not customer experience. | Groups follow where a comment came from as well as what it says. About 40% of grouped comments are forum or video chatter. InstaHelp and worker comments leak into customer topics. |
| Count | Done | None. Code does all the counting, using fixed rules, including plain word patterns for repeat and stopping wording. | None (fixed rules in code) | 863 main-service comments; 436 comments say what they'll do; 193 of them on main services | I approved the definition. Every indirect-signal match among main-service comments was read by hand (11 rows). | Indirect signals about 55–60% right (about 6 right, 4 wrong, 1 unclear of 11) | Two indirect signals dropped after spot-checks: long customer tenure and the 'switching local' tag. Wording rules were tightened after they matched app bugs and product attempts. | Only about 1 in 5 main-service comments says what the person will do. Reddit is 55% of main-service comments. Pest control can't be ranked. |
| Check · who is writing | Done | Labelled who wrote each comment: customer, worker, would-be worker, would-be customer, just commenting, unclear. | claude-haiku-5-5; prompt respondent-role-v2 | 2,130 comments labelled; 1,283 short comments not labelled | Read every worker and would-be-worker label. | Worker label about 15 of 16 right in the first read; incomplete (2 of 4 known ex-employee comments caught) | The first version called would-be customers would-be workers (about 12 of 26 wrong). Adding a would-be-customer label fixed it. | Misses workers whose status is only implied. Customer and bystander labels were not spot-checked. |
| Check · interviews | In progress | None. | None | 5 to 6 interviews planned | Interviews test whether the engine's findings hold, using a rule written before they started. | Not measured (in progress) | Not yet. | Small sample; customers who didn't rebook are hard to find. |
| Check · hand-label accuracy | Done | Compared the AI's reading with 20 comments labelled by hand. | claude-haiku-5-5, prompt extract-v3; roles by prompt respondent-role-v2 | 20 comments, drawn with a fixed seed (20261208), stratified by source, the AI's rebooking label and service | I labelled them without seeing the AI's answer, then corrected my labels in a second pass. Both versions are kept. | What they say they will do: 16 of 20 agreed on the blind pass, 19 of 20 after correction. Service named: 14 of 20 on both. Who is writing: 5 of 18 on the blind pass, 11 of 18 after correction (comments the role tagger covered). These figures show the kinds of errors, not an accuracy rate for all 3,413 comments. | The blind pass treated bad service as "will not use again" and labelled six customers as "prospective customer". Both go against the engine's definitions, so I corrected them in the second pass. | The sample over-represents rare labels, and one person labelled it. |

## 2. Topics found

Comments of 60 or more characters were grouped by meaning; short comments are not grouped. About 40% of grouped
comments are forum or video chatter, so only the "customer experience" topics describe what customers go through.

| Topic | Comments | Mostly from | About | Customers (share of labelled comments) |
|---|---|---|---|---|
| Short or generic comments (under 60 characters) | 1,283 | Google Play (49%) | Short comments | not labelled |
| Cancelled bookings and unhelpful bot-only support | 348 | Google Play (50%) | Customer experience | 84% |
| YouTube chatter: fraud doubts and product pricing | 199 | YouTube (70%) | Chatter, not customers | 23% |
| Water purifier/AC buyer questions and warranty | 239 | Reddit (38%) | Outside my scope | 56% |
| Reddit thread replies, links and affiliate recommendations | 262 | Reddit (76%) | Chatter, not customers | 11% |
| No-show professionals | 275 | Google Play (39%) | Customer experience | 77% |
| Praise for polite, punctual, skilled professionals | 179 | Google Play (67%) | Customer experience | 71% |
| Debate on maid labour, wages and treatment | 216 | Reddit (78%) | Outside my scope | 16% |
| Cockroach control advice and pest treatment tips | 151 | Reddit (99%) | Chatter, not customers | 28% |
| Worst-service reviews: payment taken, no customer care | 261 | Google Play (61%) | Customer experience | 82% |

## 3. Who is writing (role labelling)

2,130 of 3,413 comments were labelled; the 1,283 short comments were not.

| Who is writing | Comments | Share of labelled |
|---|---|---|
| Customer | 1,132 | 53.1% |
| Bystander | 752 | 35.3% |
| Would-be customer | 121 | 5.7% |
| Unclear | 89 | 4.2% |
| Worker | 21 | 1.0% |
| Would-be worker | 15 | 0.7% |

By topic:

| Topic | Labelled | Customers | Just commenting | Would-be customers | Workers or would-be workers |
|---|---|---|---|---|---|
| Cancelled bookings and unhelpful bot-only support | 348 | 84% | 11% | 3% | 3 |
| YouTube chatter: fraud doubts and product pricing | 199 | 23% | 47% | 10% | 24 |
| Water purifier/AC buyer questions and warranty | 239 | 56% | 26% | 15% | 0 |
| Reddit thread replies, links and affiliate recommendations | 262 | 11% | 67% | 10% | 1 |
| No-show professionals | 275 | 77% | 15% | 5% | 4 |
| Praise for polite, punctual, skilled professionals | 179 | 71% | 22% | 1% | 1 |
| Debate on maid labour, wages and treatment | 216 | 16% | 76% | 3% | 2 |
| Cockroach control advice and pest treatment tips | 151 | 28% | 70% | 2% | 0 |
| Worst-service reviews: payment taken, no customer care | 261 | 82% | 13% | 0% | 1 |

Checks: every worker and would-be-worker label was read by hand; about 15 of 16 read as correct in the first read.
Recall is incomplete: 2 of 4 known ex-employee comments were caught. The first version called would-be customers
would-be workers (about 12 of 26 wrong); adding a would-be-customer label fixed it. Taking out every comment that isn't
from a customer moves no service's result by more than 5 points.

## 4. Indirect signals about rebooking

Two ways of counting people who say whether they will book again, on the five main services (service named in the
comment itself):

**Only what people say they'll do**

| Service | Comments with a signal | Won't return | Likely range | Share who say anything about it |
|---|---|---|---|---|
| AC / appliance | 44 | 75% | 61% to 85% | 29% |
| Repairs / handyman | 27 | 74% | 55% to 87% | 25% |
| Cleaning | 47 | 49% | 35% to 63% | 19% |
| Salon / beauty / wellness | 35 | 49% | 33% to 64% | 28% |
| Pest control | 27 | 41% | 25% to 59% | 12% |
| All core | 180 | 58% | 50% to 65% | 21% |

**What they say, plus wording about stopping or repeating**

| Service | Comments with a signal | Won't return | Likely range | Share who say anything about it |
|---|---|---|---|---|
| AC / appliance | 45 | 73% | 59% to 84% | 30% |
| Repairs / handyman | 30 | 70% | 52% to 83% | 28% |
| Cleaning | 51 | 45% | 32% to 59% | 20% |
| Salon / beauty / wellness | 36 | 47% | 32% to 63% | 29% |
| Pest control | 29 | 38% | 23% to 56% | 12% |
| All core | 191 | 55% | 48% to 62% | 22% |

Adding the behaviour wording changes no service's result by more than 4 points and changes no ranking. Reading every
behaviour-wording match by hand (11 rows): about 6 right, 4 wrong, 1 unclear, so about 55-60% right. Treat it as
colour, not measurement. Two other indirect signals were tested and dropped: long customer tenure, and the "switching
local" tag.

*(In the project's decision log the first count is called "Tier A" and the second adds "Tier B".)*
