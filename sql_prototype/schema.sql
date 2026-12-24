PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS ledger_splits;
DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS budgets;
DROP TABLE IF EXISTS users;

-- 1. People (both registered users and ghost contacts)
CREATE TABLE "users" (
    "id" INTEGER PRIMARY KEY,
    "name" TEXT NOT NULL,
    "email" TEXT UNIQUE,
    "is_ghost" INTEGER NOT NULL DEFAULT 0 CHECK ("is_ghost" IN (0, 1)),
    "created_at" TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Monthly category budgets per user
CREATE TABLE "budgets" (
    "id" INTEGER PRIMARY KEY,
    "user_id" INTEGER NOT NULL REFERENCES "users"("id") ON DELETE CASCADE,
    "category" TEXT NOT NULL,
    "month_year" TEXT NOT NULL, -- Format: 'YYYY-MM' (e.g., '2026-12')
    "limit_paise" BIGINT NOT NULL CHECK (limit_paise > 0),
    UNIQUE ("user_id", "category", "month_year")
);

-- 3. Cash events: WHO paid and WHAT the total bill was
CREATE TABLE "transactions" (
    "id" INTEGER PRIMARY KEY,
    "payer_id" INTEGER NOT NULL REFERENCES "users"("id") ON DELETE RESTRICT,
    "description" TEXT NOT NULL,
    "category" TEXT NOT NULL,
    "tx_type" TEXT NOT NULL CHECK ("tx_type" IN ('EXPENSE', 'IOU', 'SPLIT', 'SETTLEMENT')),
    "total_paise" BIGINT NOT NULL CHECK ("total_paise" > 0),
    "tx_date" TEXT NOT NULL DEFAULT CURRENT_DATE
);

-- 4. Consumption slices: WHO owes/consumed what share of a transaction
CREATE TABLE "ledger_splits" (
    "id" INTEGER PRIMARY KEY,
    "transaction_id" INTEGER NOT NULL REFERENCES "transactions"("id") ON DELETE CASCADE,
    "user_id" INTEGER NOT NULL REFERENCES "users"("id") ON DELETE RESTRICT,
    "share_paise" BIGINT NOT NULL CHECK ("share_paise" > 0),
    UNIQUE (transaction_id, user_id)
);

-- Indexes for fast dashboard & friend-balance queries
CREATE INDEX idx_transactions_payer_date ON "transactions"("payer_id", "tx_date");
CREATE INDEX idx_splits_user ON "ledger_splits"("user_id");
CREATE INDEX idx_splits_tx ON "ledger_splits"("transaction_id");