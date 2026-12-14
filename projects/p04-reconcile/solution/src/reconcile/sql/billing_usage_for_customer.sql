-- Example rows for the report's evidence, for one billing customer.
SELECT customer_id, day, tickets
FROM daily_ticket_usage
WHERE customer_id = :customer_id
ORDER BY day
LIMIT :limit;
