"""Cards & accounts a person tracks (shown on the Expenses page AND the Profile page).

Endpoints (all need a signed-in user, otherwise 401)
    GET    /api/accounts          -> {accounts: [...], limit, remaining, plaid_available}
    POST   /api/accounts          add a card/account by hand -> 201 {account}
    PUT    /api/accounts/<id>     change one      (also PATCH)  -> {account}
    DELETE /api/accounts/<id>     remove it AND the expenses that belong to it -> {ok, removed_expenses}

An account is
    {id, name, kind, kind_label, last4, balance, source, institution_name}
      kind     "credit_card" | "checking" | "savings"
      last4    last four digits (or null). NEVER the full number, see below
      balance  dollars, or null if not entered. For a credit card it is the amount owed
      source   "manual" (typed in) | "plaid" (linked through a bank, see plaid_routes.py)

A person can track at most 5 (MAX_TRACKED_ACCOUNTS in validation.py; manual and Plaid
accounts count together). The database also enforces it with a trigger.

SAFETY: this app does not store card numbers, expiry dates or CVV codes. "last4" is
the only card digits kept, and anything longer is rejected on purpose.

POST body (names in brackets are also accepted)
    name                     required, max 60 characters, e.g. "Chase Sapphire"
    kind [type]              "credit_card" (default if left out), "checking" or "savings"
    last4 [lastFour]         optional, exactly 4 digits
    balance [amount]         optional dollars, e.g. 250.75
"""

import os
import sqlite3

from flask import Blueprint, current_app, g, jsonify

from auth import json_body, login_required
from db_connection import db
from validation import (
    ACCOUNT_KINDS,
    MAX_BALANCE_DOLLARS,
    MAX_TRACKED_ACCOUNTS,
    pick,
    validate_account_kind,
    validate_last4,
    validate_money,
    validate_title,
)

accounts_bp = Blueprint("accounts", __name__, url_prefix="/api/accounts")

LIMIT_MESSAGE = (
    f"You can track up to {MAX_TRACKED_ACCOUNTS} cards/accounts. "
    "Remove one to add another."
)

# columns every query below selects, so account_json() always has what it needs
ACCOUNT_COLUMNS = (
    "a.tracked_account_id, a.name, a.kind, a.last4, a.balance_cents, a.source, "
    "a.item_id, i.institution_name"
)
ACCOUNT_FROM = (
    "tracked_accounts a LEFT JOIN plaid_items i ON i.item_id = a.item_id"
)


def account_json(row):
    return {
        "id": row["tracked_account_id"],
        "name": row["name"],
        "kind": row["kind"],
        "kind_label": ACCOUNT_KINDS[row["kind"]],
        "last4": row["last4"],
        "balance": None if row["balance_cents"] is None else row["balance_cents"] / 100,
        "source": row["source"],
        "institution_name": row["institution_name"],
        # The same values under the names the React bank pages read (they were made for Plaid)
        "current_balance": None if row["balance_cents"] is None else row["balance_cents"] / 100,
        "subtype": row["kind"].replace("_", " "),     # checking | savings | credit card
        "mask": row["last4"],
    }


def account_label(name, last4):
    """How an account is named in a list: 'Chase Sapphire ...1234'."""
    return f"{name} ...{last4}" if last4 else name


def plaid_available():
    """True when the Plaid routes are loaded AND the keys are set (so Connect can work)."""
    return bool(
        current_app.config.get("PLAID_ENABLED")
        and os.environ.get("PLAID_CLIENT_ID")
        and os.environ.get("PLAID_SECRET")
    )


def _load(conn, user_id, account_id):
    return conn.execute(
        f"SELECT {ACCOUNT_COLUMNS} FROM {ACCOUNT_FROM} "
        "WHERE a.tracked_account_id = ? AND a.user_id = ?",
        (account_id, user_id),
    ).fetchone()


def count_accounts(conn, user_id):
    return conn.execute(
        "SELECT COUNT(*) FROM tracked_accounts WHERE user_id = ?", (user_id,)
    ).fetchone()[0]


@accounts_bp.get("")
@login_required
def list_accounts():
    with db() as conn:
        rows = conn.execute(
            f"SELECT {ACCOUNT_COLUMNS} FROM {ACCOUNT_FROM} "
            "WHERE a.user_id = ? ORDER BY a.tracked_account_id",
            (g.user["user_id"],),
        ).fetchall()
    return jsonify(
        accounts=[account_json(r) for r in rows],
        limit=MAX_TRACKED_ACCOUNTS,
        remaining=max(MAX_TRACKED_ACCOUNTS - len(rows), 0),
        plaid_available=plaid_available(),
    )


@accounts_bp.post("")
@login_required
def create_account():
    data = json_body()
    name, error1 = validate_title(pick(data, "name"), "Name", 60)
    kind, error2 = validate_account_kind(pick(data, "kind", "type", "account_type", default="credit_card"))
    last4, error3 = validate_last4(pick(data, "last4", "lastFour", "last_four"))
    cents, error4 = validate_money(
        pick(data, "balance", "amount"), "Balance",
        allow_zero=True, optional=True, max_dollars=MAX_BALANCE_DOLLARS,
    )
    error = error1 or error2 or error3 or error4
    if error:
        return jsonify(error=error), 400

    user_id = g.user["user_id"]
    try:
        with db() as conn:
            if count_accounts(conn, user_id) >= MAX_TRACKED_ACCOUNTS:
                return jsonify(error=LIMIT_MESSAGE), 409
            cursor = conn.execute(
                "INSERT INTO tracked_accounts (user_id, name, kind, last4, balance_cents, source)"
                " VALUES (?, ?, ?, ?, ?, 'manual')",
                (user_id, name, kind, last4, cents),
            )
            account = account_json(_load(conn, user_id, cursor.lastrowid))
    except sqlite3.IntegrityError:        # the database trigger caught a race
        return jsonify(error=LIMIT_MESSAGE), 409
    return jsonify(account=account), 201


@accounts_bp.route("/<int:account_id>", methods=["PUT", "PATCH"])
@login_required
def update_account(account_id):
    data = json_body()
    user_id = g.user["user_id"]
    changes = {}

    with db() as conn:
        current = _load(conn, user_id, account_id)
        if current is None:
            return jsonify(error="Account not found."), 404

        if "name" in data:
            value, error = validate_title(data["name"], "Name", 60)
            if error:
                return jsonify(error=error), 400
            changes["name"] = value

        detail_keys = [k for k in ("kind", "type", "last4", "lastFour", "last_four", "balance", "amount") if k in data]
        if detail_keys and current["source"] == "plaid":
            return jsonify(
                error="Connected accounts get their details from the bank. You can only rename them."
            ), 400
        if any(k in data for k in ("kind", "type")):
            value, error = validate_account_kind(pick(data, "kind", "type"))
            if error:
                return jsonify(error=error), 400
            changes["kind"] = value
        if any(k in data for k in ("last4", "lastFour", "last_four")):
            value, error = validate_last4(pick(data, "last4", "lastFour", "last_four"))
            if error:
                return jsonify(error=error), 400
            changes["last4"] = value
        if any(k in data for k in ("balance", "amount")):
            value, error = validate_money(
                pick(data, "balance", "amount"), "Balance",
                allow_zero=True, optional=True, max_dollars=MAX_BALANCE_DOLLARS,
            )
            if error:
                return jsonify(error=error), 400
            changes["balance_cents"] = value          # blank clears it

        if not changes:
            return jsonify(error="Nothing to update."), 400

        # Column names come from the fixed keys above, never from user input.
        set_clause = ", ".join(f"{column} = ?" for column in changes)
        conn.execute(
            f"UPDATE tracked_accounts SET {set_clause} WHERE tracked_account_id = ? AND user_id = ?",
            (*changes.values(), account_id, user_id),
        )
        return jsonify(account=account_json(_load(conn, user_id, account_id)))


@accounts_bp.delete("/<int:account_id>")
@login_required
def delete_account(account_id):
    user_id = g.user["user_id"]
    with db() as conn:
        current = _load(conn, user_id, account_id)
        if current is None:
            return jsonify(error="Account not found."), 404

        removed = conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE tracked_account_id = ?", (account_id,)
        ).fetchone()[0]
        conn.execute(           # its expenses go too (ON DELETE CASCADE)
            "DELETE FROM tracked_accounts WHERE tracked_account_id = ? AND user_id = ?",
            (account_id, user_id),
        )
        # If that was the last account of a linked bank, forget the bank link as well so
        # it is not kept (and synced) for nothing.
        if current["item_id"] is not None:
            still_used = conn.execute(
                "SELECT 1 FROM tracked_accounts WHERE item_id = ?", (current["item_id"],)
            ).fetchone()
            investments_use_it = conn.execute(
                "SELECT 1 FROM investment_accounts WHERE item_id = ?", (current["item_id"],)
            ).fetchone()
            if still_used is None and investments_use_it is None:
                conn.execute("DELETE FROM plaid_items WHERE item_id = ?", (current["item_id"],))
    return jsonify(ok=True, removed_expenses=removed)
