from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import BigIntegerField, Case, F, Q, Sum, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Budget, LedgerSplit, Transaction, User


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

def rupees_to_paise(amount: Decimal) -> int:
    """Convert Decimal rupees (e.g., 120.50) into exact integer paise (12050)."""
    return int((amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def get_or_create_ghost_friend(name: str, current_user) -> User:
    """
    Resolve a friend for `current_user`:
    - Prefix with '@' (e.g., '@rahul') to link a real registered TrueLedger account.
    - Otherwise reuse or create a private Ghost Contact owned strictly by `current_user`.
    """
    clean_name = name.strip()
    if not clean_name:
        raise ValidationError("Friend name cannot be empty.")

    self_names = {
        current_user.username.lower(),
        current_user.label.lower(),
        f"@{current_user.username.lower()}",
    }
    if clean_name.lower() in self_names:
        raise ValidationError("You cannot select yourself as the friend.")

    if clean_name.startswith("@"):
        handle = clean_name[1:].strip()
        if not handle:
            raise ValidationError("Enter a username after '@'.")
        registered = User.objects.filter(
            username__iexact=handle, is_ghost=False, is_demo=False
        ).first()
        if not registered:
            raise ValidationError(
                f"No registered user '@{handle}' found. Remove '@' to track them as a private contact."
            )
        return registered

    existing_ghost = User.objects.filter(
        is_ghost=True,
        created_by=current_user,
        display_name__iexact=clean_name,
    ).first()
    if existing_ghost:
        return existing_ghost

    ghost = User(
        username=f"ghost_{current_user.id}_{uuid.uuid4().hex[:8]}",
        display_name=clean_name,
        is_ghost=True,
        created_by=current_user,
    )
    ghost.set_unusable_password()
    ghost.save()
    return ghost


def cleanup_expired_demos(hours: int = 24) -> None:
    """Delete expired demo sandboxes and their private contacts to keep storage clean."""
    cutoff = timezone.now() - timedelta(hours=hours)
    for demo in User.objects.filter(is_demo=True, date_joined__lt=cutoff):
        with transaction.atomic():
            ghost_ids = list(demo.ghost_contacts.values_list("id", flat=True))
            all_ids = [demo.id, *ghost_ids]
            tx_ids = list(
                Transaction.objects.filter(
                    Q(payer_id__in=all_ids) | Q(splits__user_id__in=all_ids)
                )
                .values_list("id", flat=True)
                .distinct()
            )
            Transaction.objects.filter(id__in=tx_ids).delete()
            demo.ghost_contacts.all().delete()
            demo.delete()


def seed_demo_account() -> User:
    """Create a fresh, isolated Demo sandbox for each visitor with pre-populated data."""
    cleanup_expired_demos(hours=24)

    today = timezone.localdate()
    month_year = today.strftime("%Y-%m")

    demo = User(
        username=f"demo_{uuid.uuid4().hex[:8]}",
        display_name="Demo User",
        is_ghost=False,
        is_demo=True,
    )
    demo.set_unusable_password()
    demo.save()

    Budget.objects.create(
        user=demo, category="Food", month_year=month_year, limit_paise=500000
    )
    Budget.objects.create(
        user=demo, category="Travel", month_year=month_year, limit_paise=200000
    )

    aman = get_or_create_ghost_friend("Aman", demo)
    priya = get_or_create_ghost_friend("Priya", demo)
    rohan = get_or_create_ghost_friend("Rohan", demo)

    create_transaction(
        payer=demo,
        description="Canteen coffee",
        category="Food",
        tx_type=Transaction.TxType.EXPENSE,
        total_paise=12000,
        splits=[(demo, 12000)],
        tx_date=today,
    )
    create_transaction(
        payer=demo,
        description="Auto fare for Aman",
        category="Travel",
        tx_type=Transaction.TxType.IOU,
        total_paise=25000,
        splits=[(aman, 25000)],
        tx_date=today,
    )
    create_transaction(
        payer=demo,
        description="Hostel group dinner (4-way)",
        category="Food",
        tx_type=Transaction.TxType.SPLIT,
        total_paise=200000,
        splits=[(demo, 50000), (aman, 50000), (priya, 50000), (rohan, 50000)],
        tx_date=today,
    )
    create_transaction(
        payer=priya,
        description="Movie tickets (2-way)",
        category="Entertainment",
        tx_type=Transaction.TxType.SPLIT,
        total_paise=40000,
        splits=[(demo, 20000), (priya, 20000)],
        tx_date=today,
    )
    create_transaction(
        payer=aman,
        description="Aman partial repayment via UPI",
        category="Settlement",
        tx_type=Transaction.TxType.SETTLEMENT,
        total_paise=30000,
        splits=[(demo, 30000)],
        tx_date=today,
    )

    return demo


def resolve_participant(name: str, current_user) -> User:
    """Resolve a participant name to either the logged-in user or a friend/Ghost Contact."""
    clean_name = name.strip()
    if not clean_name:
        raise ValidationError("Participant name cannot be empty.")
    self_names = {
        current_user.username.lower(),
        current_user.label.lower(),
        f"@{current_user.username.lower()}",
    }
    if clean_name.lower() in self_names:
        return current_user
    return get_or_create_ghost_friend(clean_name, current_user)


def calculate_equal_splits(total_paise: int, participants: list) -> list[tuple]:
    """
    Split `total_paise` evenly across `participants`, distributing any remainder
    paise (+1 each) to the earliest participants so the sum always equals `total_paise`.
    """
    if total_paise <= 0:
        raise ValidationError("Total amount must be greater than zero.")
    if len(participants) < 2:
        raise ValidationError("A shared split requires at least 2 participants.")

    ids = [u.id for u in participants]
    if len(ids) != len(set(ids)):
        raise ValidationError("Duplicate participant found in the split.")
    if total_paise < len(participants):
        raise ValidationError("Total amount is too small to split across everyone.")

    base, remainder = divmod(total_paise, len(participants))
    return [
        (user, base + (1 if idx < remainder else 0))
        for idx, user in enumerate(participants)
    ]


def delete_user_transaction(user, tx_id: int) -> str:
    """
    Delete a transaction only if `user` is the payer or one of its participants.
    CASCADE automatically removes all linked LedgerSplit rows in one step.
    """
    tx = (
        Transaction.objects.filter(Q(payer=user) | Q(splits__user=user), id=tx_id)
        .distinct()
        .first()
    )
    if tx is None:
        raise ValidationError("Transaction not found or you do not have permission to delete it.")
    label = f"{tx.description} (₹{format_inr(tx.total_paise)})"
    tx.delete()
    return label