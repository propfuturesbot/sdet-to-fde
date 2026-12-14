# Practice task 2: data and SQL (two timed queries, 15 minutes each, then a 30-minute data task)

This is what the candidate is given. The database is `data/support.sql`, loaded into SQLite. It has three
tables:

```text
accounts       (id, name, region)                     region is eu, us or apac
tickets        (id, account_id, priority, created_at) priority is urgent, high, normal or low
ticket_events  (id, ticket_id, kind, at)              kind is agent_reply, customer_reply or note
```

Times are UTC text in ISO 8601 with a `Z`. Write each answer as one SQL query. Say what you are doing as you
go.

## Q1. Top accounts per region (15 minutes)

"For each region, list the top two accounts by number of tickets, with their rank. If two accounts tie,
they share a rank and both are listed. Accounts with no tickets are not listed."

Expected columns: `region, rank, account_id, name, tickets`, ordered by region, rank, account id.

## Q2. First-response SLA (15 minutes)

"Our first-response targets are 60 minutes for urgent, 4 hours for high, 8 hours for normal and 24 hours
for low. For each priority, how many tickets were there, how many got their first agent reply within the
target, and what percentage is that, to one decimal place?"

The details matter here, so ask about them. In the expected answer: a `note` is not a reply; only the first
`agent_reply` counts; a ticket with no agent reply yet has missed its target; exactly on the target counts as
within it.

Expected columns: `priority, tickets, within_target, percent`, ordered from the tightest target to the
loosest.

## The data task: duplicate customers (30 minutes)

`data/contacts.csv` is a CRM export with duplicates. The customer's rule is: "two rows are the same person if
they share an email address (ignoring case and spaces) or a phone number (the last 10 digits; anything
shorter is not trusted)." Write `dedupe(contacts)` so that it returns one customer per person:

- the newest row (by `updated_at`) is the survivor;
- any blank email or phone on the survivor is filled from the newest row that has one;
- the customer lists every merged row id.

The rule is transitive. If row A shares an email with C, and C shares a phone with B, then A, B and C are one
person, even though A and B share nothing.

## What you start from

`starter/src/interview/task2_data/`: both queries and a `dedupe` that each work on easy data. Run:

```bash
uv run pytest -q projects/p12-interview/tests/test_p12_data.py --tree starter
```

The tests marked `catches` fail on the starter. Find out why from the data before you change the SQL.
