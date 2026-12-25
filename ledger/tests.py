from django.urls import reverse
from decimal import Decimal
from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from .models import Budget, Transaction, User
from .services import (
    create_transaction,
    get_account_summary,
    get_monthly_budget_summary,
    get_net_friend_balances,
    rupees_to_paise,
    calculate_equal_splits,
)


class LedgerAccountingTests(TestCase):
    def setUp(self):
        self.aryan = User.objects.create_user(username="aryan", password="password123")
        self.aman = User.objects.create_user(username="aman", password="password123")
        self.priya = User.objects.create_user(username="priya", is_ghost=True)
        self.rohan = User.objects.create_user(username="rohan", is_ghost=True)
        self.kabir = User.objects.create_user(username="kabir", is_ghost=True)

        Budget.objects.create(
            user=self.aryan, category="Food", month_year="2026-12", limit_paise=500000
        )
        Budget.objects.create(
            user=self.aryan, category="Travel", month_year="2026-12", limit_paise=200000
        )

    def test_full_accounting_identity_and_settlements(self):
        # 1. Personal coffee (₹120)
        create_transaction(
            payer=self.aryan,
            description="Canteen coffee",
            category="Food",
            tx_type=Transaction.TxType.EXPENSE,
            total_paise=12000,
            splits=[(self.aryan, 12000)],
            tx_date=date(2026, 12, 20),
        )
        # 2. 1-to-1 IOU: Auto fare for Aman (₹250)
        create_transaction(
            payer=self.aryan,
            description="Auto fare for Aman",
            category="Travel",
            tx_type=Transaction.TxType.IOU,
            total_paise=25000,
            splits=[(self.aman, 25000)],
            tx_date=date(2026, 12, 21),
        )
        # 3. 4-way dinner split (₹2,000)
        create_transaction(
            payer=self.aryan,
            description="Hostel group dinner",
            category="Food",
            tx_type=Transaction.TxType.SPLIT,
            total_paise=200000,
            splits=[
                (self.aryan, 50000),
                (self.aman, 50000),
                (self.priya, 50000),
                (self.rohan, 50000),
            ],
            tx_date=date(2026, 12, 22),
        )
        # 4. Priya pays for movies (₹400 split 2 ways)
        create_transaction(
            payer=self.priya,
            description="Movie tickets",
            category="Entertainment",
            tx_type=Transaction.TxType.SPLIT,
            total_paise=40000,
            splits=[(self.aryan, 20000), (self.priya, 20000)],
            tx_date=date(2026, 12, 25),
        )
        # 5. Aman partially repays ₹300
        create_transaction(
            payer=self.aman,
            description="Aman partial repayment",
            category="Settlement",
            tx_type=Transaction.TxType.SETTLEMENT,
            total_paise=30000,
            splits=[(self.aryan, 30000)],
            tx_date=date(2026, 12, 26),
        )
        # 6. Kabir pays ₹600 cab split 2 ways
        create_transaction(
            payer=self.kabir,
            description="Shared cab",
            category="Travel",
            tx_type=Transaction.TxType.SPLIT,
            total_paise=60000,
            splits=[(self.kabir, 30000), (self.aryan, 30000)],
            tx_date=date(2026, 12, 27),
        )
        # 7. Aryan repays Kabir ₹300
        create_transaction(
            payer=self.aryan,
            description="Repaid Kabir",
            category="Settlement",
            tx_type=Transaction.TxType.SETTLEMENT,
            total_paise=30000,
            splits=[(self.kabir, 30000)],
            tx_date=date(2026, 12, 28),
        )

        # Verify True-Share monthly budgets
        budgets = {
            b["category"]: b
            for b in get_monthly_budget_summary(self.aryan, "2026-12")
        }
        self.assertEqual(budgets["Food"]["spent_paise"], 62000)    # ₹620
        self.assertEqual(budgets["Travel"]["spent_paise"], 30000)  # ₹300 (Kabir's cab only)

        # Verify Double-Entry Identity Check: Outflow = True Spend + Net Float
        summary = get_account_summary(self.aryan)
        self.assertEqual(summary["net_wallet_outflow_paise"], 237000)
        self.assertEqual(summary["true_spend_paise"], 112000)
        self.assertEqual(summary["net_friend_float_paise"], 125000)
        self.assertEqual(
            summary["net_wallet_outflow_paise"],
            summary["true_spend_paise"] + summary["net_friend_float_paise"],
        )

        # Verify active friend balances (Kabir settled to 0, so hidden)
        balances = {
            b["friend"].username: b["net_paise"]
            for b in get_net_friend_balances(self.aryan)
        }
        self.assertEqual(
            balances,
            {"rohan": 50000, "aman": 45000, "priya": 30000},
        )

    def test_unbalanced_splits_are_rejected_and_nothing_saves(self):
        with self.assertRaises(ValidationError):
            create_transaction(
                payer=self.priya,
                description="Broken movie split",
                category="Entertainment",
                tx_type=Transaction.TxType.SPLIT,
                total_paise=40000,
                splits=[(self.aryan, 20000)],  # Missing Priya's ₹200 share
            )
        self.assertEqual(Transaction.objects.count(), 0)

    def test_self_settlement_is_blocked(self):
        with self.assertRaises(ValidationError):
            create_transaction(
                payer=self.aryan,
                description="Paying myself",
                category="Settlement",
                tx_type=Transaction.TxType.SETTLEMENT,
                total_paise=10000,
                splits=[(self.aryan, 10000)],
            )
    def test_rupees_to_paise_avoids_float_errors(self):
        self.assertEqual(rupees_to_paise(Decimal("19.99")), 1999)
        self.assertEqual(rupees_to_paise(Decimal("250.50")), 25050)

    def test_demo_login_and_forms_flow(self):
        # 1-click demo login seeds sample data and opens dashboard
        response = self.client.post(reverse("ledger:demo_login"))
        self.assertRedirects(response, reverse("ledger:dashboard"))

        # Log a ₹50 personal snack through the live form endpoint
        self.client.post(
            reverse("ledger:add_expense"),
            {"description": "Samosa", "category": "Food", "amount_inr": "50.00"},
        )
        demo = User.objects.get(id=self.client.session["_auth_user_id"])
        summary = get_account_summary(demo)
        self.assertEqual(
            summary["net_wallet_outflow_paise"],
            summary["true_spend_paise"] + summary["net_friend_float_paise"],
        )        
    def test_equal_split_distributes_odd_paise_deterministically(self):
        # ₹100.00 (10000 paise) split 3 ways -> 3334 + 3333 + 3333 = 10000
        splits = calculate_equal_splits(10000, [self.aryan, self.aman, self.priya])
        shares = [share for _, share in splits]
        self.assertEqual(shares, [3334, 3333, 3333])
        self.assertEqual(sum(shares), 10000)

    def test_shared_split_equal_custom_and_delete_flow(self):
        self.client.force_login(self.aryan)

        # Equal 3-way split of ₹100.00 (tests odd-paisa handling end-to-end)
        self.client.post(
            reverse("ledger:add_split"),
            {
                "description": "Chai & samosas",
                "category": "Food",
                "total_inr": "100.00",
                "payer_name": "aryan",
                "split_mode": "EQUAL",
                "split_user": ["aryan", "aman", "priya"],
                "split_amount": ["", "", ""],
            },
        )
        # Custom 2-way split paid by Priya (₹300 total: ₹100 Aryan, ₹200 Priya)
        self.client.post(
            reverse("ledger:add_split"),
            {
                "description": "Lab printouts",
                "category": "Books",
                "total_inr": "300.00",
                "payer_name": "priya",
                "split_mode": "CUSTOM",
                "split_user": ["aryan", "priya"],
                "split_amount": ["100.00", "200.00"],
            },
        )

        summary = get_account_summary(self.aryan)
        self.assertEqual(summary["net_wallet_outflow_paise"], 10000)
        self.assertEqual(summary["true_spend_paise"], 13334)       # ₹33.34 + ₹100.00
        self.assertEqual(summary["net_friend_float_paise"], -3334) # Aman +33.33, Priya -66.67
        self.assertEqual(
            summary["net_wallet_outflow_paise"],
            summary["true_spend_paise"] + summary["net_friend_float_paise"],
        )

        # Delete the first transaction and confirm identity still holds
        tx = Transaction.objects.get(description="Chai & samosas")
        self.client.post(reverse("ledger:delete_transaction", args=[tx.id]))
        self.assertEqual(Transaction.objects.count(), 1)

        after = get_account_summary(self.aryan)
        self.assertEqual(
            after["net_wallet_outflow_paise"],
            after["true_spend_paise"] + after["net_friend_float_paise"],
        )    
    def test_demo_sessions_are_isolated_per_visitor(self):
        client_a = self.client_class()
        client_b = self.client_class()

        client_a.post(reverse("ledger:demo_login"))
        client_b.post(reverse("ledger:demo_login"))

        demo_a_id = client_a.session["_auth_user_id"]
        demo_b_id = client_b.session["_auth_user_id"]
        self.assertNotEqual(demo_a_id, demo_b_id)

        # Visitor A logs an extra ₹500 expense; Visitor B's summary stays untouched
        client_a.post(
            reverse("ledger:add_expense"),
            {"description": "Books", "category": "Study", "amount_inr": "500.00"},
        )
        summary_a = get_account_summary(User.objects.get(id=demo_a_id))
        summary_b = get_account_summary(User.objects.get(id=demo_b_id))
        self.assertEqual(summary_a["true_spend_paise"] - summary_b["true_spend_paise"], 50000)

    def test_private_ghost_contacts_do_not_collide_across_users(self):
        user_a = User.objects.create_user(username="user_a", password="password123")
        user_b = User.objects.create_user(username="user_b", password="password123")

        # Both users log an IOU with a friend named "Vikram"
        self.client.force_login(user_a)
        self.client.post(
            reverse("ledger:add_iou"),
            {
                "direction": "YOU_PAID",
                "friend_name": "Vikram",
                "description": "Bus ticket",
                "category": "Travel",
                "amount_inr": "100.00",
            },
        )

        self.client.force_login(user_b)
        self.client.post(
            reverse("ledger:add_iou"),
            {
                "direction": "YOU_PAID",
                "friend_name": "Vikram",
                "description": "Lunch",
                "category": "Food",
                "amount_inr": "250.00",
            },
        )

        # A real person named "Vikram" can still sign up and sees zero leaked data
        self.client.logout()
        res = self.client.post(
            reverse("ledger:signup"),
            {"username": "Vikram", "password": "password123", "confirm_password": "password123"},
        )
        self.assertRedirects(res, reverse("ledger:dashboard"))
        real_vikram = User.objects.get(username="Vikram", is_ghost=False)
        self.assertEqual(get_net_friend_balances(real_vikram), [])

        # Explicit '@Vikram' links directly to the real registered user
        self.client.force_login(user_a)
        self.client.post(
            reverse("ledger:add_iou"),
            {
                "direction": "YOU_PAID",
                "friend_name": "@Vikram",
                "description": "Shared Uber",
                "category": "Travel",
                "amount_inr": "150.00",
            },
        )
        vikram_balances = get_net_friend_balances(real_vikram)
        self.assertEqual(len(vikram_balances), 1)
        self.assertEqual(vikram_balances[0]["net_paise"], -15000)    