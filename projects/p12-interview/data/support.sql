-- Task 2 fixture: a small helpdesk. Every number in the worked answers can be checked by hand against it.
CREATE TABLE accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL CHECK (region IN ('eu', 'us', 'apac'))
);

CREATE TABLE tickets (
    id INTEGER PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts (id),
    priority TEXT NOT NULL CHECK (priority IN ('urgent', 'high', 'normal', 'low')),
    created_at TEXT NOT NULL
);

CREATE TABLE ticket_events (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets (id),
    kind TEXT NOT NULL CHECK (kind IN ('agent_reply', 'customer_reply', 'note')),
    at TEXT NOT NULL
);

INSERT INTO accounts (id, name, region) VALUES
    ('acc_01', 'Alder Freight', 'eu'),
    ('acc_02', 'Birch Dental', 'eu'),
    ('acc_03', 'Cedar Books', 'eu'),
    ('acc_04', 'Dune Cycles', 'eu'),
    ('acc_05', 'Elm Studio', 'us'),
    ('acc_06', 'Fern Legal', 'us'),
    ('acc_07', 'Gale Foods', 'apac'),
    ('acc_08', 'Heron Labs', 'apac');  -- no tickets

INSERT INTO tickets (id, account_id, priority, created_at) VALUES
    (1, 'acc_01', 'urgent', '2026-11-02T09:00:00Z'),
    (2, 'acc_01', 'urgent', '2026-11-02T10:00:00Z'),
    (3, 'acc_01', 'high', '2026-11-03T08:00:00Z'),
    (4, 'acc_01', 'normal', '2026-11-03T09:00:00Z'),
    (5, 'acc_02', 'high', '2026-11-04T22:00:00Z'),
    (6, 'acc_02', 'normal', '2026-11-04T09:00:00Z'),
    (7, 'acc_02', 'low', '2026-11-05T09:00:00Z'),
    (8, 'acc_03', 'urgent', '2026-11-06T09:00:00Z'),
    (9, 'acc_03', 'normal', '2026-11-06T12:00:00Z'),
    (10, 'acc_03', 'low', '2026-11-07T09:00:00Z'),
    (11, 'acc_04', 'high', '2026-11-08T09:00:00Z'),
    (12, 'acc_05', 'normal', '2026-11-09T09:00:00Z'),
    (13, 'acc_05', 'urgent', '2026-11-09T09:00:00Z'),
    (14, 'acc_06', 'low', '2026-11-10T09:00:00Z'),
    (15, 'acc_07', 'high', '2026-11-11T09:00:00Z');

INSERT INTO ticket_events (ticket_id, kind, at) VALUES
    (1, 'agent_reply', '2026-11-02T09:40:00Z'),     -- 40 min, urgent: within 60
    (2, 'note', '2026-11-02T10:10:00Z'),            -- an internal note is not a reply
    (2, 'agent_reply', '2026-11-02T11:30:00Z'),     -- 90 min: missed
    (3, 'agent_reply', '2026-11-03T11:00:00Z'),     -- 180 min, high: within 240
    (3, 'customer_reply', '2026-11-03T12:00:00Z'),
    (3, 'agent_reply', '2026-11-03T13:00:00Z'),     -- a later reply does not count
                                                    -- ticket 4: no events at all, missed
    (5, 'agent_reply', '2026-11-05T03:00:00Z'),     -- 300 min across midnight: missed
    (6, 'agent_reply', '2026-11-04T16:00:00Z'),     -- 420 min, normal: within 480
    (7, 'agent_reply', '2026-11-06T08:00:00Z'),     -- 1,380 min, low: within 1,440
    (8, 'agent_reply', '2026-11-06T10:00:00Z'),     -- exactly 60 min: within (the target is inclusive)
    (9, 'customer_reply', '2026-11-06T12:30:00Z'),  -- the customer chased; no agent reply: missed
    (10, 'agent_reply', '2026-11-08T12:00:00Z'),    -- 1,620 min: missed
    (11, 'agent_reply', '2026-11-08T14:00:00Z'),    -- 300 min: missed
    (12, 'agent_reply', '2026-11-09T13:00:00Z'),    -- 240 min: within
                                                    -- ticket 13: no events, missed
    (14, 'agent_reply', '2026-11-10T10:00:00Z'),    -- 60 min: within
    (15, 'agent_reply', '2026-11-11T13:01:00Z');    -- 241 min: missed by one minute
