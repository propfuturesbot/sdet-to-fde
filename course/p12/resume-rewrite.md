# Rewriting your résumé: from QA to FDE terms (lessons 12.3 and 12.4)

A QA résumé lists activities: "wrote test cases", "executed regression suites". An FDE hiring manager reads
each line and asks three questions:

1. **What risk did this person find or remove?**
2. **What evidence did they produce?** A number, a tool, a report someone acted on.
3. **Who was better off?** A customer, a team, the business.

Rewrite every line so that it answers at least two of the three. The work you did is usually the same. What
changes is what you say about it.

## The pattern

> **Verb** + **what you built or found** + **the evidence** + **who it helped, by how much**

| QA phrasing | FDE phrasing |
|---|---|
| Wrote test cases for the payments API | Found and closed 14 failure modes in the payments API (retries, timeouts, duplicate charges) before launch, with a contract test suite that now gates every release |
| Executed regression testing | Cut the release regression from 3 days of manual testing to 40 minutes of automated checks, so the team could ship weekly instead of monthly |
| Participated in UAT with the client | Ran acceptance testing on site with the client's operations team; turned 30 complaints into 9 tracked requirements, 7 delivered before go-live |
| Reported bugs in JIRA | Traced a reporting discrepancy to a time-zone bug in the billing export, with a reproduction and a fix that the data team merged |
| Experience with Selenium, Postman, SQL | Remove the tool list from the bullets. Put the tools inside the sentences where you used them, and keep a short skills line at the bottom |

Rules for every line:

- **Numbers, and only true ones.** If you do not know the number, use the honest version: "from days to
  under an hour". Never invent precision. An interviewer will ask how you measured it.
- **Customer words.** "Client", "operations team", "finance", "go-live", "adoption". FDE work is judged by
  someone outside engineering.
- **No team-sized claims for individual work.** Write "I", and mean it. "Led" means you decided something.
- **Cut** "responsible for", "involved in", "helped with", "various" and "etc.".

## Before: a fictional QA résumé

> **Jordan Ellis (fictional)**
> QA Engineer
>
> **Summary**
> Detail-oriented QA engineer with 6 years of experience in manual and automated testing. Passionate about
> quality. Strong team player.
>
> **Experience**
>
> *Senior QA Engineer, Harrowgate Payments (fictional), 2022 to present*
> - Responsible for testing of the merchant onboarding platform.
> - Wrote and maintained 600+ automated tests using Pytest and Selenium.
> - Executed regression testing for bi-weekly releases.
> - Participated in UAT sessions with enterprise clients.
> - Worked with developers to resolve defects.
> - Created test plans and test reports.
>
> *QA Engineer, Bellcote Logistics (fictional), 2019 to 2022*
> - Tested REST APIs using Postman.
> - Wrote SQL queries to validate data.
> - Involved in migration of shipment data to new platform.
> - Reported bugs in JIRA.
>
> **Skills**
> Selenium, Pytest, Postman, JIRA, SQL, Jenkins, Agile, Scrum, Python, Java, Git, Docker, Jenkins

What is wrong: every bullet is an activity. There are no outcomes and no customers. "600+ tests" is a count of
work, not of value. The summary could be anyone's. The skills list repeats Jenkins.

## After: the same person, in FDE terms

> **Jordan Ellis (fictional)**
> Engineer: integrations, data correctness and test automation
>
> **Summary**
> Six years making payment and logistics systems trustworthy for the people who depend on them. I find where
> integrations and data go wrong, prove it with evidence, and build the checks that keep it from happening
> again. Recently: building and evaluating LLM applications (portfolio below).
>
> **Experience**
>
> *Senior QA Engineer, Harrowgate Payments (fictional), 2022 to present*
> - Built the contract and end-to-end test suite for merchant onboarding (Python, pytest, Playwright). It now
>   gates every release and has caught 23 integration regressions before they reached merchants.
> - Cut regression time from 2 days to 35 minutes by replacing manual runs with parallel API tests, so the
>   team moved from fortnightly to weekly releases.
> - Ran acceptance testing with three enterprise clients' operations teams. Turned their feedback into 11
>   written requirements with owners and tests; 9 shipped before go-live.
> - Traced a 0.4% mismatch between onboarding and billing records to a retry that created duplicate
>   merchants. Wrote the reproduction and the idempotency fix with the backend team.
>
> *QA Engineer, Bellcote Logistics (fictional), 2019 to 2022*
> - Owned data validation for the migration of 4 million shipment records to a new platform. My SQL
>   reconciliation found 3 classes of mismatch (time zones, duplicate customers, truncated addresses); all
>   were fixed before cut-over.
> - Built a mock of the carrier API with fault injection (timeouts, rate limits, malformed responses), so
>   the team could test failure handling without the carrier's sandbox.
>
> **Projects** (github.com/your-handle/sdet-to-fde, MIT)
> - Ticket sync service: paginated, rate-limited API to SQLite and webhooks, idempotent and resumable, with a
>   mock helpdesk that injects 10 kinds of fault.
> - Billing reconciliation: explained every difference between two systems (time zones, duplicate ids) in a
>   report written for finance.
> - LLM refund agent with human approval: a refund can never be paid twice; tested with 30 prompt-injection
>   cases and trajectory checks.
>
> **Skills**: Python, SQL (Postgres, SQLite), pytest, Playwright, FastAPI, Docker, GitHub Actions, LLM
> evaluation

## What changed, line by line

| Before | After | What it shows now |
|---|---|---|
| "Responsible for testing ..." + "600+ tests" | "Built the contract and end-to-end suite ... caught 23 regressions before merchants" | ownership; risk removed; customer impact |
| "Executed regression testing" | "Cut regression time from 2 days to 35 minutes ... weekly releases" | evidence (time); business outcome |
| "Participated in UAT" | "Ran acceptance testing with three clients ... 11 requirements, 9 shipped" | working with customers; turning complaints into requirements |
| "Worked with developers to resolve defects" | "Traced a 0.4% mismatch ... idempotency fix" | debugging across systems; a named root cause |
| "Wrote SQL queries to validate data" + "Involved in migration" | "Owned data validation for 4 million records ... 3 classes of mismatch" | the reconciliation skill FDE data work needs |
| "Tested REST APIs using Postman" | "Built a mock of the carrier API with fault injection" | thinking about failure; building tools |
| no projects | three course projects, each in one line | proof of the skills you are moving into |

The title line changed too. "QA Engineer" places you in a box. A plain description of what you do lets the
reader place you in theirs. Keep your real job titles in the Experience section. Never change a title you
held.

## A self-check before you send it

- [ ] Every bullet starts with a verb that you did (built, traced, ran, cut, owned).
- [ ] At least half the bullets have a number, and you can say how each was measured.
- [ ] At least two bullets name a customer, client or non-engineering team.
- [ ] The projects section links to a public repository, and the link works when you are logged out.
- [ ] It fits on one page (two if you have 10+ years).
- [ ] No tool appears only in the skills list. Each one is in a bullet, or it goes.
