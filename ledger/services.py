from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import BigIntegerField, Case, F, Q, Sum, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Budget, LedgerSplit, Transaction


def format_inr(paise: int) -> str:
    """Convert integer paise (e.g., 500000) into formatted rupees ('5,000.00')."""
    return f"{paise / 100:,.2f}"


def create_transaction(
    *,
    payer,
    description: str,
    category: str,
    tx_type: str,
    total_paise: int,
    splits: list,
    tx_date=None,
) -> Transaction:
    """
    Atomically create a Transaction and its LedgerSplit rows.
    `splits` is a list of (User, share_paise) tuples.
    """
    if total_paise <= 0:
        raise ValidationError("Total amount must be greater than zero.")
    if not splits:
        raise ValidationError("At least one split participant is required.")

    seen_user_ids = set()
    split_sum = 0
    for user, share_paise in splits:
        if share_paise <= 0:
            raise ValidationError("Every split share must be greater than zero.")
        if user.id in seen_user_ids:
            raise ValidationError("Duplicate participant in split rows.")
        seen_user_ids.add(user.id)
        split_sum += share_paise

    # Zero-Sum Guardrail (same check as Day 1 Query 4, now enforced BEFORE saving)
    if split_sum != total_paise:
        raise ValidationError(
            f"Split sum ({split_sum} paise) does not match total ({total_paise} paise)."
        )

    # Settlement Guardrail (no self-settlements)
    if tx_type == Transaction.TxType.SETTLEMENT:
        if len(splits) != 1:
            raise ValidationError("A settlement must have exactly one recipient.")
        if splits[0][0].id == payer.id:
            raise ValidationError("You cannot record a settlement with yourself.")

    # Atomic block: Transaction + all Splits save together, or ALL roll back on error
    with transaction.atomic():
        tx = Transaction.objects.create(
            payer=payer,
            description=description,
            category=category,
            tx_type=tx_type,
            total_paise=total_paise,
            tx_date=tx_date or timezone.localdate(),
        )
        LedgerSplit.objects.bulk_create(
            [
                LedgerSplit(transaction=tx, user=user, share_paise=share_paise)
                for user, share_paise in splits
            ]
        )
    return tx


def get_monthly_budget_summary(user, month_year: str) -> list[dict]:
    """Mirrors Day 1 Query 1: True-Share spend per budgeted category for 'YYYY-MM'."""
    year, month = map(int, month_year.split("-"))

    spend_rows = (
        LedgerSplit.objects.filter(
            user=user,
            transaction__tx_date__year=year,
            transaction__tx_date__month=month,
        )
        .exclude(transaction__tx_type=Transaction.TxType.SETTLEMENT)
        .values("transaction__category")
        .annotate(spent_paise=Sum("share_paise"))
    )
    spend_by_category = {
        row["transaction__category"]: row["spent_paise"] for row in spend_rows
    }

    budgets = Budget.objects.filter(user=user, month_year=month_year).order_by("category")
    results = []
    for b in budgets:
        spent = spend_by_category.get(b.category, 0)
        remaining = b.limit_paise - spent
        raw_pct = round((spent / b.limit_paise) * 100)
        results.append(
            {
                "category": b.category,
                "limit_paise": b.limit_paise,
                "spent_paise": spent,
                "remaining_paise": remaining,
                "limit_inr": format_inr(b.limit_paise),
                "spent_inr": format_inr(spent),
                "remaining_inr": format_inr(abs(remaining)),
                "is_over_budget": remaining < 0,
                "percent_used": raw_pct,
                "bar_width": min(raw_pct, 100),
            }
        )
    return results


def get_net_friend_balances(user) -> list[dict]:
    """
    Mirrors Day 1 Query 6: Live net balance per friend (includes settlements & auto-netting).
    Positive = they owe you | Negative = you owe them | 0 = hidden from active list.
    """
    splits = LedgerSplit.objects.filter(
        (Q(transaction__payer=user) & ~Q(user=user))
        | (~Q(transaction__payer=user) & Q(user=user))
    ).select_related("transaction__payer", "user")

    by_friend = {}
    for split in splits:
        if split.transaction.payer_id == user.id:
            friend = split.user
            delta = split.share_paise
        else:
            friend = split.transaction.payer
            delta = -split.share_paise

        if friend.id not in by_friend:
            by_friend[friend.id] = {"friend": friend, "net_paise": 0}
        by_friend[friend.id]["net_paise"] += delta

    active = [
        {
            "friend": entry["friend"],
            "net_paise": entry["net_paise"],
            "abs_inr": format_inr(abs(entry["net_paise"])),
            "owes_you": entry["net_paise"] > 0,
        }
        for entry in by_friend.values()
        if entry["net_paise"] != 0
    ]
    active.sort(key=lambda item: item["net_paise"], reverse=True)
    return active


def get_account_summary(user) -> dict:
    """
    Mirrors Day 1 Query 3: Complete Double-Entry Identity Check.
    Net Wallet Outflow MUST always equal True Personal Spend + Net Friend Float.
    """
    paid_out = Transaction.objects.filter(payer=user).aggregate(
        total=Coalesce(Sum("total_paise"), 0)
    )["total"]

    settlements_received = LedgerSplit.objects.filter(
        user=user,
        transaction__tx_type=Transaction.TxType.SETTLEMENT,
    ).aggregate(total=Coalesce(Sum("share_paise"), 0))["total"]

    net_wallet_outflow = paid_out - settlements_received

    true_spend = (
        LedgerSplit.objects.filter(user=user)
        .exclude(transaction__tx_type=Transaction.TxType.SETTLEMENT)
        .aggregate(total=Coalesce(Sum("share_paise"), 0))["total"]
    )

    net_friend_float = LedgerSplit.objects.filter(
        (Q(transaction__payer=user) & ~Q(user=user))
        | (~Q(transaction__payer=user) & Q(user=user))
    ).aggregate(
        total=Coalesce(
            Sum(
                Case(
                    When(transaction__payer=user, then="share_paise"),
                    default=F("share_paise") * -1,
                    output_field=BigIntegerField(),
                )
            ),
            0,
        )
    )["total"]

    return {
        "net_wallet_outflow_paise": net_wallet_outflow,
        "true_spend_paise": true_spend,
        "net_friend_float_paise": net_friend_float,
        "net_wallet_outflow_inr": format_inr(net_wallet_outflow),
        "true_spend_inr": format_inr(true_spend),
        "net_friend_float_inr": format_inr(abs(net_friend_float)),
        "friend_float_is_negative": net_friend_float < 0,
    }