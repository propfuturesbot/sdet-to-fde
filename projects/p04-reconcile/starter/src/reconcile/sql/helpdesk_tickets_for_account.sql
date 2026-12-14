-- Example rows for the report's evidence. The account id is a parameter, never
-- pasted into the string, so a value like "x' OR '1'='1" stays a value.
SELECT id, account_id, created_at, subject
FROM tickets
WHERE account_id = :account_id
ORDER BY created_at
LIMIT :limit;
