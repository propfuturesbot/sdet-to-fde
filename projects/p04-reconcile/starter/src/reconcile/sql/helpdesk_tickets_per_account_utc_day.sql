-- The first, naive count: tickets per account per UTC day.
-- date() cuts the timestamp at midnight UTC. Billing cuts at midnight in the
-- account's own time zone, which is why this query alone cannot reconcile.
-- SQLite only (date()); in Postgres it would be created_at AT TIME ZONE 'UTC'.
SELECT account_id,
       date(created_at) AS day,
       COUNT(*) AS tickets
FROM tickets
GROUP BY account_id, date(created_at)
ORDER BY account_id, day;
