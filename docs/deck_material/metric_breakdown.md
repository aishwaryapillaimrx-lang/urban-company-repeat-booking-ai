# Metric breakdown: what has to be true for a repeat booking

*Snapshot written 2026-12-08 from the engine data (comments collected 2026-11-26 to 2026-11-27). This was moved out of the engine app so it can be reused in the deck. Numbers do not update by themselves.*

The metric is *a second booking within 90 days of a completed booking*.

**Repeat within 90 days** = a need arises × the customer knows Urban Company offers the service × the customer thinks of
Urban Company when the need arises × the customer chooses it over a local provider, family or a WhatsApp group × the
booking completes.

**Underneath all of these:** the first booking was acceptable.

Every link has to hold. In the app the boxes were coloured by evidence: green = well supported, amber = partial,
grey = unknown. Each box also carries a symbol and a word, so colour is never the only signal.

| Box | How well supported by public comments | Can the product influence this? | How we'd measure it |
|---|---|---|---|
| A need arises | ? Unknown | **Partly**: we can't create a need, but can help people notice one coming | Interviews: what set off the last need, and how long since the one before. |
| Knows Urban Company offers the service | ? Unknown | **Yes**: by showing what is offered, without any offer or discount | Interviews: which services they thought Urban Company offers. Public: 'didn't know they do this' comments. |
| Thinks of Urban Company when the need arises | ◐ Partial | **Yes**: a customer-side reminder or plan can bring it to mind | Interviews: what they thought of first. MVP test: did they come back at the right moment. |
| Chooses Urban Company over a local provider, family or WhatsApp group | ◐ Partial | **Partly**: we can help people compare, but can't change price | Interviews: who they called and why. Public: 181 comments mention local options (17 clear cases). |
| The booking completes | ◐ Partial | **Partly**: we can help plan around busy slots; supply is out of scope | Public: 9% of comments mention cancellations or no slots. Interviews: did it go through, and what got in the way. |
| The first booking was acceptable | ✔ Well supported (complaint-driven churn only) | **No**: that is service quality, outside a customer-side solution | Public: comments about quality and behaviour. Interviews: how they describe the first visit. |

## Notes for the deck

- The first booking being acceptable is well supported only for complaint-driven churn, because public comments are
  mostly complaints.
- The brief rules out discounts, price changes and changes to how professionals are managed, so the product can only
  act on links marked **Yes** or **Partly**.
- The two grey boxes (a need arises, knows the service is offered) have no field in the comment data. Interviews are the
  only way to fill them.
- "How we'd measure it" uses only what a customer can tell us or what is public.
