-- Golden helpdesk: four accounts, ten tickets, every answer known by hand (lesson 4.33).
-- Times are UTC, stored the way the seed stores them. November 2026: Kolkata is UTC+05:30,
-- Los Angeles UTC-08:00, London UTC+00:00, New York UTC-05:00.
CREATE TABLE accounts (id TEXT PRIMARY KEY, name TEXT, plan TEXT, region TEXT, timezone TEXT, created_at TEXT);
CREATE TABLE tickets (id INTEGER PRIMARY KEY, account_id TEXT REFERENCES accounts (id), subject TEXT, created_at TEXT);

INSERT INTO accounts VALUES
    ('acc_0001', 'Aurora Bikes',    'team',     'apac', 'Asia/Kolkata',        '2025-01-01 00:00:00.000000'),
    ('acc_0002', 'Bluebird Dental', 'starter',  'us',   'America/Los_Angeles', '2025-01-01 00:00:00.000000'),
    ('acc_0003', 'Cobalt Freight',  'business', 'eu',   'Europe/London',       '2025-01-01 00:00:00.000000'),
    ('acc_0004', 'Delta Robotics',  'business', 'us',   'America/New_York',    '2025-01-01 00:00:00.000000');

INSERT INTO tickets VALUES
    -- Aurora Bikes, Kolkata.
    (101, 'acc_0001', 'Locked out',          '2026-11-03 10:00:00.000000'),  -- local 11-03 15:30
    (102, 'acc_0001', 'Charged twice',       '2026-11-03 23:45:00.000000'),  -- local 11-04 05:15: NEXT day
    -- Bluebird Dental, Los Angeles.
    (201, 'acc_0002', 'SSO loops',           '2026-11-03 23:45:00.000000'),  -- same instant as 102, local 11-03 15:45
    (202, 'acc_0002', 'Webhook 401',         '2026-11-04 03:30:00.000000'),  -- local 11-03 19:30: PREVIOUS day
    (203, 'acc_0002', 'Export to CSV',       '2026-11-04 18:00:00.000000'),  -- local 11-04 10:00
    -- Cobalt Freight, London (no drift in November).
    (301, 'acc_0003', 'Add an agent',        '2026-11-03 12:00:00.000000'),
    (302, 'acc_0003', 'Business hours',      '2026-11-04 12:00:00.000000'),
    -- Delta Robotics, New York; billing books 402 under the duplicate customer cus_9104.
    (401, 'acc_0004', 'Search misses',       '2026-11-03 14:00:00.000000'),
    (402, 'acc_0004', 'Attachment too big',  '2026-11-03 16:00:00.000000'),
    (403, 'acc_0004', 'Refund status',       '2026-11-04 15:00:00.000000');
