-- Billing's daily rows with the helpdesk link of each customer, written as a
-- CTE so each step reads on its own line.
-- The LEFT JOIN keeps a usage row even when its customer is unknown (an INNER
-- JOIN would silently drop it and the totals would no longer add up).
-- Joining on a primary key (customers.id) cannot multiply rows; joining on a
-- column with repeats would. The primary keys are indexed, so each lookup is
-- O(log n) instead of a full scan.
WITH usage_rows AS (
    SELECT customer_id, day, tickets
    FROM daily_ticket_usage
)
SELECT u.customer_id,
       c.helpdesk_account_id,
       u.day,
       u.tickets
FROM usage_rows AS u
LEFT JOIN customers AS c ON c.id = u.customer_id
ORDER BY u.customer_id, u.day;
