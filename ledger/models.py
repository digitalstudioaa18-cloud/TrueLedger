from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone


class User(AbstractUser):
    is_ghost = models.BooleanField(default=False)
    is_demo = models.BooleanField(default=False)
    display_name = models.CharField(max_length=150, blank=True, default="")
    created_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="ghost_contacts",
    )

    @property
    def label(self) -> str:
        return self.display_name or self.username

    @property
    def input_ref(self) -> str:
        return self.label if self.is_ghost else f"@{self.username}"

    def __str__(self) -> str:
        return self.label


class Budget(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="budgets",
    )
    category = models.CharField(max_length=50)
    month_year = models.CharField(max_length=7)  # Format: 'YYYY-MM'
    limit_paise = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "category", "month_year"],
                name="unique_user_category_month",
            ),
            models.CheckConstraint(
                condition=Q(limit_paise__gt=0),
                name="budget_limit_positive",
            ),
        ]

    def __str__(self):
        return f"{self.user.username} | {self.category} ({self.month_year}): ₹{self.limit_paise / 100:.2f}"


class Transaction(models.Model):
    class TxType(models.TextChoices):
        EXPENSE = "EXPENSE", "Personal Expense"
        IOU = "IOU", "1-to-1 IOU"
        SPLIT = "SPLIT", "Shared Split"
        SETTLEMENT = "SETTLEMENT", "Settlement"

    payer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.RESTRICT,
        related_name="paid_transactions",
    )
    description = models.CharField(max_length=255)
    category = models.CharField(max_length=50)
    tx_type = models.CharField(
        max_length=15,
        choices=TxType.choices,
        default=TxType.EXPENSE,
    )
    total_paise = models.BigIntegerField()
    tx_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(total_paise__gt=0),
                name="tx_total_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["payer", "tx_date"], name="idx_tx_payer_date"),
        ]

    def __str__(self):
        return f"[{self.tx_type}] {self.description} — ₹{self.total_paise / 100:.2f} ({self.payer.username})"


class LedgerSplit(models.Model):
    transaction = models.ForeignKey(
        Transaction,
        on_delete=models.CASCADE,
        related_name="splits",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.RESTRICT,
        related_name="ledger_splits",
    )
    share_paise = models.BigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["transaction", "user"],
                name="unique_tx_user_split",
            ),
            models.CheckConstraint(
                condition=Q(share_paise__gt=0),
                name="split_share_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["user"], name="idx_split_user"),
            models.Index(fields=["transaction"], name="idx_split_tx"),
        ]

    def __str__(self):
        return f"{self.user.username} — ₹{self.share_paise / 100:.2f} (Tx #{self.transaction_id})"
