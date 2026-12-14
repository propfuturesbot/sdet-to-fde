-- Step 1, per account. GROUP BY folds the tickets of one account into one row.
-- Every account appears, even one with no tickets, because the LEFT JOIN keeps
-- the accounts (left side) and COUNT(t.id) counts only matched tickets.
SELECT a.id AS account_id,
       COUNT(t.id) AS tickets
FROM accounts AS a
LEFT JOIN tickets AS t ON t.account_id = a.id
GROUP BY a.id
ORDER BY a.id;
