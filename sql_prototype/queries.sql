-- QUERY 1: True-Share Monthly Budgets (for User 1 in Dec 2026)
-- Uses a CTE + LEFT JOIN so categories with ₹0 personal spend still show up!
WITH true_spend AS (
    SELECT
        t.category,
        SUM(ls.share_paise) AS spent_paise
    FROM ledger_splits ls
    JOIN transactions t ON t.id = ls.transaction_id
    WHERE ls.user_id = 1
      AND t.tx_type != 'SETTLEMENT'
      AND substr(t.tx_date, 1, 7) = '2026-12'
    GROUP BY t.category
)
SELECT
    b.category,
    b.limit_paise / 100.0 AS budget_inr,
    COALESCE(ts.spent_paise, 0) / 100.0 AS true_spent_inr,
    (b.limit_paise - COALESCE(ts.spent_paise, 0)) / 100.0 AS remaining_inr
FROM budgets b
LEFT JOIN true_spend ts ON ts.category = b.category
WHERE b.user_id = 1
  AND b.month_year = '2026-12';

-- QUERY 2: Receivable Float Breakdown (Who owes User 1?)
SELECT
    u.name AS friend,
    SUM(ls.share_paise) / 100.0 AS owes_you_inr
FROM ledger_splits ls
JOIN transactions t ON t.id = ls.transaction_id
JOIN users u ON u.id = ls.user_id
WHERE t.payer_id = 1
  AND ls.user_id != 1
  AND t.tx_type != 'SETTLEMENT'
GROUP BY u.id, u.name
ORDER BY owes_you_inr DESC;

-- QUERY 3: Complete Double-Entry Identity Check
-- Net Wallet Outflow MUST equal True Personal Spend + Net Friend Float
SELECT
    (
        (SELECT COALESCE(SUM(total_paise), 0)
         FROM transactions
         WHERE payer_id = 1)
        -
        (SELECT COALESCE(SUM(ls.share_paise), 0)
         FROM ledger_splits ls
         JOIN transactions t ON t.id = ls.transaction_id
         WHERE ls.user_id = 1 AND t.tx_type = 'SETTLEMENT')
    ) / 100.0 AS net_wallet_outflow_inr,
    (SELECT COALESCE(SUM(ls.share_paise), 0)
     FROM ledger_splits ls
     JOIN transactions t ON t.id = ls.transaction_id
     WHERE ls.user_id = 1 AND t.tx_type != 'SETTLEMENT') / 100.0 AS true_spend_inr,
    (SELECT COALESCE(SUM(
        CASE WHEN t.payer_id = 1 THEN ls.share_paise ELSE -ls.share_paise END
     ), 0)
     FROM ledger_splits ls
     JOIN transactions t ON t.id = ls.transaction_id
     WHERE (t.payer_id = 1 AND ls.user_id != 1)
        OR (t.payer_id != 1 AND ls.user_id = 1)
    ) / 100.0 AS net_friend_float_inr;

    
-- QUERY 4: Zero-Sum Audit (Should return 0 rows if every bill balances!)
SELECT
    t.id,
    t.description,
    t.total_paise,
    COALESCE(SUM(ls.share_paise), 0) AS split_sum_paise
FROM transactions t
LEFT JOIN ledger_splits ls ON ls.transaction_id = t.id
GROUP BY t.id, t.description, t.total_paise
HAVING t.total_paise != COALESCE(SUM(ls.share_paise), 0);

-- QUERY 5: Payables Breakdown (Who does User 1 owe?)
SELECT
    u.name AS friend,
    SUM(ls.share_paise) / 100.0 AS you_owe_inr
FROM ledger_splits ls
JOIN transactions t ON t.id = ls.transaction_id
JOIN users u ON u.id = t.payer_id
WHERE t.payer_id != 1
  AND ls.user_id = 1
  AND t.tx_type != 'SETTLEMENT'
GROUP BY u.id, u.name
ORDER BY you_owe_inr DESC;

-- QUERY 6: Live Net Balance Per Friend (Includes Settlements + Auto-Netting)
-- Positive = they owe you | Negative = you owe them | 0 = settled
SELECT
    u.name AS friend,
    SUM(
        CASE
            WHEN t.payer_id = 1 THEN ls.share_paise
            ELSE -ls.share_paise
        END
    ) / 100.0 AS net_balance_inr
FROM ledger_splits ls
JOIN transactions t ON t.id = ls.transaction_id
JOIN users u ON u.id = CASE
    WHEN t.payer_id = 1 THEN ls.user_id
    ELSE t.payer_id
END
WHERE (t.payer_id = 1 AND ls.user_id != 1)
   OR (t.payer_id != 1 AND ls.user_id = 1)
GROUP BY u.id, u.name
ORDER BY net_balance_inr DESC;