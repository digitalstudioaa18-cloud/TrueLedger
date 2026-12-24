from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Budget, LedgerSplit, Transaction, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "is_ghost", "is_staff")
    list_filter = ("is_ghost", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("TrueLedger", {"fields": ("is_ghost",)}),
    )


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "month_year", "limit_inr")
    list_filter = ("month_year", "category")

    @admin.display(description="Limit (₹)")
    def limit_inr(self, obj):
        return f"₹{obj.limit_paise / 100:.2f}"


class LedgerSplitInline(admin.TabularInline):
    model = LedgerSplit
    extra = 2


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("description", "payer", "category", "tx_type", "total_inr", "tx_date")
    list_filter = ("tx_type", "category", "tx_date")
    inlines = [LedgerSplitInline]

    @admin.display(description="Total (₹)")
    def total_inr(self, obj):
        return f"₹{obj.total_paise / 100:.2f}"


@admin.register(LedgerSplit)
class LedgerSplitAdmin(admin.ModelAdmin):
    list_display = ("transaction", "user", "share_inr")

    @admin.display(description="Share (₹)")
    def share_inr(self, obj):
        return f"₹{obj.share_paise / 100:.2f}"