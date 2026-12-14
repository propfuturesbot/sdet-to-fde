# Reconciliation: helpdesk tickets vs billing usage

- Helpdesk: SQLite data/generated/helpdesk.db
- Billing (source of truth for what is charged): SQLite data/generated/billing.db

## Summary

| measure | value |
|---|---|
| tickets in the helpdesk | 2500 |
| tickets billed | 2500 |
| gap in the totals | 0 |
| accounts whose totals differ | 0 |
| (account, day) rows that differ at first sight | 1118 |
| ... explained by time-zone drift | 1016 |
| ... explained by duplicate customers | 118 |
| unexplained differences | 0 |

**Every difference is explained.**

## Step 1: compare the totals

The helpdesk has 2500 tickets and billing charged for 2500. Equal grand totals can still hide gaps that cancel out, so the totals are also compared per account (billing customers mapped to helpdesk accounts, duplicates merged).

Every account's total matches.

## Step 2: rows on one side only

The first comparison counts helpdesk tickets per account per UTC day and takes billing's customer links as they are. It finds 1118 (account, day) rows that differ: 430 billing only, 268 count differs, 420 helpdesk only.

| account / customer | day | helpdesk | billing | kind |
|---|---|---|---|---|
| acc_0002 | 2026-08-04 | 2 | 1 | count differs |
| acc_0002 | 2026-08-05 | 0 | 1 | billing only |
| acc_0002 | 2026-08-14 | 1 | 0 | helpdesk only |
| acc_0002 | 2026-08-15 | 0 | 1 | billing only |
| acc_0002 | 2026-08-16 | 1 | 0 | helpdesk only |
| acc_0002 | 2026-08-17 | 0 | 1 | billing only |
| acc_0002 | 2026-08-19 | 1 | 0 | helpdesk only |
| acc_0002 | 2026-08-20 | 0 | 1 | billing only |
| acc_0002 | 2026-08-27 | 1 | 0 | helpdesk only |
| acc_0002 | 2026-08-28 | 0 | 1 | billing only |

## Step 3: explain every difference

### Finding 1: time-zone drift

Rule: billing counts a ticket on the calendar day of the account's own time zone; the helpdesk stores UTC. Each ticket's `created_at` is converted to the account's local day before counting.

- Tickets counted on a different day than their UTC day: 636
- First-sight differences this explains: 1016

| ticket | account | created_at (UTC) | time zone | UTC day | counted on |
|---|---|---|---|---|---|
| 10001 | acc_0004 | 2026-11-10 23:59:26.000000 | Asia/Kolkata | 2026-11-10 | 2026-11-11 |
| 10005 | acc_0009 | 2026-08-24 00:20:20.000000 | America/Los_Angeles | 2026-08-24 | 2026-08-23 |
| 10018 | acc_0018 | 2026-10-30 23:41:39.000000 | Australia/Sydney | 2026-10-30 | 2026-10-31 |
| 10019 | acc_0046 | 2026-08-17 02:45:36.000000 | America/Chicago | 2026-08-17 | 2026-08-16 |
| 10023 | acc_0008 | 2026-09-10 18:19:45.000000 | Asia/Singapore | 2026-09-10 | 2026-09-11 |

### Finding 2: one customer, two ids

Rule: a billing customer with no helpdesk link is the helpdesk account with the same normalised name (case, punctuation and trailing ' Inc' ignored) AND the same time zone, when exactly one account matches. Matched customers are counted under the helpdesk account.

- Billing customers with no helpdesk link: 3
- Merged by the rule: 3
- First-sight differences this explains: 118

| billing id | billing name | helpdesk account | helpdesk name | normalised name | time zone |
|---|---|---|---|---|---|
| cus_9107 | Johnson, Ayala and Jones Inc | acc_0007 | Johnson, Ayala and Jones | johnson ayala and jones | America/Los_Angeles |
| cus_9123 | Jones-Davis Inc | acc_0023 | Jones-Davis | jones-davis | Asia/Kolkata |
| cus_9141 | Ward-Smith Inc | acc_0041 | Ward-Smith | ward-smith | Europe/London |

Evidence for cus_9107 = acc_0007: billing rows under the second id, and the account's tickets in the helpdesk.

| customer_id | day | tickets |
|---|---|---|
| cus_9107 | 2026-08-15 | 1 |
| cus_9107 | 2026-08-31 | 1 |
| cus_9107 | 2026-09-01 | 1 |

| id | account_id | created_at | subject |
|---|---|---|---|
| 11607 | acc_0007 | 2026-08-04 18:23:53.000000 | Search misses new tickets |
| 10665 | acc_0007 | 2026-08-04 19:58:59.000000 | Two-factor code never arrives |
| 12013 | acc_0007 | 2026-08-09 01:48:26.000000 | How do I add an agent to my team? |

Evidence for cus_9123 = acc_0023: billing rows under the second id, and the account's tickets in the helpdesk.

| customer_id | day | tickets |
|---|---|---|
| cus_9123 | 2026-08-04 | 1 |
| cus_9123 | 2026-08-06 | 1 |
| cus_9123 | 2026-08-08 | 2 |

| id | account_id | created_at | subject |
|---|---|---|---|
| 11944 | acc_0023 | 2026-08-04 00:57:24.000000 | Export all tickets to CSV |
| 10472 | acc_0023 | 2026-08-06 18:03:59.000000 | Ticket list does not load in Safari |
| 12043 | acc_0023 | 2026-08-07 19:15:46.000000 | Two-factor code never arrives |

Evidence for cus_9141 = acc_0041: billing rows under the second id, and the account's tickets in the helpdesk.

| customer_id | day | tickets |
|---|---|---|
| cus_9141 | 2026-08-16 | 1 |
| cus_9141 | 2026-08-30 | 2 |
| cus_9141 | 2026-09-12 | 2 |

| id | account_id | created_at | subject |
|---|---|---|---|
| 10405 | acc_0041 | 2026-08-12 07:28:03.000000 | Où est mon remboursement ? |
| 10910 | acc_0041 | 2026-08-16 20:40:41.000000 | Export all tickets to CSV |
| 12084 | acc_0041 | 2026-08-30 02:03:40.000000 | Export all tickets to CSV |

### Remaining differences

None. After both rules, every (account, day) count agrees with billing.

## Data checks

- Tickets whose account does not exist: 0
- Billing customers with no helpdesk link: cus_9107, cus_9123, cus_9141
