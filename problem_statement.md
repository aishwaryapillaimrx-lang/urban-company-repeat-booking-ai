# Problem Statement: Urban Company Repeat Booking (90 Days)

> Source of truth for this project. Everything below is taken from the original case brief unless marked **[Interpretation]**. Use this file to build `docs/engine_build_plan.md`.

**Role:** Product Manager, Consumer Growth Team, Urban Company
**Repo:** urban-company-repeat-booking-ai

---

## 1. Context

A customer books a home service on Urban Company (deep clean, AC service, plumber, salon visit). The professional arrives, the job is done, the customer pays and gets on with their week. Some customers book again within a few weeks. Many do not. **The team does not know what separates the two.**

Repeat customers are central to the business: they account for about **84% of Urban Company's net transaction value**.

## 2. Business Goal and Metric

**Strategic goal:** Increase the percentage of customers who book another service within 90 days of a completed booking.

**Metric definition**
- Pick a month.
- Count every customer whose **first completed booking in that month** was in a **core category**. Each customer is counted once. That booking is the **anchor booking**.
- **Excluded:** quick-service housekeeping (InstaHelp).
- A customer "books another service" if they complete **any later booking, in any category, within 90 days** of the anchor booking.
- **Do not count:** redos, warranty claims, bookings that end in a refund.

**Metric = share of anchor customers who complete another qualifying booking within 90 days.**

## 3. The Core Challenge

- **The user problem is not given. The task is to discover it.**
- The reason must be found for customers who did or did not rebook **even when nothing went wrong with the booking**.

### Constraints on the solution
The solution **must work from the customer's side**. It **cannot**:
- offer discounts, coupons or memberships
- change pricing
- change what service professionals earn, or how they are managed

### Do NOT frame the problem as
- "Customers had a bad experience."
- "Customers need an offer to come back."

## 4. Work to Be Done (8 Parts)

### Part 1: Build an AI-Powered Discovery Engine
Build a system that analyses user feedback at scale, **before** proposing any solution.

**Allowed tools:** Claude, GPTs, agents, workflows, n8n, Zapier, Perplexity, any AI-native stack.

**Sources to analyse (public and permitted only)**
- App Store and Play Store reviews
- Review and complaint sites (Trustpilot, consumer complaint forums)
- Reddit discussions from Indian city and household communities
- Social media conversations about home services
- YouTube comments on home-service and cleaning videos
- Urban Company public shareholder letters and earnings-call transcripts
- Other public conversations about booking home services in India

**Rules:** use only sources you are permitted to access. **Do not scrape logged-in Urban Company pages or the app.**

**Questions the engine must help answer**
1. What do customers expect once a booking is complete?
2. How do they decide a home service is needed, and when?
3. Who or what do they turn to when they need the same or a different service again?
4. How do customers describe, in their own words, why they did or did not book again?
5. What do they do outside the app (local providers, neighbours, family, WhatsApp groups)?
6. What separates customers who return from those who do not, in their own accounts?
7. How do patterns differ by service category, city, household type, and how the customer first found Urban Company?
8. What unmet needs emerge consistently?

**Bias handling is required.** The workflow must show how it accounts for both:
- Public posts over-represent people who had a bad experience.
- Customers who simply never came back leave no trace.

**Depth required:** go beyond summaries and sentiment analysis. Identify, quantify where possible, and compare opportunity areas that could move the metric. Show how data is gathered, how themes are found, how insights are generated, and how quality was validated.

### Part 2: Break Down the Business Metric
Decompose "share of customers who complete another booking within 90 days" into product outcomes and user behaviours, using your own reasoning plus discovery evidence. Consider:
- Which parts can the product influence from the customer's side, and which cannot?
- How to measure each part using only what a customer can tell you or what is public.
- Does the metric behave differently by service category, city or household type?

Use the decomposition with the engine output to find the highest-potential opportunities.

### Part 3: Validate Through User Research
Choose a target segment and opportunity area, then run **5 to 6 user interviews**.

**Respondent rules**
- Completed an Urban Company booking in the **last 6 months**.
- Include people who **booked again within 90 days** and people who **did not**.
- Together cover **more than one service category**.
- **Record total bookings per respondent.**
- **Do not collect** booking screenshots, invoices, addresses, phone numbers or other personal documents.

**Cover in interviews**
- How they decided to book and how they found Urban Company
- What happened after the service and what they expected
- What other services the household has needed since, and how each was handled
- What they did when they needed something done, and who or what they turned to
- What would have made them book again, or what stopped them
- How they see home services in general: planned, reactive or avoided

### Part 4: Define the Problem
Articulate:
- Target user segment
- The scenario in the customer journey being solved
- The product outcome to influence
- The root cause
- Existing user workarounds
- Why solving it creates meaningful user value
- Why solving it makes business sense for Urban Company

Show the thinking path: **Business Metric -> Product Outcomes -> AI Discovery -> Primary Research -> Problem Definition.** Show where primary research **validated or challenged** the discovery engine's findings.

### Part 5: Build and Deploy an AI-Native MVP
Design, build and **deploy to production** an MVP that another person can use for a real task. Mentors will test it.

**Possible forms:** an in-app feature, an AI workflow, an AI agent, or a standalone experience connected to the home-services journey.

**Hard rules**
- Must **not book services**.
- Must **not message Urban Company or service professionals**.
- Must **not take any action on a customer's account** on their behalf.
- Must **not scrape Urban Company**.
- Works from what the customer provides plus public information.

### Part 6: Test the MVP with Users
Return to **at least 3 users** from the target segment. Have them use the MVP on a real task. Document what was learned and what to change in the next iteration.

### Part 7: Define Success
- Start with the business metric.
- Define metrics the solution would influence: **leading indicators** and **guardrail metrics**, each with a definition and rationale.
- Include how to measure whether the agent **chooses the right tool at the right moment**.
- Include how to know the solution is **not nudging customers toward services they do not need**.

### Part 8: Risks and Mitigation
Identify the most important risks for this specific solution and propose mitigation plans.

## 5. Deliverables

| # | Deliverable | Format | Requirements |
|---|---|---|---|
| 1 | AI Discovery Engine | Link | Publicly testable workflow, plus a 1-slide explanation inside the deck |
| 2 | Final deck | PDF | 10 slides max (see section 6) |
| 3 | Deployed AI-native MVP | Link | Publicly accessible, can be interacted with and tested |
| 4 | AI Evidence Log | One document, view access for anyone with the link | See below |

**AI Evidence Log must contain**
- Sources and volume the engine analysed
- A **golden set of about 20 items labelled by hand**, how often the engine agreed with you, and where it failed
- **2 to 3 places** where AI output was rejected or corrected, and why

## 6. Deck Guidelines (strict)

**Content the deck must communicate:** business metric decomposition, discovery engine findings, user research, chosen target segment, root cause and problem definition, solution rationale, MVP and user testing, success metrics, risks and limitations.

**Format rules**
- **10 slides maximum**, including the title slide.
- **No fellow name anywhere** in the deck.
- Each slide title states the **key message**, not a label (not "Problem").
- If using background colours, keep text readable. Choose colours that are **colour-blind safe**.
- Hyperlink supporting artefacts (survey URLs and so on) and **ensure the reader has access**. Missing access can reduce scores.
- File size under **40 MB**.
- File name format: `NL_PhonePe` style (use the company name for this case).
- **Minimum font size (strict):**
  - Google Slides or PPT: **14**
  - Figma (1920x1080 frame): **26**
  - Canva (1920x1080 frame): **22**

## 7. Constraints Summary (checklist)

- [ ] No discounts, coupons, memberships, pricing or professional-earnings changes
- [ ] Solution works from the customer's side only
- [ ] Only permitted, public data sources; no scraping of logged-in Urban Company pages or the app
- [ ] Bias from loud complainers and silent leavers is explicitly handled
- [ ] No personal documents collected from interview respondents
- [ ] MVP takes no action on any account, books nothing, messages no one
- [ ] MVP and engine are deployed and publicly testable
- [ ] Problem is not framed as "bad experience" or "needs an offer"
- [ ] 5 to 6 interviews: mix of rebookers and non-rebookers, more than one category, total bookings recorded
- [ ] 3 or more MVP test users from the target segment
- [ ] Deck: 10 slides max, no fellow name, font and colour rules met, links accessible

## 8. Evaluation Signals

**[Interpretation]** Based on the brief, work is likely judged on:
- Quality of the discovery engine, especially bias handling and validation against the golden set
- Quality of the decomposition and the link from evidence to the chosen opportunity
- Whether primary research genuinely tested the AI findings
- Whether the problem is a real behavioural root cause, not a surface complaint
- A working, deployed MVP that fits the constraints
- Sound success metrics, including tool-choice accuracy and over-nudging guardrails

## 9. Open Decisions for docs/engine_build_plan.md

**[Interpretation]** These are not defined in the brief and must be decided:
1. Discovery engine architecture (suggested: LLM extraction with a fixed schema, embedding and clustering for themes, code-based counting for quantification, optional RAG query layer)
2. Which sources are accessible and permitted, and the target volume per source
3. How silent leavers are approximated (for example, from posts about switching to local providers, plus interviews)
4. How mentors will test the engine (live input, preloaded dataset, or guided walkthrough)
5. Target segment and opportunity area (to be chosen from evidence, not decided up front)
6. MVP form and what it helps the customer do
7. Hosting and deployment for both the engine and the MVP (two separate public URLs)
8. Repo structure (suggested: `discovery-engine/`, `mvp/`, `evidence-log/`, `research/`)