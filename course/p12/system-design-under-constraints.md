# System design under constraints (lesson 12.11)

In a general system design interview, you are asked to design something that scales. In an FDE design
interview, you design something that a particular customer is allowed to run. Their rules (where data may go,
what they can spend, what their security team signs off) remove most of the options before you draw a box.
Start from the rules, not from the architecture you know best.

## The method

1. **List the constraints and sort them.** *Hard*: break one and the project stops (law, contract, security
   policy). *Soft*: a preference you can trade (latency, a favourite cloud). Ask which is which. Customers
   often state soft preferences as rules.
2. **Cross out options.** Say which choices each hard constraint removes. What is left is your design space,
   and it is usually small.
3. **Draw the request path,** and for each box say where it runs and what data it holds.
4. **Show where each constraint is enforced,** and in what: code, infrastructure policy, or process. A
   constraint enforced only in a document breaks during the first outage.
5. **Cost it,** with the arithmetic on the board, and say what stops the cost from growing past the budget.
6. **Walk the failure paths.** For each dependency: what happens when it is down, slow or wrong? The safe
   answer is usually "a person does it the way they do today".
7. **Say how you will know it works:** an evaluation before launch, measures during a pilot, and a go/no-go
   agreed in advance.

## Worked example: case-note summaries on an air-gapped network

*The prompt:* a fictional regional benefits agency wants caseworkers to get a one-paragraph summary of a
claimant's case history (often 200 pages of notes) when they open a case. The constraints:

- the case system runs on a network with **no internet connection at all**;
- **one server** can be bought this year (capital budget of about EUR 25,000), with no monthly cloud spend;
- a summary must be ready **when the caseworker opens the case**, and they will not wait more than a few
  seconds;
- every summary must be **traceable to the notes it came from**, because claimants can appeal;
- about 150 caseworkers, and about 2,000 case openings a day.

### 1. Sort the constraints

| Constraint | Hard or soft | Why |
|---|---|---|
| No internet | hard | security accreditation of the network |
| One server, no monthly spend | hard this year | budget rules: capital, not operating spend |
| Ready on open, a few seconds | soft | ask: "Is a summary from last night acceptable?" *Yes, if it says how old it is.* |
| Traceable | hard | appeals and legal duty |

The question on the third row matters most. If summaries can be precomputed overnight, the latency
problem goes away.

### 2. Cross out options

- No internet removes every hosted model, hosted vector database and SaaS tool. It also removes downloading
  model updates. Weights arrive on approved offline media, through the agency's software import process.
- One server, no monthly spend: one GPU machine runs everything, including the model, the batch job, the
  index and the database. That points to an open-weights model of about 8B parameters.
- Traceable means every sentence in a summary has to point back to note ids. That needs extractive or
  cited summaries, not free text.

### 3. The design

```text
 nightly, 01:00-06:00                            on case open
 ┌──────────────────────────────────────┐      ┌──────────────────────────────┐
 │ cases changed since last run ──►      │      │ caseworker opens a case ──►  │
 │ chunk notes by date ──► 8B model      │      │ read stored summary (ms) ──► │
 │ ──► summary with [note id] citations  │      │ show it, its date, and links │
 │ ──► citation check ──► store          │      │ to the cited notes           │
 └──────────────────────────────────────┘      └──────────────────────────────┘
          all on one GPU server inside the agency network
```

- **Batch, not online.** Only cases with new notes are summarised. Two thousand openings a day touch perhaps
  800 changed cases. At about 20 seconds each, that is 4.5 hours on one GPU, which fits the night window.
  Opening a case is a database read.
- **Long notes, map then reduce.** Summarise each month of notes, with citations. Then summarise the monthly
  summaries, keeping the citations. This keeps every call inside the model's context window.
- **A citation check in code.** Every sentence must cite at least one note id that exists in that case. If a
  summary fails the check, it is not stored. The caseworker sees "no summary" rather than an unsupported one.
- **The summary's date is shown** ("Summary of notes up to 14 Dec, 01:40"). A caseworker who sees a newer
  note knows the summary does not cover it.

### 4. Where each constraint is enforced

| Constraint | Enforced in |
|---|---|
| No internet | infrastructure: the server has no route out. Code: the model client accepts only `localhost`, and a test asserts it |
| One server | the sizing arithmetic above; a nightly job that stops at 06:00 and resumes the next night, recording how far it got |
| Traceable | code: the citation check, with tests on summaries with missing, made-up and cross-case citations |
| Freshness | product: the date on screen; monitoring alerts if the night run does not finish |

### 5. Cost

One GPU server with 48 GB of GPU memory, storage and a support contract: about EUR 18,000 to 22,000, within
the EUR 25,000. There is no monthly spend. The cost risk is capacity, not money. If changed cases double, the
night run no longer finishes. The job then works through the oldest unsummarised cases first and carries the
rest to the next night, and the dashboard shows the backlog. The second server is next year's capital request,
with a year of data behind it.

### 6. Failure paths

| Failure | What the caseworker sees |
|---|---|
| The night run did not finish | yesterday's summary, with its date; the backlog is on the operations dashboard |
| A summary fails the citation check | "No summary available", plus the notes as today |
| The server is down | the case system works as it did before; summaries are an addition, never a dependency |

### 7. Evidence

Before launch: 100 cases summarised and reviewed by three senior caseworkers against a rubric (accurate,
complete, every citation correct), and a groundedness evaluation over all of them. During a four-week pilot
with one office: how often caseworkers open the cited notes, the time to first action on a case, and every
reported error, each reviewed.

## What the interviewer is listening for

- You asked which constraints were hard, and one answer changed the design (overnight was acceptable).
- Every constraint has a place where it is enforced, and at least one is enforced in code, with a test.
- The arithmetic is on the board: 800 cases x 20 s = 4.5 hours.
- Every failure ends with "a person works as today", never "we break a rule to stay up".
- You did not name a model until the constraints had picked its size.

For a second worked example with a runnable skeleton and tests, under different rules (no public API, EU
residency, a monthly budget), see `projects/p12-interview/tasks/task3-design/DESIGN.md`.
