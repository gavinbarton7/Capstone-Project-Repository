"""Expenses: what a person spent, from their linked bank/cards (Plaid) AND what they
add by hand (cash)

Endpoints (all need a signed-in user, otherwise 401)
    GET    /api/expenses          list + totals           -> {expenses, total, count, by_account, has_accounts}
    POST   /api/expenses          add one by hand          -> 201 {expense}
    DELETE /api/expenses/<id>     delete one added by hand -> {ok: true}
                                  (bank transactions cannot be deleted here: they come from the bank)

An expense is
    {id, title, description, amount, date, date_display, category,
     account_id, account_name, source}
      amount        dollars, always above 0 (e.g. 4.5)
      date          YYYY-MM-DD as stored;  date_display is the same date in the
                    user's chosen date format (Settings)
      account_id    id of one of the person's tracked cards/accounts, or null for cash
      account_name  e.g. "Chase Sapphire ...1234", or "Cash / other" when account_id is null
      source        "manual" (added by hand) or "plaid" (from the bank)

GET filters (all optional, in the URL):  /api/expenses?account_id=3&from=2026-11-01&to=2026-11-30
    account_id   a tracked account's id, or "none" for cash / not on a card
    from, to     YYYY-MM-DD (inclusive)
    limit, offset  paging; limit defaults to 100 (max 500). Totals cover ALL matches, not just this page

POST body (names in brackets are also accepted)
    title [name]          required, max 100 characters       e.g. "Haircut"
    amount                required, dollars above 0, up to 2 decimals  e.g. 25 or "25.50" or "$25.50"
    description [note]    optional, max 500 characters
    date                  optional YYYY-MM-DD, defaults to today, cannot be in the future
    account_id            optional, one of your own cards/accounts (leave out for cash)
    category              optional, defaults to "Other"
"""

from datetime import date

from flask import Blueprint, g, jsonify, request

from accounts_routes import account_label
from auth import json_body, login_required
from db_connection import db
from settings_routes import format_date, get_settings
from validation import (
    MAX_EXPENSE_DOLLARS,
    pick,
    validate_description,
    validate_iso_date,
    validate_money,
    validate_title,
)

expenses_bp = Blueprint("expenses", __name__, url_prefix="/api/expenses")

DEFAULT_CATEGORY = "Other"
CASH_LABEL = "Cash / other"
MAX_PAGE_SIZE = 500

SELECT_EXPENSE = (
    "SELECT e.expense_id, e.title, e.description, e.amount_cents, e.expense_date, e.source, "
    "       e.tracked_account_id, c.name AS category, a.name AS account_name, a.last4 AS account_last4 "
    "  FROM expenses e "
    "  JOIN categories c ON c.category_id = e.category_id "
    "  LEFT JOIN tracked_accounts a ON a.tracked_account_id = e.tracked_account_id "
)


def expense_json(row, date_format):
    return {
        "id": row["expense_id"],
        # older rows have no title: fall back to the note, then the category
        "title": row["title"] or row["description"] or row["category"],
        "description": row["description"],
        "amount": row["amount_cents"] / 100,
        "date": row["expense_date"],
        "date_display": format_date(row["expense_date"], date_format),
        "category": row["category"],
        "account_id": row["tracked_account_id"],
        "account_name": (
            account_label(row["account_name"], row["account_last4"])
            if row["tracked_account_id"] is not None else CASH_LABEL
        ),
        "source": row["source"],
    }


def _int_arg(name, default, low, high):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default, None
    try:
        value = int(raw)
    except ValueError:
        return None, f"{name} must be a whole number."
    if not low <= value <= high:
        return None, f"{name} must be between {low} and {high}."
    return value, None


@expenses_bp.get("")
@login_required
def list_expenses():
    user_id = g.user["user_id"]

    # ---- build the WHERE part from the URL filters (only ever `?` values) ----
    where, params = ["e.user_id = ?"], [user_id]

    account = request.args.get("account_id")
    if account not in (None, ""):
        if account.lower() in ("none", "cash", "manual"):
            where.append("e.tracked_account_id IS NULL")
        elif account.isdigit():
            where.append("e.tracked_account_id = ?")
            params.append(int(account))
        else:
            return jsonify(error="account_id must be a number or 'none'."), 400

    for arg, operator in (("from", ">="), ("to", "<=")):
        value, error = validate_iso_date(request.args.get(arg), arg, allow_future=True)
        if error:
            return jsonify(error=error), 400
        if value:
            where.append(f"e.expense_date {operator} ?")
            params.append(value)

    limit, error = _int_arg("limit", 100, 1, MAX_PAGE_SIZE)
    offset, error2 = _int_arg("offset", 0, 0, 10_000_000)
    if error or error2:
        return jsonify(error=error or error2), 400

    where_sql = " AND ".join(where)
    with db() as conn:
        date_format = get_settings(conn, user_id)["date_format"]
        rows = conn.execute(
            f"{SELECT_EXPENSE} WHERE {where_sql} "
            "ORDER BY e.expense_date DESC, e.expense_id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
        count, total_cents = conn.execute(
            f"SELECT COUNT(*), COALESCE(SUM(e.amount_cents), 0) FROM expenses e WHERE {where_sql}",
            params,
        ).fetchone()
        groups = conn.execute(
            "SELECT e.tracked_account_id, a.name, a.last4, SUM(e.amount_cents) AS cents "
            "  FROM expenses e LEFT JOIN tracked_accounts a ON a.tracked_account_id = e.tracked_account_id "
            f" WHERE {where_sql} GROUP BY e.tracked_account_id ORDER BY cents DESC",
            params,
        ).fetchall()
        has_accounts = conn.execute(
            "SELECT 1 FROM tracked_accounts WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone() is not None

    return jsonify(
        expenses=[expense_json(r, date_format) for r in rows],
        total=total_cents / 100,
        count=count,
        by_account=[
            {
                "account_id": g_["tracked_account_id"],
                "name": account_label(g_["name"], g_["last4"]) if g_["tracked_account_id"] is not None else CASH_LABEL,
                "total": g_["cents"] / 100,
            }
            for g_ in groups
        ],
        has_accounts=has_accounts,   # False -> the page can invite the person to add a card
    )


@expenses_bp.post("")
@login_required
def create_expense():
    data = json_body()
    user_id = g.user["user_id"]

    title, error1 = validate_title(pick(data, "title", "name"), "Title")
    cents, error2 = validate_money(pick(data, "amount"), "Amount", max_dollars=MAX_EXPENSE_DOLLARS)
    description, error3 = validate_description(pick(data, "description", "note"))
    day, error4 = validate_iso_date(pick(data, "date", "expense_date"))
    category = DEFAULT_CATEGORY
    if pick(data, "category") not in (None, ""):
        category, error5 = validate_title(pick(data, "category"), "Category", 50)
    else:
        error5 = None
    error = error1 or error2 or error3 or error4 or error5
    if error:
        return jsonify(error=error), 400

    # optional: which card/account it was paid with
    account_id = pick(data, "account_id", "accountId")
    if account_id in ("", None):
        account_id = None
    elif isinstance(account_id, bool) or not str(account_id).isdigit():
        return jsonify(error="Choose one of your own cards/accounts."), 400
    else:
        account_id = int(account_id)

    with db() as conn:
        if account_id is not None:
            mine = conn.execute(
                "SELECT 1 FROM tracked_accounts WHERE tracked_account_id = ? AND user_id = ?",
                (account_id, user_id),
            ).fetchone()
            if mine is None:
                return jsonify(error="Choose one of your own cards/accounts."), 400

        conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (category,))
        category_id = conn.execute(
            "SELECT category_id FROM categories WHERE name = ?", (category,)
        ).fetchone()["category_id"]

        cursor = conn.execute(
            "INSERT INTO expenses (user_id, category_id, amount_cents, title, description,"
            " expense_date, source, tracked_account_id)"
            " VALUES (?, ?, ?, ?, ?, ?, 'manual', ?)",
            (user_id, category_id, cents, title, description,
             day or date.today().isoformat(), account_id),
        )
        row = conn.execute(f"{SELECT_EXPENSE} WHERE e.expense_id = ?", (cursor.lastrowid,)).fetchone()
        date_format = get_settings(conn, user_id)["date_format"]
        return jsonify(expense=expense_json(row, date_format)), 201


@expenses_bp.delete("/<int:expense_id>")
@login_required
def delete_expense(expense_id):
    with db() as conn:
        row = conn.execute(
            "SELECT source FROM expenses WHERE expense_id = ? AND user_id = ?",
            (expense_id, g.user["user_id"]),
        ).fetchone()
        if row is None:
            return jsonify(error="Expense not found."), 404
        if row["source"] != "manual":
            return jsonify(
                error="Bank transactions can't be deleted here. They come from your bank."
            ), 400
        conn.execute("DELETE FROM expenses WHERE expense_id = ?", (expense_id,))
    return jsonify(ok=True)
