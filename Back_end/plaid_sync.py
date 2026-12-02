"""Saving what Plaid sends back: linked accounts and transactions.

This file has NO Plaid library in it. plaid_routes.py talks to Plaid and hands plain
Python dicts to the functions here, which only touch the database. That keeps the
rules (what counts as an expense, how duplicates are avoided, the 5-account limit)
in one place that can be tested without a Plaid account.

WHAT HAPPENS
  save_link()   after a person connects a bank: remember the bank connection
                (plaid_items) and turn its accounts into tracked_accounts, up to
                the limit of 5 per person.
  sync_item()   ask Plaid "what is new since last time?" (a bookmark called the
                cursor is kept in plaid_items.sync_cursor) and apply the changes to
                the expenses table: added, modified and removed transactions.

WHICH TRANSACTIONS BECOME EXPENSES
  Plaid shows money going OUT as a positive amount and money coming IN as negative.
  Only money going out is kept. These are skipped:
    - money in (refunds, paychecks, deposits)
    - transfers between accounts, and credit card payments (they would be counted
      twice: once as the card purchases and once as the payment)
    - accounts that are not tracked (the person removed them, or the 5-account limit)
    - amounts not in US dollars
  A transaction is stored once: Plaid's transaction id is unique in the database, so
  syncing twice never duplicates anything.

SECURITY NOTE
  plaid_items.access_token lets anyone holding it read that person's bank data. It is
  stored as plain text for now (Plaid SANDBOX tokens only). Before real bank data is
  ever used, encrypt it inside store_access_token()/read_access_token() below: those
  two functions are the only places that touch it.
"""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from validation import MAX_TRACKED_ACCOUNTS
from dev_logging import log_event

MAX_PAGES = 50      # safety stop so a bad cursor can never loop forever

# Plaid's categories -> the nine categories the app uses (validation.EXPENSE_CATEGORIES).
# Looked up by the detailed category first, then the primary one, else "Other".
# (A credit card PAYMENT is skipped on purpose, see SKIP_DETAILED: the purchases are
# already counted, so the "Credit Card" category is for expenses typed in by hand.)
DETAILED_CATEGORY_NAMES = {
    "FOOD_AND_DRINK_GROCERIES": "Groceries",
    "RENT_AND_UTILITIES_RENT": "Rent / Mortgage",
    "LOAN_PAYMENTS_MORTGAGE_PAYMENT": "Rent / Mortgage",
    "LOAN_PAYMENTS_CAR_PAYMENT": "Car",
}
CATEGORY_NAMES = {
    "ENTERTAINMENT": "Entertainment",
    "FOOD_AND_DRINK": "Dining",
    "GENERAL_MERCHANDISE": "Shopping",
    "HOME_IMPROVEMENT": "Shopping",
    "RENT_AND_UTILITIES": "Utilities",
    "TRANSPORTATION": "Car",
}
DEFAULT_CATEGORY = "Other"
SKIP_PRIMARY = {"INCOME", "TRANSFER_IN", "TRANSFER_OUT"}
SKIP_DETAILED = {"LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"}

SAVINGS_SUBTYPES = {"savings", "money market", "cd", "cash management", "hsa"}


# =============================================================================
# Small helpers
# =============================================================================
def store_access_token(token):
    """Hook: turn the token into what is saved in the database (encrypt here later)."""
    return token


def read_access_token(item_row):
    """Hook: the opposite of store_access_token (decrypt here later)."""
    return item_row["access_token"]


def plain(value):
    """Plaid library enums -> plain text; everything else unchanged."""
    return getattr(value, "value", value)


def to_cents(dollars):
    """12.34 -> 1234 (rounded to the nearest cent). None / junk -> None."""
    if dollars is None or isinstance(dollars, bool):
        return None
    try:
        return int((Decimal(str(dollars)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return None


def kind_from_plaid(account_type, subtype):
    """Plaid account type/subtype -> our kind, or None for accounts we do not track
    (loans, investments, ...)."""
    account_type, subtype = str(plain(account_type) or "").lower(), str(plain(subtype) or "").lower()
    if account_type == "credit":
        return "credit_card"
    if account_type == "depository":
        return "savings" if subtype in SAVINGS_SUBTYPES else "checking"
    return None


def _category_id(conn, name):
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
    return conn.execute("SELECT category_id FROM categories WHERE name = ?", (name,)).fetchone()[0]


# =============================================================================
# After a person connects a bank
# =============================================================================
def save_link(conn, user_id, plaid_item_id, access_token, institution_name, accounts):
    """Save the bank connection and its accounts.

    accounts: list of dicts with account_id, name, mask, type, subtype, current_balance
              (the shape plaid_routes.py builds).
    Returns {"item_id": <our id>, "accounts": [the same dicts + "id" and "status"]} where
    status is "added", "exists", "skipped_limit" (the 5-account limit) or "skipped_type"
    (a loan/investment account, not tracked).
    """
    item = conn.execute(
        "SELECT item_id, user_id FROM plaid_items WHERE plaid_item_id = ?", (plaid_item_id,)
    ).fetchone()
    stored = store_access_token(access_token)
    institution_name = (institution_name or "Linked bank").strip()[:100] or "Linked bank"
    if item is None:
        item_id = conn.execute(
            "INSERT INTO plaid_items (user_id, plaid_item_id, access_token, institution_name)"
            " VALUES (?, ?, ?, ?)",
            (user_id, plaid_item_id, stored, institution_name),
        ).lastrowid
    else:
        if item["user_id"] != user_id:
            raise ValueError("This bank connection belongs to another account.")
        item_id = item["item_id"]
        conn.execute(
            "UPDATE plaid_items SET access_token = ?, institution_name = ? WHERE item_id = ?",
            (stored, institution_name, item_id),
        )

    used = conn.execute(
        "SELECT COUNT(*) FROM tracked_accounts WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    results = []
    for account in accounts:
        result = dict(account, id=None)
        kind = kind_from_plaid(account.get("type"), account.get("subtype"))
        balance = to_cents(account.get("current_balance"))
        last4 = account.get("mask") if re.fullmatch(r"[0-9]{4}", str(account.get("mask") or "")) else None

        existing = conn.execute(
            "SELECT tracked_account_id, user_id FROM tracked_accounts WHERE plaid_account_id = ?",
            (account["account_id"],),
        ).fetchone()

        if kind is None:
            result["status"] = "skipped_type"
        elif existing is not None:
            if existing["user_id"] != user_id:
                raise ValueError("This account belongs to another account.")
            conn.execute(     # keep the name (the person may have renamed it); refresh the rest
                "UPDATE tracked_accounts SET balance_cents = ?, last4 = ?, item_id = ?"
                " WHERE tracked_account_id = ?",
                (balance, last4, item_id, existing["tracked_account_id"]),
            )
            result.update(id=existing["tracked_account_id"], status="exists")
        elif used >= MAX_TRACKED_ACCOUNTS:
            result["status"] = "skipped_limit"
        else:
            name = (account.get("name") or "Account").strip()[:60] or "Account"
            result["id"] = conn.execute(
                "INSERT INTO tracked_accounts"
                " (user_id, name, kind, last4, balance_cents, source, item_id, plaid_account_id)"
                " VALUES (?, ?, ?, ?, ?, 'plaid', ?, ?)",
                (user_id, name, kind, last4, balance, item_id, account["account_id"]),
            ).lastrowid
            result["status"] = "added"
            used += 1
        results.append(result)
    return {"item_id": item_id, "accounts": results}


# =============================================================================
# Applying transactions
# =============================================================================
def expense_from_transaction(tx):
    """One Plaid transaction (a dict) -> {"title", "description", "cents", "date", "category"}
    or None when it should not be an expense (see the rules at the top of this file)."""
    cents = to_cents(tx.get("amount"))
    if cents is None or cents <= 0:
        return None
    if tx.get("iso_currency_code") not in (None, "USD"):
        return None

    category = tx.get("personal_finance_category") or {}
    primary, detailed = plain(category.get("primary")), plain(category.get("detailed"))
    if primary in SKIP_PRIMARY or detailed in SKIP_DETAILED:
        return None

    day = str(tx.get("date") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return None
    try:
        date.fromisoformat(day)
    except ValueError:
        return None

    name = (tx.get("name") or "").strip()
    merchant = (tx.get("merchant_name") or "").strip()
    return {
        "title": (merchant or name or "Transaction")[:100],
        "description": name[:500] if merchant and name and name != merchant else None,
        "cents": cents,
        "date": day,
        "category": (DETAILED_CATEGORY_NAMES.get(detailed)
                     or CATEGORY_NAMES.get(primary, DEFAULT_CATEGORY)),
    }


def _save_transaction(conn, user_id, tracked_account_id, tx):
    """Insert the transaction as an expense, or update it if it is already there.
    Returns "added", "modified", "removed" (it stopped being an expense) or "skipped"."""
    plaid_id = tx.get("transaction_id")
    expense = expense_from_transaction(tx)
    if expense is None:
        deleted = conn.execute(
            "DELETE FROM expenses WHERE plaid_transaction_id = ? AND user_id = ?", (plaid_id, user_id)
        ).rowcount
        return "removed" if deleted else "skipped"

    category_id = _category_id(conn, expense["category"])
    updated = conn.execute(
        "UPDATE expenses SET category_id = ?, amount_cents = ?, title = ?, description = ?,"
        " expense_date = ?, tracked_account_id = ?"
        " WHERE plaid_transaction_id = ? AND user_id = ?",
        (category_id, expense["cents"], expense["title"], expense["description"], expense["date"],
         tracked_account_id, plaid_id, user_id),
    ).rowcount
    if updated:
        return "modified"
    conn.execute(
        "INSERT INTO expenses (user_id, category_id, amount_cents, title, description, expense_date,"
        " source, tracked_account_id, plaid_transaction_id) VALUES (?, ?, ?, ?, ?, ?, 'plaid', ?, ?)",
        (user_id, category_id, expense["cents"], expense["title"], expense["description"],
         expense["date"], tracked_account_id, plaid_id),
    )
    return "added"


def sync_item(conn, item, fetch_page):
    """Pull everything new for ONE bank connection and apply it.

    item        a plaid_items row (item_id, user_id, access_token, sync_cursor)
    fetch_page  function(access_token, cursor) -> {"added": [...], "modified": [...],
                "removed": [{"transaction_id"}...], "next_cursor": str, "has_more": bool,
                "accounts": [...]}  (plaid_routes.py provides the real one)
    Call it inside `with db() as conn:`. If anything fails the whole sync is undone, the
    cursor included, so the next try starts from the same place (nothing is lost or doubled).
    Returns {"added", "modified", "removed", "skipped"} counts.
    """
    user_id = item["user_id"]
    tracked = {
        row["plaid_account_id"]: row["tracked_account_id"]
        for row in conn.execute(
            "SELECT plaid_account_id, tracked_account_id FROM tracked_accounts WHERE item_id = ?",
            (item["item_id"],),
        )
    }
    totals = {"added": 0, "modified": 0, "removed": 0, "skipped": 0}
    cursor = item["sync_cursor"]

    for _ in range(MAX_PAGES):
        page = fetch_page(read_access_token(item), cursor)

        for tx in list(page.get("added") or []) + list(page.get("modified") or []):
            account_id = tracked.get(tx.get("account_id"))
            if account_id is None:                       # an account we do not track
                totals["skipped"] += 1
                continue
            outcome = _save_transaction(conn, user_id, account_id, tx)
            totals[outcome] += 1

        for gone in page.get("removed") or []:
            totals["removed"] += conn.execute(
                "DELETE FROM expenses WHERE plaid_transaction_id = ? AND user_id = ? AND source = 'plaid'",
                (gone.get("transaction_id"), user_id),
            ).rowcount

        for account in page.get("accounts") or []:       # fresh balances
            cents = to_cents((account.get("balances") or {}).get("current"))
            if account.get("account_id") in tracked and cents is not None:
                conn.execute(
                    "UPDATE tracked_accounts SET balance_cents = ? WHERE plaid_account_id = ?",
                    (cents, account["account_id"]),
                )

        cursor = page.get("next_cursor") or cursor
        if not page.get("has_more"):
            break

    conn.execute("UPDATE plaid_items SET sync_cursor = ? WHERE item_id = ?", (cursor, item["item_id"]))
    return totals


def sync_user(conn, user_id, fetch_page):
    """sync_item() for every bank connection of a person; returns the summed counts
    plus "items" (how many connections) and "errors" (messages for the ones that failed)."""
    totals = {"added": 0, "modified": 0, "removed": 0, "skipped": 0, "items": 0, "errors": []}
    items = conn.execute(
        "SELECT item_id, user_id, access_token, sync_cursor, institution_name"
        "  FROM plaid_items WHERE user_id = ?"
        # a bank linked only for investments has no transactions to pull: leave it out
        "   AND (EXISTS (SELECT 1 FROM tracked_accounts t WHERE t.item_id = plaid_items.item_id)"
        "        OR NOT EXISTS (SELECT 1 FROM investment_accounts a WHERE a.item_id = plaid_items.item_id))",
        (user_id,),
    ).fetchall()
    for item in items:
        totals["items"] += 1
        conn.execute("SAVEPOINT one_item")      # a failing bank must not undo the others
        try:
            counts = sync_item(conn, item, fetch_page)
        except Exception as error:               # network trouble, bank needs re-login, ...
            conn.execute("ROLLBACK TO one_item")
            log_event("api", "plaid_sync_failed", "ERROR", error=error, institution=item["institution_name"])
            totals["errors"].append(f"Could not update {item['institution_name']}.")
        else:
            for key in ("added", "modified", "removed", "skipped"):
                totals[key] += counts[key]
        finally:
            conn.execute("RELEASE one_item")
    return totals
