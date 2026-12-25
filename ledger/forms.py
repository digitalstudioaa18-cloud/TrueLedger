import re
from decimal import Decimal

from django import forms

from .models import User

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class PersonalExpenseForm(forms.Form):
    description = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={"placeholder": "e.g., Canteen coffee"}),
    )
    category = forms.CharField(
        max_length=50,
        initial="Food",
        widget=forms.TextInput(attrs={"placeholder": "Food, Travel, Books..."}),
    )
    amount_inr = forms.DecimalField(
        label="Amount (₹)",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "120.00"}),
    )
    tx_date = forms.DateField(
        label="Date",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class IouForm(forms.Form):
    DIRECTION_CHOICES = [
        ("YOU_PAID", "I paid for friend (they owe me)"),
        ("FRIEND_PAID", "Friend paid for me (I owe them)"),
    ]
    direction = forms.ChoiceField(choices=DIRECTION_CHOICES)
    friend_name = forms.CharField(
        label="Friend",
        max_length=150,
        widget=forms.TextInput(
            attrs={"placeholder": "Type or pick friend name", "list": "known-friends"}
        ),
    )
    description = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={"placeholder": "e.g., Auto fare / Cab"}),
    )
    category = forms.CharField(
        max_length=50,
        initial="Travel",
        widget=forms.TextInput(attrs={"placeholder": "Travel, Food..."}),
    )
    amount_inr = forms.DecimalField(
        label="Amount (₹)",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "250.00"}),
    )
    tx_date = forms.DateField(
        label="Date",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class SettlementForm(forms.Form):
    DIRECTION_CHOICES = [
        ("RECEIVED", "Friend paid me back"),
        ("PAID", "I paid friend back"),
    ]
    direction = forms.ChoiceField(choices=DIRECTION_CHOICES)
    friend_name = forms.CharField(
        label="Friend",
        max_length=150,
        widget=forms.TextInput(
            attrs={"placeholder": "Friend name", "list": "known-friends"}
        ),
    )
    amount_inr = forms.DecimalField(
        label="Amount (₹)",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "300.00"}),
    )
    note = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Optional (e.g., UPI repayment)"}),
    )
    tx_date = forms.DateField(
        label="Date",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )


class BudgetForm(forms.Form):
    category = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={"placeholder": "Food, Travel, Books..."}),
    )
    month_year = forms.CharField(
        label="Month (YYYY-MM)",
        max_length=7,
        widget=forms.TextInput(attrs={"placeholder": "2026-12"}),
    )
    limit_inr = forms.DecimalField(
        label="Monthly Limit (₹)",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "5000.00"}),
    )

    def clean_month_year(self):
        value = self.cleaned_data["month_year"].strip()
        if not MONTH_RE.match(value):
            raise forms.ValidationError("Use YYYY-MM format (for example, 2026-12).")
        return value


class SignupForm(forms.Form):
    username = forms.CharField(max_length=150)
    password = forms.CharField(min_length=6, widget=forms.PasswordInput)
    confirm_password = forms.CharField(min_length=6, widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if username.lower().startswith(("demo_", "ghost_")):
            raise forms.ValidationError("Usernames cannot start with 'demo_' or 'ghost_'.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("That username is already taken.")
        return username

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") != cleaned.get("confirm_password"):
            raise forms.ValidationError("Passwords do not match.")
        return cleaned
class SharedSplitForm(forms.Form):
    SPLIT_MODE_CHOICES = [
        ("EQUAL", "Split Equally (auto odd-paisa handling)"),
        ("CUSTOM", "Custom Exact Amounts"),
    ]
    description = forms.CharField(
        max_length=255,
        widget=forms.TextInput(attrs={"placeholder": "e.g., Hostel group dinner"}),
    )
    category = forms.CharField(
        max_length=50,
        initial="Food",
        widget=forms.TextInput(attrs={"placeholder": "Food, Travel, Entertainment..."}),
    )
    total_inr = forms.DecimalField(
        label="Total Bill (₹)",
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.02"),
        widget=forms.NumberInput(attrs={"step": "0.01", "placeholder": "2000.00"}),
    )
    payer_name = forms.CharField(
        label="Paid By",
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={"placeholder": "Leave blank if you paid", "list": "known-friends"}
        ),
    )
    split_mode = forms.ChoiceField(label="Split Mode", choices=SPLIT_MODE_CHOICES)
    tx_date = forms.DateField(
        label="Date",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )