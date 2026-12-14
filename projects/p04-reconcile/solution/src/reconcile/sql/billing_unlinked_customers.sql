-- Customers with no helpdesk link. NULL means "unknown": it is not equal to
-- anything, so only IS NULL finds these rows.
SELECT id, name, timezone
FROM customers
WHERE helpdesk_account_id IS NULL
ORDER BY id;
