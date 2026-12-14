-- Missing keys: tickets whose account_id matches no account.
-- LEFT JOIN keeps every ticket; where no account matched, a.id is NULL.
-- (Test with IS NULL: "= NULL" is never true, not even for NULL.)
SELECT t.id, t.account_id
FROM tickets AS t
LEFT JOIN accounts AS a ON a.id = t.account_id
WHERE a.id IS NULL
ORDER BY t.id;
