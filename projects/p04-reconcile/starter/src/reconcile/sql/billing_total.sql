-- Step 1, billing side. One number: how many tickets billing charged for.
-- SUM over zero rows is NULL, not 0, so COALESCE turns "nothing" into 0.
SELECT COALESCE(SUM(tickets), 0) AS tickets
FROM daily_ticket_usage;
