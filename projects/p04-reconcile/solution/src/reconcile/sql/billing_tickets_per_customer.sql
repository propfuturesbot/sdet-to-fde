-- Step 1, per billing customer. Billing has its own ids (cus_...), so the
-- mapping to helpdesk accounts happens later, in Python, where the duplicate
-- rule can be applied and explained.
SELECT customer_id,
       SUM(tickets) AS tickets
FROM daily_ticket_usage
GROUP BY customer_id
ORDER BY customer_id;
