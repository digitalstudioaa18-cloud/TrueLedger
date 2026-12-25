from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    BudgetForm,
    IouForm,
    PersonalExpenseForm,
    SettlementForm,
    SignupForm,
)
from .models import Budget, Transaction, User
from .services import (
    create_transaction,
    format_inr,
    get_account_summary,
    get_monthly_budget_summary,
    get_net_friend_balances,
    get_or_create_ghost_friend,
    rupees_to_paise,
    seed_demo_account,
)


def login_view(request):
    if request.user.is_authenticated:
        return redirect("ledger:dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("ledger:dashboard")
        messages.error(request, "Invalid username or password.")

    return render(
        request,
        "ledger/auth.html",
        {"mode": "login", "signup_form": SignupForm()},
    )


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("ledger:dashboard")

    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = User.objects.create_user(
            username=form.cleaned_data["username"],
            password=form.cleaned_data["password"],
        )
        login(request, user)
        messages.success(request, f"Welcome to TrueLedger, {user.username}!")
        return redirect("ledger:dashboard")

    return render(
        request,
        "ledger/auth.html",
        {"mode": "signup", "signup_form": form},
    )


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("ledger:login")


@require_POST
def demo_login_view(request):
    demo_user = seed_demo_account()
    login(request, demo_user)
    messages.success(
        request,
        "Signed into the Demo Account — explore True-Share budgets, IOUs, and auto-netted balances.",
    )
    return redirect("ledger:dashboard")


@login_required
def dashboard(request):
    user = request.user
    today = timezone.localdate()
    month_year = request.GET.get("month") or today.strftime("%Y-%m")

    recent_qs = (
        Transaction.objects.filter(Q(payer=user) | Q(splits__user=user))
        .select_related("payer")
        .distinct()
        .order_by("-tx_date", "-id")[:15]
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

    known_friends = list(
        User.objects.exclude(id=user.id)
        .filter(
            Q(ledger_splits__transaction__payer=user)
            | Q(paid_transactions__splits__user=user)
        )
        .distinct()
        .values_list("username", flat=True)
        .order_by("username")
    )

    context = {
        "month_year": month_year,
        "summary": get_account_summary(user),
        "budgets": get_monthly_budget_summary(user, month_year),
        "friend_balances": get_net_friend_balances(user),
        "recent_transactions": recent_transactions,
        "known_friends": known_friends,
        "expense_form": PersonalExpenseForm(initial={"tx_date": today}),
        "iou_form": IouForm(initial={"tx_date": today}),
        "settlement_form": SettlementForm(initial={"tx_date": today}),
        "budget_form": BudgetForm(initial={"month_year": month_year}),
    }
    return render(request, "ledger/dashboard.html", context)


@login_required
@require_POST
def add_expense(request):
    form = PersonalExpenseForm(request.POST)
    if form.is_valid():
        paise = rupees_to_paise(form.cleaned_data["amount_inr"])
        try:
            create_transaction(
                payer=request.user,
                description=form.cleaned_data["description"].strip(),
                category=form.cleaned_data["category"].strip(),
                tx_type=Transaction.TxType.EXPENSE,
                total_paise=paise,
                splits=[(request.user, paise)],
                tx_date=form.cleaned_data["tx_date"],
            )
            messages.success(
                request,
                f"Logged personal expense: {form.cleaned_data['description']} (₹{format_inr(paise)}).",
            )
        except ValidationError as exc:
            messages.error(request, exc.message)
    else:
        messages.error(request, "Please check the Personal Expense fields and try again.")
    return redirect("ledger:dashboard")


@login_required
@require_POST
def add_iou(request):
    form = IouForm(request.POST)
    if form.is_valid():
        paise = rupees_to_paise(form.cleaned_data["amount_inr"])
        try:
            friend = get_or_create_ghost_friend(
                form.cleaned_data["friend_name"], request.user
            )
            if form.cleaned_data["direction"] == "YOU_PAID":
                payer = request.user
                splits = [(friend, paise)]
            else:
                payer = friend
                splits = [(request.user, paise)]

            create_transaction(
                payer=payer,
                description=form.cleaned_data["description"].strip(),
                category=form.cleaned_data["category"].strip(),
                tx_type=Transaction.TxType.IOU,
                total_paise=paise,
                splits=splits,
                tx_date=form.cleaned_data["tx_date"],
            )
            messages.success(
                request,
                f"Recorded 1-to-1 IOU with {friend.username} (₹{format_inr(paise)}).",
            )
        except ValidationError as exc:
            messages.error(request, exc.message)
    else:
        messages.error(request, "Please check the IOU fields and try again.")
    return redirect("ledger:dashboard")


@login_required
@require_POST
def add_settlement(request):
    form = SettlementForm(request.POST)
    if form.is_valid():
        paise = rupees_to_paise(form.cleaned_data["amount_inr"])
        try:
            friend = get_or_create_ghost_friend(
                form.cleaned_data["friend_name"], request.user
            )
            before_map = {
                b["friend"].id: b["net_paise"]
                for b in get_net_friend_balances(request.user)
            }
            before_balance = before_map.get(friend.id, 0)

            if form.cleaned_data["direction"] == "RECEIVED":
                payer = friend
                recipient = request.user
                default_note = f"{friend.username} repaid via settlement"
            else:
                payer = request.user
                recipient = friend
                default_note = f"Repaid {friend.username} via settlement"

            create_transaction(
                payer=payer,
                description=form.cleaned_data["note"].strip() or default_note,
                category="Settlement",
                tx_type=Transaction.TxType.SETTLEMENT,
                total_paise=paise,
                splits=[(recipient, paise)],
                tx_date=form.cleaned_data["tx_date"],
            )

            # Check if settlement flipped the balance direction (overpayment notice)
            after_map = {
                b["friend"].id: b["net_paise"]
                for b in get_net_friend_balances(request.user)
            }
            after_balance = after_map.get(friend.id, 0)
            if (before_balance > 0 and after_balance < 0) or (
                before_balance < 0 and after_balance > 0
            ):
                messages.warning(
                    request,
                    f"Settlement of ₹{format_inr(paise)} with {friend.username} recorded — note: this exceeded the open balance and flipped who owes whom.",
                )
            else:
                messages.success(
                    request,
                    f"Recorded ₹{format_inr(paise)} settlement with {friend.username}.",
                )
        except ValidationError as exc:
            messages.error(request, exc.message)
    else:
        messages.error(request, "Please check the Settlement fields and try again.")
    return redirect("ledger:dashboard")


@login_required
@require_POST
def set_budget(request):
    form = BudgetForm(request.POST)
    if form.is_valid():
        category = form.cleaned_data["category"].strip()
        month_year = form.cleaned_data["month_year"]
        limit_paise = rupees_to_paise(form.cleaned_data["limit_inr"])
        Budget.objects.update_or_create(
            user=request.user,
            category=category,
            month_year=month_year,
            defaults={"limit_paise": limit_paise},
        )
        messages.success(
            request,
            f"Saved {category} budget for {month_year}: ₹{format_inr(limit_paise)}.",
        )
    else:
        messages.error(request, "Invalid budget input. Use YYYY-MM for month and a positive limit.")
    return redirect("ledger:dashboard")