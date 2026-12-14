# The Helios ticket workflow today (process map)

Lessons 1.9 to 1.13. Built from the discovery call and the 120-day export. Each lane is a role; each box
names the system used. Volumes are per week (about 150 tickets: 2,500 in 120 days).

Mermaid has no swimlane diagram, so each lane is a subgraph.

```mermaid
flowchart LR
    subgraph Customer["Customer (end user of a Helios account)"]
        C1["Writes in<br/>email / chat / web / phone<br/>~150 a week, 4 channels about equal"]
        C9["Gets the reply"]
    end
    subgraph T1["Tier-1 agent (6 people)"]
        A1["Picks the next ticket<br/>Helios console, oldest first"]
        A2["Reads the ticket, looks up the account and order<br/>console + orders screen"]
        A3["Looks up the policy<br/>help centre + 'Refund cases' spreadsheet"]
        A4{"Sure of the answer?"}
        A5["Writes and sends the reply<br/>console"]
        A6["Translates<br/>outside translation tool, ~15% of tickets"]
    end
    subgraph T2["Tier-2 specialist (2 people)"]
        B1["Takes the escalation<br/>~27 a week (18%)"]
        B2["Issues refund<br/>orders/refunds, over $200 needs a team lead"]
    end
    subgraph Fin["Finance (monthly)"]
        F1["Cost per solved ticket report<br/>spreadsheet from helpdesk export"]
    end

    C1 --> A1 --> A2 --> A3 --> A4
    A2 -. "not English" .-> A6 --> A3
    A4 -- yes --> A5 --> C9
    A4 -- "no: refund, billing, SSO" --> B1 --> B2 --> C9
    A5 -. export .-> F1
```

## Where time and errors pile up (lesson 1.11)

| Step | Symptom | Evidence |
|---|---|---|
| Ticket waits for an agent (C1 → A1) | Most of the 9.6-hour median first response is waiting, not working | Maya's example: 5 hours untouched, 5 minutes of work |
| Policy lookup (A3) | Agents escalate when unsure; the real edge-case policy is a spreadsheet one person keeps | 18% escalated; escalations rise when that person is away |
| Translation (A6) | Non-English tickets take about twice as long | 370 of 2,500 tickets |
| Refund decision (B2) | Wrong refunds are expensive | about 40 wrong refunds in one month last year |

## Where AI fits, and where it does not (lessons 1.12 and 1.13)

- **Fits:** drafting a first reply from the help centre and the ticket (A2 to A5). It removes the lookup,
  not the agent, and it is cheap to check: the agent reads the draft.
- **Fits later:** translation drafts (A6), once the English drafts are measured.
- **Does not fit:** the refund decision itself (B2). It is money out of the door, the policy lives partly
  in a spreadsheet, and finance has said a person approves every one. Say so plainly in the scope.
- **Does not fit:** reconciling the billing numbers. Billing and helpdesk disagree; that is a data problem
  (Part 4), not a model problem.
