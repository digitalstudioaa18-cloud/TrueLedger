from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone

from .models import Transaction
from .services import (
    format_inr,
    get_account_summary,
    get_monthly_budget_summary,
    get_net_friend_balances,
)


@login_required
def dashboard(request):
    user = request.user
    month_year = request.GET.get("month") or timezone.localdate().strftime("%Y-%m")

    recent_qs = (
        Transaction.objects.filter(Q(payer=user) | Q(splits__user=user))
        .select_related("payer")
        .distinct()
        .order_by("-tx_date", "-id")[:10]
    )
    recent_transactions = [
        {
            "description": tx.description,
            "category": tx.category,
            "tx_type_label": tx.get_tx_type_display(),
            "payer_name": tx.payer.username,
            "tx_date": tx.tx_date,
            "total_inr": format_inr(tx.total_paise),
        }
        for tx in recent_qs
    ]

    context = {
        "month_year": month_year,
        "summary": get_account_summary(user),
        "budgets": get_monthly_budget_summary(user, month_year),
        "friend_balances": get_net_friend_balances(user),
        "recent_transactions": recent_transactions,
    }
    return render(request, "ledger/dashboard.html", context)