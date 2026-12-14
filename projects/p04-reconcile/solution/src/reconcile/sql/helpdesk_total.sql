-- Step 1, helpdesk side. One number: how many tickets exist.
-- COUNT(*) counts rows, NULLs included (COUNT(column) would skip NULLs).
SELECT COUNT(*) AS tickets
FROM tickets;
