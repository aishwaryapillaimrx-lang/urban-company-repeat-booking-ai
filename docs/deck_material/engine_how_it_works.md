# How the engine works

*Snapshot written 2026-12-08 from the engine data (comments collected 2026-11-26 to 2026-11-27). This was moved out of the engine app so it can be reused in the deck. Numbers do not update by themselves.*

## The five steps

| Step | Size | What happens |
|---|---|---|
| 1. Collect | 3,413 comments | App store reviews, YouTube comments and Reddit threads. Public only, and each source's rules were checked. |
| 2. Read | 3,413 comments | An AI reads each comment and fills the same form: reason, what they'll do, service, mood, topics. |
| 3. Group | 2,130 comments in 9 topics | Comments with similar meaning are grouped. We named the topics and the owner corrected some. |
| 4. Count | 863 main-service comments | Code, not AI, does all the counting, and shows how many comments each number rests on. |
| 5. Check | see the Can we trust this? tab | Bias checks, who is writing, and checks against hand labels and interviews. |

## Topics we found

| Topic | Comments | Mostly from | About | Customers (share of labelled comments) |
|---|---|---|---|---|
| Short or generic comments (under 60 characters) | 1,283 | Google Play (49%) | Short comments | not labelled |
| Cancelled bookings and unhelpful bot-only support | 348 | Google Play (50%) | Customer experience | 84% |
| YouTube chatter: fraud doubts and product pricing | 199 | YouTube (70%) | Chatter, not customers | 23% |
| Water purifier/AC buyer questions and warranty | 239 | Reddit (38%) | Outside our scope | 56% |
| Reddit thread replies, links and affiliate recommendations | 262 | Reddit (76%) | Chatter, not customers | 11% |
| No-show professionals | 275 | Google Play (39%) | Customer experience | 77% |
| Praise for polite, punctual, skilled professionals | 179 | Google Play (67%) | Customer experience | 71% |
| Debate on maid labour, wages and treatment | 216 | Reddit (78%) | Outside our scope | 16% |
| Cockroach control advice and pest treatment tips | 151 | Reddit (99%) | Chatter, not customers | 28% |
| Worst-service reviews: payment taken, no customer care | 261 | Google Play (61%) | Customer experience | 82% |

About 40% of grouped comments are forum or video chatter, so only the "customer experience" topics describe what
customers go through. AI model used for reading: claude-haiku-5-5.
