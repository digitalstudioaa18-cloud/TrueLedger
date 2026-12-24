PRAGMA foreign_keys = ON;

-- Users
INSERT INTO "users" ("id", "name", "email", "is_ghost") VALUES
    (1, 'Aryan', 'aryan@example.com', 0),
    (2, 'Aman',  'aman@example.com',  0),
    (3, 'Priya', 'priya@example.com', 1),
    (4, 'Rohan', 'rohan@example.com', 1);

-- Aryan's December 2026 monthly budgets
INSERT INTO "budgets" ("user_id", "category", "month_year", "limit_paise") VALUES
    (1, 'Food',   '2026-12', 500000), -- ₹5,000.00
    (1, 'Travel', '2026-12', 200000); -- ₹2,000.00

-- Scenario 1: Personal expense (1-to-0) — Coffee ₹120
INSERT INTO "transactions" ("id", "payer_id", "description", "category", "tx_type", "total_paise", "tx_date")
VALUES (1, 1, 'Canteen coffee', 'Food', 'EXPENSE', 12000, '2026-12-20');

INSERT INTO "ledger_splits" ("transaction_id", "user_id", "share_paise")
VALUES (1, 1, 12000);

-- Scenario 2: 1-to-1 IOU — Paid ₹250 auto fare for Aman
INSERT INTO "transactions" ("id", "payer_id", "description", "category", "tx_type", "total_paise", "tx_date")
VALUES (2, 1, 'Auto fare for Aman', 'Travel', 'IOU', 25000, '2026-12-21');

INSERT INTO "ledger_splits" ("transaction_id", "user_id", "share_paise")
VALUES (2, 2, 25000);

-- Scenario 3: 4-way split (1-to-Many) — Dinner ₹2,000 split equally
INSERT INTO "transactions" ("id", "payer_id", "description", "category", "tx_type", "total_paise", "tx_date")
VALUES (3, 1, 'Hostel group dinner', 'Food', 'SPLIT', 200000, '2026-12-22');

INSERT INTO "ledger_splits" ("transaction_id", "user_id", "share_paise") VALUES
    (3, 1, 50000),
    (3, 2, 50000),
    (3, 3, 50000),
    (3, 4, 50000);

-- Scenario 5: 1-to-1 IOU — Priya paid 400 for movie split b/w me and her.
INSERT INTO "transactions" ("id", "payer_id", "description", "category", "tx_type", "total_paise", "tx_date")
VALUES(4, 3, 'Movie Tickets', 'Entertainment', 'SPLIT', 40000, '2026-12-25');

INSERT INTO "ledger_splits" ("transaction_id", "user_id", "share_paise") VALUES 
    (4, 1, 20000),
    (4, 3, 20000);

-- Partial Settlement: Aman pays back ₹300 of his ₹750 balance
INSERT INTO transactions (id, payer_id, description, category, tx_type, total_paise, tx_date)
VALUES (5, 2, 'Aman partial repayment via UPI', 'Settlement', 'SETTLEMENT', 30000, '2026-12-26');

INSERT INTO ledger_splits (transaction_id, user_id, share_paise)
VALUES (5, 1, 30000);    