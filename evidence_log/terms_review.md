# Terms-of-use review (candidate sources)

Checked 2026-11-27. Only each site's published terms page was requested (one GET each). No
attempt was made to get around a block. This is a plain-language reading by the project,
not legal advice.

| Site | Terms page | Result |
|---|---|---|
| ConsumerComplaints.in | `/terms-conditions.html` | **Read.** See below. |
| Quora | `/about/tos` | **Not read.** HTTP 403 to a script (bot protection). Not retried or bypassed. |
| MouthShut | tried `/terms-of-use`, `/termsofuse`, `/terms`, `/terms-and-conditions` | **Not read.** HTTP 403 to a script. Real URL not located. |

## ConsumerComplaints.in — what the terms say

Searched the full text for: scrap, crawl, robot, spider, automat, bot, data mining, machine,
artificial, research, academic, non-commercial. **None appear.** There is no explicit
statement either allowing or forbidding automated collection, or research use.

Clauses that matter (quoted):

- "The Service is provided to individuals only and for personal use only."
- "Any unauthorized commercial use of the Service, or the resale of its services, is expressly prohibited."
- "...Use, download or otherwise copy, or provide ... to a person or entity that is not a Service member any directory of the Service members or other user or usage information or any portion thereof other than in the context of your use of the Service as permitted."
- "When posted to ConsumerComplaints.in messages are exposed to public view, and are made available for indexing and reproduction by third-party search engines and directories."

Reading: not an explicit scraping ban, but "personal use only" and the user-information clause
are real risks for a research dataset, and the site's own robots.txt permits crawling. This is
a grey area, not a clear yes.

## Decision status

- ConsumerComplaints.in: **not collected.** Grey terms and low expected value (candidates found were mostly payment/booking-failure complaints, which add little on the rebooking question).
- Quora, MouthShut: **not collected.** Terms unread; unverified.
- To close the gap on Quora/MouthShut: open the terms in a browser and read the clauses on automated access, copying and reuse, then record the result here.
