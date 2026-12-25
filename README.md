# TrueLedger — True-Share Expense & IOU Ledger

A full-stack personal budgeting and group expense-splitting web application built with **Django** and **PostgreSQL**, powered by an integer-precision **double-entry accounting engine**.

**Live App:** [https://trueledger-uy5z.onrender.com](https://trueledger-uy5z.onrender.com)  
*(Click **Try 1-Click Demo Account** on the login page to explore an isolated sandbox with pre-seeded data. Hosted on Render's free tier—first load after inactivity takes ~45 seconds to wake up.)*

---

## Why TrueLedger?

Standard expense trackers distort personal budgets whenever you cover a shared bill. If you pay ₹1,200 for a 4-person dinner, your wallet drops by ₹1,200—but your **true food spend** is only ₹300, and the remaining ₹900 is a short-term receivable from friends.

TrueLedger separates **cash flow** from **actual consumption** using a single accounting invariant verified across every query and transaction:

$$\text{Net Wallet Outflow} = \text{True Personal Spend} + \text{Net Friend Float}$$

* **Net Wallet Outflow:** Total cash you paid out minus repayments received.
* **True Personal Spend:** Strictly your consumption share across personal expenses, 1-to-1 IOUs, and shared group splits—this is what drives your monthly category budgets.
* **Net Friend Float:** Auto-netted balance across all friends (positive = friends owe you; negative = you owe friends).

---

## Screenshots

### Dashboard, Accounting Identity & Budgets
![TrueLedger Dashboard](docs/dashboard.png)

### Tabbed Activity Entry & Split Breakdown
![TrueLedger Activity](docs/activity.png)

---

## Key Engineering Highlights

* **Exact Integer Arithmetic (Zero Floating-Point Drift):** All currency values are stored and calculated in **paise** (`BigIntegerField` / integers) rather than floating-point decimals, eliminating rounding leaks across aggregations.
* **Zero-Sum Atomic Transactions:** Every `Transaction` and its child `LedgerSplit` rows are written inside a single database transaction (`transaction.atomic()`), enforcing that $\sum \text{splits} = \text{total\_paise}$ before commit.
* **Deterministic Remainder Distribution:** Odd splits (e.g., ₹100.00 split 3 ways) distribute leftover paise deterministically without losing a single paisa.
* **Multi-Mode Ledger Support:** Handles personal expenses, 1-to-1 IOUs, equal and custom shared group splits, and 1-click settlements (including overpayment detection when a settlement flips balance direction).
* **Privacy-First Contact Isolation:** Plain friend names (e.g., `Aman`) resolve to private, user-scoped ghost contacts (`created_by=user`) rather than leaking global usernames. Linking a real registered user requires an explicit `@username` reference.
* **Ephemeral 1-Click Demo Sandboxes:** Each demo session generates an isolated temporary account (`demo_<uuid>`) with an unusable password and automatic cleanup of expired demo accounts.

---

## Tech Stack & Deployment

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python, Django |
| **Database** | PostgreSQL (Neon — Singapore) in production; SQLite for local dev |
| **Web Server & Static Files** | Gunicorn, WhiteNoise |
| **Hosting** | Render (Singapore region, co-located with Neon for low query latency) |
| **Testing** | Django `TestCase` suite (9 automated tests covering accounting invariants, edge cases, and tenant isolation) |

---

## Project Structure

```text
TrueLedger/
├── config/                 # Django settings (env-driven DB/CSRF/WhiteNoise), root URLs, WSGI
├── ledger/
│   ├── models.py           # User (with ghost/demo scoping), Transaction, LedgerSplit, Budget
│   ├── services.py         # Double-entry engine, paise math, balance netting, demo seeding
│   ├── views.py            # Auth, dashboard aggregation, CRUD & settlement endpoints
│   ├── forms.py            # Validation for expenses, IOUs, splits, settlements, and budgets
│   ├── tests.py            # 9 automated tests (zero-sum, odd-paisa, budgets, isolation)
│   └── templates/ledger/   # Auth & tabbed dashboard UI
├── sql_prototype/          # Early relational schema modeling (schema.sql, seed.sql, queries.sql)
├── docs/                   # Application screenshots
├── manage.py
└── requirements.txt
```

---

## Local Setup

```bash
# 1. Clone the repository
git clone [https://github.com/digitalstudioaa18-cloud/TrueLedger.git](https://github.com/digitalstudioaa18-cloud/TrueLedger.git)
cd TrueLedger

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run migrations and start the development server (uses SQLite locally)
python manage.py migrate
python manage.py runserver
```

### Run Automated Tests

```bash
python manage.py test
```