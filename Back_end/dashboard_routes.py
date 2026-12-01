"""Dashboard + budget plan: the numbers on the Dashboard page.

Endpoints (all need a signed-in user, otherwise 401)
    GET    /api/dashboard   everything the Dashboard page shows, in one call
    GET    /api/budget      the budget plan: {budget: {exists, limits, template (9 boxes, in order), ...}, category_names}
    PUT    /api/budget      "Save budget": {limits: {"Groceries": 200, "Dining": 80, ...}}
    DELETE /api/budget      remove the plan (the Dashboard goes back to "no budget")

------------------------------------------------------------------------------
What the Dashboard buttons do
------------------------------------------------------------------------------
New budget   opens the 9 boxes. Nothing is sent to the server while the person types.
             (GET /api/budget gives the 9 names and the saved amounts to fill them with)
Cancel       closes the boxes. Nothing was sent, so nothing changes.
Save budget  PUT /api/budget with the amounts. "Expense budget plans" now shows the plan.
View all     goes to the Expenses page.
Spending is never typed on this page: it is added up from the Expenses page entries
(expense_routes.py), so adding / deleting an expense there moves the bars here.

GET /api/dashboard ->
  {
    month, year, month_name, month_label       12, 2026, "December", "December 2026"
    first_name                                 for "Welcome back, Ann"
    budget: {
      exists            false until a plan is saved
      monthly_spent     everything spent this month, all categories
      total_budget      the plan's amounts added together
      left_to_spend     total_budget - monthly_spent, never below 0
      percent_used      0-100
      categories        [] with no plan, else one entry per budgeted category:
                        {name, limit, spent, percent, over_budget}
                        (shown as "$spent/$limit" with a bar `percent` wide)
    }
    assets: {
      total             checking + savings balances (credit cards are debt, not counted)
      bank_balance      checking accounts only
      savings           savings accounts only
      connected_accounts  how many cards/accounts are connected (Plaid or typed in)
    }
    recent_transactions  the 5 newest expenses, newest first. Each is the same object as
                         in /api/expenses plus amount_display ("-$12.50")
    monthly_spending     the last 6 months, oldest first:
                         [{month: "Jul", month_number, year, total, current}]
    spending_change      {previous_month_total, difference, percent}
  }

How the plan is stored (schema.sql)
    budgets (month = this month, status "saved")  +  budget_allocations (one row per
    category with an amount above 0) + categories. The ACTIVE plan is the newest saved
    budget, so a plan keeps working in the next month until it is changed.
    Amounts are cents in the database and dollars in the API.
"""

from datetime import date

from flask import Blueprint, g, jsonify

from auth import json_body, login_required
from db_connection import db
from expense_routes import SELECT_EXPENSE, expense_json
from settings_routes import get_settings
from validation import EXPENSE_CATEGORIES, MAX_EXPENSE_DOLLARS, validate_category, validate_money

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]
RECENT_COUNT = 5          # "Recent transactions" shows this many
CHART_MONTHS = 6          # the bar chart shows this many months, the current one last


# =============================================================================
# Small helpers (other files can import these too)
# =============================================================================
def month_start(year, month):
    return date(year, month, 1).isoformat()


def next_month(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def previous_months(year, month, count):
    """[(year, month), ...] oldest first, ending with the given month."""
    result = []
    for back in range(count - 1, -1, -1):
        index = year * 12 + (month - 1) - back
        result.append((index // 12, index % 12 + 1))
    return result


def money(cents):
    return cents / 100


def percent_of(part, whole):
    """part/whole as a whole percent, halves rounded UP (42.5 -> 43), like the React page's Math.round.
    (Python's own round() would give 42.) 0 when whole is 0."""
    return (part * 200 + whole) // (2 * whole) if whole > 0 else 0


def amount_display(dollars):
    """12.5 -> '-$12.50' (the Recent transactions list shows spending with a minus)."""
    return f"-${dollars:,.2f}"


def spent_by_category(conn, user_id, year, month):
    """{category name: cents spent} for one month."""
    end_year, end_month = next_month(year, month)
    rows = conn.execute(
        "SELECT c.name, SUM(e.amount_cents) FROM expenses e"
        "  JOIN categories c ON c.category_id = e.category_id"
        " WHERE e.user_id = ? AND e.expense_date >= ? AND e.expense_date < ?"
        " GROUP BY c.name",
        (user_id, month_start(year, month), month_start(end_year, end_month)),
    ).fetchall()
    return {r[0]: r[1] for r in rows}


def month_total_cents(conn, user_id, year, month):
    return sum(spent_by_category(conn, user_id, year, month).values())


def active_plan(conn, user_id):
    """(budget_id, {category name: cents}) of the newest saved budget, or (None, {})."""
    row = conn.execute(
        "SELECT budget_id FROM budgets WHERE user_id = ? AND status = 'saved'"
        " ORDER BY month DESC, budget_id DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if row is None:
        return None, {}
    rows = conn.execute(
        "SELECT c.name, a.amount_cents FROM budget_allocations a"
        "  JOIN categories c ON c.category_id = a.category_id WHERE a.budget_id = ?",
        (row["budget_id"],),
    ).fetchall()
    return row["budget_id"], {r["name"]: r["amount_cents"] for r in rows}


def budget_summary(conn, user_id, today=None):
    """The `budget` part of /api/dashboard (see the top of this file)."""
    today = today or date.today()
    _, plan = active_plan(conn, user_id)
    spent = spent_by_category(conn, user_id, today.year, today.month)
    monthly_spent = sum(spent.values())
    total_budget = sum(plan.values())

    categories = []
    for name in EXPENSE_CATEGORIES:                 # always in the same order
        limit = plan.get(name, 0)
        if limit <= 0:
            continue
        used = spent.get(name, 0)
        categories.append({
            "name": name,
            "limit": money(limit),
            "spent": money(used),
            "percent": min(100, percent_of(used, limit)),
            "over_budget": used > limit,
        })
    return {
        "exists": bool(plan),
        "monthly_spent": money(monthly_spent),
        "total_budget": money(total_budget),
        "left_to_spend": money(max(total_budget - monthly_spent, 0)),
        "percent_used": min(100, percent_of(monthly_spent, total_budget)),
        "categories": categories,
    }


def assets_summary(conn, user_id):
    rows = conn.execute(
        "SELECT kind, COUNT(*), COALESCE(SUM(balance_cents), 0) FROM tracked_accounts"
        " WHERE user_id = ? GROUP BY kind",
        (user_id,),
    ).fetchall()
    by_kind = {r[0]: (r[1], r[2]) for r in rows}
    checking = by_kind.get("checking", (0, 0))[1]
    savings = by_kind.get("savings", (0, 0))[1]
    return {
        "total": money(checking + savings),
        "bank_balance": money(checking),
        "savings": money(savings),
        "connected_accounts": sum(count for count, _ in by_kind.values()),
    }


def monthly_spending(conn, user_id, today=None):
    """The 6-month bar chart data, oldest first, plus the change against last month."""
    today = today or date.today()
    months = previous_months(today.year, today.month, CHART_MONTHS)
    bars = []
    for year, month in months:
        bars.append({
            "month": MONTH_NAMES[month - 1][:3],      # "Jan", "Feb", ...
            "month_number": month,
            "year": year,
            "total": money(month_total_cents(conn, user_id, year, month)),
            "current": (year, month) == (today.year, today.month),
        })
    previous, current = bars[-2]["total"], bars[-1]["total"]
    change = {
        "previous_month_total": previous,
        "difference": round(current - previous, 2),
        "percent": percent_of(round(abs(current - previous) * 100), round(previous * 100)),
    }
    return bars, change


# =============================================================================
# GET /api/dashboard
# =============================================================================
@dashboard_bp.get("/dashboard")
@login_required
def dashboard():
    user_id = g.user["user_id"]
    today = date.today()
    with db() as conn:
        date_format = get_settings(conn, user_id)["date_format"]
        recent_rows = conn.execute(
            f"{SELECT_EXPENSE} WHERE e.user_id = ? "
            "ORDER BY e.expense_date DESC, e.expense_id DESC LIMIT ?",
            (user_id, RECENT_COUNT),
        ).fetchall()
        recent = []
        for row in recent_rows:
            item = expense_json(row, date_format)
            item["amount_display"] = amount_display(item["amount"])
            recent.append(item)
        bars, change = monthly_spending(conn, user_id, today)
        return jsonify(
            month=today.month,
            year=today.year,
            month_name=MONTH_NAMES[today.month - 1],
            month_label=f"{MONTH_NAMES[today.month - 1]} {today.year}",
            first_name=g.user["first_name"],
            budget=budget_summary(conn, user_id, today),
            assets=assets_summary(conn, user_id),
            recent_transactions=recent,
            monthly_spending=bars,
            spending_change=change,
        )


# =============================================================================
# The budget plan: GET / PUT / DELETE /api/budget
# =============================================================================
def _plan_json(conn, user_id):
    budget_id, plan = active_plan(conn, user_id)
    summary = budget_summary(conn, user_id)
    return {
        "exists": bool(plan),
        "id": budget_id,
        # The 9 boxes of the "New budget" form: every category, 0 when not budgeted
        "limits": {name: money(plan.get(name, 0)) for name in EXPENSE_CATEGORIES},
        # The same 9 boxes as a list, which keeps the order (a JSON object may not)
        "template": [{"name": name, "limit": money(plan.get(name, 0))} for name in EXPENSE_CATEGORIES],
        "total_budget": summary["total_budget"],
        "left_to_spend": summary["left_to_spend"],
        "monthly_spent": summary["monthly_spent"],
        "categories": summary["categories"],
    }


def _remove_active_plan(conn, user_id):
    budget_id, _ = active_plan(conn, user_id)
    if budget_id is not None:
        conn.execute("DELETE FROM budgets WHERE budget_id = ?", (budget_id,))


@dashboard_bp.get("/budget")
@login_required
def read_budget():
    with db() as conn:
        return jsonify(budget=_plan_json(conn, g.user["user_id"]),
                       category_names=EXPENSE_CATEGORIES)


def _read_limits(data):
    """Body -> ({category: cents}, error). Accepts {limits: {name: amount}} (what the
    form sends) or {items: [{title, amount}]} (the older /api/budgets style).
    Blank means 0, an unknown category name is an error."""
    raw = data.get("limits")
    if raw is None and isinstance(data.get("items"), list):
        raw = {}
        for item in data["items"]:
            if isinstance(item, dict):
                raw[str(item.get("title", item.get("name", "")))] = item.get("amount")
    if not isinstance(raw, dict):
        return None, "Send the amount for each category as {limits: {...}}."

    result = {}
    for key, value in raw.items():
        name, _ = validate_category(str(key))      # any capitalization / "rent/mortgage" style
        if name is None:
            return None, f"'{key}' is not a budget category."
        cents, error = validate_money(value, name, allow_zero=True, optional=True,
                                      max_dollars=MAX_EXPENSE_DOLLARS)
        if error:
            return None, error
        result[name] = cents or 0
    return result, None


@dashboard_bp.put("/budget")
@login_required
def save_budget():
    """Save budget: replaces the plan with the amounts sent. A category left out or
    set to 0 is not part of the plan. All amounts 0 = no plan."""
    user_id = g.user["user_id"]
    limits, error = _read_limits(json_body())
    if error:
        return jsonify(error=error), 400

    today = date.today()
    this_month = f"{today.year:04d}-{today.month:02d}"
    with db() as conn:
        # A plan already saved this month is replaced; otherwise this month gets its own
        row = conn.execute(
            "SELECT budget_id FROM budgets WHERE user_id = ? AND status = 'saved' AND month = ?"
            " ORDER BY budget_id DESC LIMIT 1",
            (user_id, this_month),
        ).fetchone()
        budget_id = row["budget_id"] if row else None

        if not any(limits.values()):               # nothing budgeted = no plan at all
            _remove_active_plan(conn, user_id)
            return jsonify(budget=_plan_json(conn, user_id))

        if budget_id is None:
            budget_id = conn.execute(
                "INSERT INTO budgets (user_id, name, month, status) VALUES (?, 'Budget', ?, 'saved')",
                (user_id, this_month),
            ).lastrowid
        else:
            conn.execute("DELETE FROM budget_allocations WHERE budget_id = ?", (budget_id,))
        for name, cents in limits.items():
            if cents <= 0:
                continue
            category_id = conn.execute(
                "SELECT category_id FROM categories WHERE name = ?", (name,)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO budget_allocations (budget_id, category_id, amount_cents)"
                " VALUES (?, ?, ?)", (budget_id, category_id, cents),
            )
        return jsonify(budget=_plan_json(conn, user_id))


@dashboard_bp.delete("/budget")
@login_required
def delete_budget_plan():
    with db() as conn:
        _remove_active_plan(conn, g.user["user_id"])
    return jsonify(ok=True)
