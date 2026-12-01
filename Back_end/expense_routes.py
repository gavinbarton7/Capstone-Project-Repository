"""Expenses: what a person spent, from their linked bank/cards (Plaid) AND what they
add by hand (cash, anything not on a card).

Endpoints (all need a signed-in user, otherwise 401)
    GET    /api/expenses          list + totals           -> {expenses, total, count, summary, by_account, has_accounts}
    POST   /api/expenses          add one by hand          -> 201 {expense}
    DELETE /api/expenses/<id>     delete one added by hand -> {ok: true}
                                  (bank transactions cannot be deleted here: they come from the bank)

An expense is
    {id, description, title, note, amount, date, date_display, category,
     account_id, account_name, source, source_label}
      description   what it was for ("Haircut", "Trader Joe's"). `title` is the same text
      note          an extra longer note, or null (only when `title` AND `description`
                    were both sent when it was added, or the bank gave one)
      category      always one of the nine names in validation.EXPENSE_CATEGORIES
      amount        dollars, always above 0 (e.g. 4.5)
      date          YYYY-MM-DD as stored;  date_display is the same date in the
                    user's chosen date format (Settings)
      account_id    id of one of the person's tracked cards/accounts, or null for cash
      account_name  e.g. "Chase Sapphire ...1234", or "Cash / other" when account_id is null
      source        "manual" (added by hand) or "plaid" (from the bank)
      source_label  "Manual" or "Automated" (what the Recent expenses list shows)

`summary` (the three boxes at the top of the Expenses page)
    {total_spent, total_expenses, top_categories: [...], top_category: "Dining, Car"}
      With no expenses: 0, 0, [] and "" (the boxes stay blank). A tie shows EVERY tied
      category, in the order of the category list.

GET filters (all optional, in the URL):  /api/expenses?account_id=3&from=2026-11-01&to=2026-11-30
    account_id   a tracked account's id, or "none" for cash / not on a card
    from, to     YYYY-MM-DD (inclusive)
    limit, offset  paging; limit defaults to 100 (max 500). Totals cover ALL matches, not just this page.

POST body (names in brackets are also accepted)
    description [title, name]   required, max 100 characters   e.g. "Haircut"
    amount                required, dollars above 0, up to 2 decimals  e.g. 25 or "25.50" or "$25.50"
    category              required, one of the nine categories (any capitalization)
    date                  optional YYYY-MM-DD, defaults to today, cannot be in the future
    note                  optional longer text, max 500 characters. (If you send both `title`
                          and `description`, `description` is treated as this note)
    account_id            optional, one of your own cards/accounts (leave out for cash)
"""

from datetime import date

from flask import Blueprint, g, jsonify, request

from accounts_routes import account_label
from auth import json_body, login_required
from db_connection import db
from settings_routes import format_date, get_settings
from validation import (
    EXPENSE_CATEGORIES,
    MAX_EXPENSE_DOLLARS,
    pick,
    validate_category,
    validate_description,
    validate_iso_date,
    validate_money,
    validate_title,
)

expenses_bp = Blueprint("expenses", __name__, url_prefix="/api/expenses")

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
    # older rows have no title: fall back to the note, then the category
    main_text = row["title"] or row["description"] or row["category"]
    return {
        "id": row["expense_id"],
        "description": main_text,
        "title": main_text,
        "note": row["description"] if row["title"] else None,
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
        "source_label": "Automated" if row["source"] == "plaid" else "Manual",
    }


def top_categories(rows):
    """[(category, cents), ...] -> every category tied for the highest total, in the
    order of EXPENSE_CATEGORIES. No rows -> []."""
    totals = {}
    for name, cents in rows:
        totals[name] = totals.get(name, 0) + cents
    if not totals:
        return []
    best = max(totals.values())
    order = {name: i for i, name in enumerate(EXPENSE_CATEGORIES)}
    return sorted((n for n, c in totals.items() if c == best), key=lambda n: order.get(n, 99))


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
        category_rows = conn.execute(
            "SELECT c.name, SUM(e.amount_cents) FROM expenses e "
            "  JOIN categories c ON c.category_id = e.category_id "
            f" WHERE {where_sql} GROUP BY c.name",
            params,
        ).fetchall()
        has_accounts = conn.execute(
            "SELECT 1 FROM tracked_accounts WHERE user_id = ? LIMIT 1", (user_id,)
        ).fetchone() is not None

    top = top_categories([(r[0], r[1]) for r in category_rows])
    return jsonify(
        expenses=[expense_json(r, date_format) for r in rows],
        total=total_cents / 100,
        count=count,
        summary={
            "total_spent": total_cents / 100,
            "total_expenses": count,
            "top_categories": top,
            "top_category": ", ".join(top),
        },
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

    # `description` is the text people see. A client that also sends `title` (the older
    # form) gets `description` kept as the longer note instead.
    title_in, note_in = pick(data, "title", "name"), pick(data, "description", "note")
    if isinstance(title_in, str) and title_in.strip():
        main_text, note_text = title_in, note_in
    else:
        main_text, note_text = note_in, None
    title, error1 = validate_title(main_text, "Description")
    cents, error2 = validate_money(pick(data, "amount"), "Amount", max_dollars=MAX_EXPENSE_DOLLARS)
    description, error3 = validate_description(note_text)
    day, error4 = validate_iso_date(pick(data, "date", "expense_date"))
    category, error5 = validate_category(pick(data, "category"))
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
