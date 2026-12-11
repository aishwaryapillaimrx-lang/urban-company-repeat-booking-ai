# Screener as a Google Form (build sheet, draft 2026-12-03)

Build this form exactly as written. It implements `research/screener.md`. Question types are the
Google Forms names. "Required" means the Required toggle is on.

## Form settings

| Setting | Value | Why |
|---|---|---|
| Title | Home services study: a quick eligibility check | Neutral; does not name Urban Company's problem |
| Collect email addresses | **Off** | We ask for an email only at the end, and only for people who pass |
| Limit to 1 response | **Off** (no sign-in) | Avoids forcing a Google login |
| Allow response editing | Off | |
| File upload questions | **None** | No screenshots or documents (brief, Part 3) |
| Show progress bar | On | |
| Shuffle question order | Off | The logic below depends on order |
| Confirmation message | "Thank you. If your answers match what we are looking for, we will contact you within a few days. If you do not hear from us, it is only because we already have enough people with a similar profile." | One message shows to everyone, so it does not reveal who failed which gate |
| Responses | Link to a Google Sheet (private, only I have access) | Needed for the tracking sheet below |

## Section 1: About this study

**Description (paste as is):**
> I am a product management student studying how households deal with home services such as AC
> servicing, cleaning and salon visits at home. This is not a sales call and I am not selling anything.
> This form takes about 3 minutes. Based on your answers I may invite you to a 40 to 45 minute call.
> I will never ask for screenshots, invoices, your address or your phone number.

| # | Question | Type | Required | Options |
|---|---|---|---|---|
| C1 | I understand this is a research study and agree to answer these questions. | Multiple choice | Yes | **Yes, I agree** → Go to next section. **No** → **Submit form** |

## Section 2: A few quick checks

| # | Question | Type | Required | Options and logic |
|---|---|---|---|---|
| Q1 | Are you 18 or older and living in India? | Multiple choice | Yes | **Yes** → next question. **No** → **Submit form** |
| Q2 | In the last 6 months, did you book a service on Urban Company that the professional completed? | Multiple choice | Yes | **Yes** → next. **No** → **Submit form** |
| Q3 | Do you currently work, or have you ever worked, for Urban Company (as a professional, partner or employee), or do you work in market research? | Multiple choice | Yes | **No** → next. **Yes** → **Submit form** |
| Q4 | Did any of those bookings include at least one of these: AC service or repair, cleaning, pest control, plumber / electrician / carpenter, or a salon, beauty or massage service at home? | Multiple choice | Yes | **Yes** → next section. **No** → **Submit form** |

(In Google Forms, set these branches with "Go to section based on answer" on each question. Branching
only works on Multiple choice and Dropdown, which is why these are not checkboxes.)

## Section 3: Your bookings

| # | Question | Type | Required | Options |
|---|---|---|---|---|
| Q5 | Which of these did you book in the last 6 months? Tick all that apply. | Checkboxes | Yes | AC service or repair; Cleaning (deep or regular); Pest control; Plumber, electrician or carpenter; Salon, beauty or massage at home; Water purifier or smart-lock products; Maid or quick housekeeping; Other |
| Q6 | Think of the **first** booking you completed in the last 6 months. About how long ago was it? | Multiple choice | Yes | Less than 3 months ago; 3 to 4 months ago; 5 to 6 months ago |
| Q7 | Which service was that first booking? | Dropdown | Yes | AC service or repair; Cleaning (deep or regular); Pest control; Plumber, electrician or carpenter; Salon, beauty or massage at home; Water purifier or smart-lock products; Maid or quick housekeeping; Other |
| Q8 | After that first booking, did you complete **another** booking, for any service, within about 3 months? Please do not count a redo, a warranty visit or a booking that ended in a refund. | Multiple choice | Yes | **Yes**; **No**; **It has been less than 3 months, so it is too soon to say**; **Not sure** → **Submit form** |
| Q9 | In total, how many bookings did you complete in the last 6 months? | Dropdown | Yes | 1; 2; 3; 4; 5; 6 or more |

Note: Q5 is a checkbox, so it cannot end the form by itself. Q4 already filters out people with no
core service. Anyone whose Q7 is **Water purifier or smart-lock products** or **Maid or quick
housekeeping** is out of the core segment (D6); you remove them when reviewing the sheet, not in the
form, because one question cannot branch on a value from another.

## Section 4: Your household

| # | Question | Type | Required | Options |
|---|---|---|---|---|
| Q10 | Who lives in your home? | Multiple choice | Yes | I live alone; With my partner; With my family (parents, children, others); With flatmates; Other |
| Q11 | Who usually books home services in your household? | Multiple choice | Yes | Mostly me; Mostly someone else; It varies |
| Q12 | Do you own or rent your home? | Multiple choice | Yes | Own; Rent; Other |
| Q13 | Which city do you live in? | Dropdown | Yes | Bengaluru; Delhi NCR (Delhi, Gurugram, Noida, Ghaziabad); Mumbai (incl. Thane, Navi Mumbai); Hyderabad; Pune; Chennai; Kolkata; Other city |

(City only, never an address or locality.)

## Section 5: Next steps

**Description:**
> If you are invited, the call is 40 to 45 minutes and will be recorded for note-taking only. The
> recording is deleted afterwards. You can skip any question or stop at any time.

| # | Question | Type | Required | Options |
|---|---|---|---|---|
| Q14 | Are you comfortable with a 40 to 45 minute call, recorded for my notes only? | Multiple choice | Yes | Yes; No → **Submit form** |
| Q15 | Which days and times could you usually talk? Tick all that apply. | Checkboxes | Yes | Weekday mornings; Weekday evenings; Saturday; Sunday |
| Q16 | An email address where I can reach you to arrange a call. | Short answer (response validation: **Email**) | Yes | (no options) |

No phone number is asked for (brief, Part 3). Q16 is the only identifying field. After the interviews
are booked, delete the email column and keep only the respondent code.

## After the form: the response sheet

1. Add a column **Code** (R1, R2, ...) next to each response you accept. Never use the email as an ID.
2. Add the columns **Slot** and **Notes**. Fill Slot from these rules (the same grid as `screener.md`):
   - **A**: Q7 is AC, Cleaning, Pest control or Plumber/electrician/carpenter, and Q8 is **No**.
   - **B**: same Q7 values, and Q8 is **Yes**.
   - **C**: Q7 is Salon, beauty or massage (either Q8 answer).
   - **Hold**: Q6 is "Less than 3 months ago", or Q8 is "too soon to say" (outcome not yet observable).
   - **Reject**: Q7 is Water purifier or smart-lock products, Maid or quick housekeeping, or Other.
3. Check you will reach **3 in slot A** (the D11 test needs them), 1 to 2 in slot B and 1 in slot C.
   If slot A fills slowly, share the form again with the wording "tried Urban Company once".
4. Move the email into a separate scheduling sheet and delete it from the response sheet before
   sharing any results.
5. Confirm the outcome again at the start of the interview (guide, section 7). Memory can change it.

## Checks before you share the link

- Open the form in an incognito window and test every branch: C1 No, Q1 No, Q2 No, Q3 Yes, Q4 No,
  Q8 Not sure, Q14 No. Each should end at the confirmation message with no further questions.
- Test the full pass path and check a row lands in the sheet.
- Confirm there is no file upload question and email collection is off.
- Read the intro aloud: it must not mention repeat booking, 90 days, or what we expect to find.

## Open points for you to decide

- **Email as the contact:** I chose email because the brief bans phone numbers. If you prefer to
  recruit only through your own network, you can drop Q16 and schedule outside the form.
- **City list:** adjust to where your recruits live.
- **Q8 wording:** "within about 3 months" is looser than the brief's exact 90 days, because people
  cannot recall exact days. The interview re-checks it.
