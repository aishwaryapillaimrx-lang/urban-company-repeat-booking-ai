# What the interviews must test

*Snapshot written 2026-12-08 from the engine data (comments collected 2026-11-26 to 2026-11-27). This was moved out of the engine app so it can be reused in the deck. Numbers do not update by themselves.*

The comments show customers who left because something went wrong. The interviews must find out what happens to
everyone else. There is one row for every box in the metric breakdown that is not yet well supported (amber or grey).
The **Result** column is empty on purpose: fill it in after the interviews.

| Metric box | Question | Why the engine can't tell | What would count as an answer | Result |
|---|---|---|---|---|
| A need arises | How and when does a household decide it needs a service? | Only 5% of comments are about the time before booking. | People describe a trigger (season, a breakdown, a reminder) and how long before they act. |  |
| Knows Urban Company offers the service | Did they know Urban Company offers the services they needed, and how did they first find it? | Public comments almost never say. | Clear answers from most interviewees, including services they didn't know were offered. |  |
| Thinks of Urban Company when the need arises | When the need came up, did they think of Urban Company, or forget when it was due and who to call? | Customers with no problem leave no comment. This is the main idea we are testing. | At least half of the household-service customers who didn't rebook, and at least 2 people, give timing or 'who to call' as a reason. |  |
| Chooses Urban Company over a local provider, family or WhatsApp group | Where do they go instead: local provider, neighbour, family, WhatsApp group, and why? | Only 17 clear cases, and we can't tell how many more. | Named alternatives and why they were chosen. |  |
| The booking completes | When they tried to book again, did the booking go through? What got in the way? | Only 9% of comments mention cancellations or no slots, and those are complaints. | Interviewees describe a booking that failed, was cancelled or found no slot, or say none of this happened. |  |
| The first booking was acceptable (check) | Do support and refund problems really set leavers apart? | Comments say yes (41% vs 7% for support), but only among people who complained. | Quiet leavers mention them rarely or not at all. |  |
| A need arises (AC timing) | Is the AC and repairs gap about timing, not dissatisfaction? | AC servicing is seasonal; comments can't separate the two. | AC customers who didn't rebook say the need hadn't come back yet. |  |

## How we will judge it

The rule is written down before the interviews, so it can't be moved afterwards.

- **Supported:** at least half of the household-service customers who didn't rebook, and at least 2 people, give
  timing or "who to call" as a reason.
- **Not supported:** nobody raises timing or "who to call", or their main reason is the service itself or price. Then
  we rethink the segment.
- **Mixed:** one person, or only when asked directly. We report weak support and don't lock the choice.
- If fewer than 3 such customers are found, we say the test couldn't be run.
- Separate unprompted answers from answers given only when asked.
