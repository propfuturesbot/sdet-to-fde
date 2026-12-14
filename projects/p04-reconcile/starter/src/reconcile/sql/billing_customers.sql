-- Billing's customers. helpdesk_account_id is the link to the helpdesk; it is
-- NULL for customers billing never linked (see billing_unlinked_customers.sql).
SELECT id, name, helpdesk_account_id, timezone
FROM customers
ORDER BY id;
