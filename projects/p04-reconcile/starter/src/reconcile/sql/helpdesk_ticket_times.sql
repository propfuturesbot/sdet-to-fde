-- Every ticket with the time zone of its account, so Python can turn the UTC
-- created_at into the account's LOCAL day. SQLite has no time zone database,
-- so that conversion cannot happen in SQL here.
-- INNER JOIN drops a ticket whose account_id points at nobody;
-- helpdesk_orphan_tickets.sql counts those, so a drop is never silent.
SELECT t.id,
       t.account_id,
       t.created_at,
       a.timezone
FROM tickets AS t
JOIN accounts AS a ON a.id = t.account_id
ORDER BY t.id;
