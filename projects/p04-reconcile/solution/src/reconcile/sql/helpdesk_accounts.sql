-- The helpdesk's customers. The timezone column decides what "a day" means
-- for each account.
SELECT id, name, timezone
FROM accounts
ORDER BY id;
