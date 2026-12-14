-- Golden billing: usage per customer per LOCAL day, and Delta Robotics known twice.
CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT, helpdesk_account_id TEXT, timezone TEXT);
CREATE TABLE daily_ticket_usage (customer_id TEXT, day DATE, tickets INTEGER, PRIMARY KEY (customer_id, day));

INSERT INTO customers VALUES
    ('cus_0001', 'Aurora Bikes',       'acc_0001', 'Asia/Kolkata'),
    ('cus_0002', 'Bluebird Dental',    'acc_0002', 'America/Los_Angeles'),
    ('cus_0003', 'Cobalt Freight',     'acc_0003', 'Europe/London'),
    ('cus_0004', 'Delta Robotics',     'acc_0004', 'America/New_York'),
    ('cus_9104', 'Delta Robotics Inc', NULL,       'America/New_York');

INSERT INTO daily_ticket_usage VALUES
    ('cus_0001', '2026-11-03', 1),  -- 101
    ('cus_0001', '2026-11-04', 1),  -- 102
    ('cus_0002', '2026-11-03', 2),  -- 201, 202
    ('cus_0002', '2026-11-04', 1),  -- 203
    ('cus_0003', '2026-11-03', 1),
    ('cus_0003', '2026-11-04', 1),
    ('cus_0004', '2026-11-03', 1),  -- 401
    ('cus_0004', '2026-11-04', 1),  -- 403
    ('cus_9104', '2026-11-03', 1);  -- 402, under the second id
