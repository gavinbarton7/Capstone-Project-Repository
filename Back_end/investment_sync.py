"""Investments from Plaid: save what Plaid reports and turn it into what the page shows.

The Investments page shows ONLY what Plaid pulls from a linked bank or brokerage:
every investment account (brokerage, 401(k), IRA, Roth IRA, ...) with its value and
what it holds. Nothing here is typed in by hand and nothing is a market-price list.

This file has no Flask and no Plaid library in it (like plaid_sync.py), so it is easy to
test. plaid_routes.py is the only file that talks to Plaid; it passes a function
`fetch_holdings(access_token)` that returns Plaid's answer as plain dicts:

    {"accounts":   [{account_id, name, official_name, mask, type, subtype, balances: {current, ...}}],
     "holdings":   [{account_id, security_id, quantity, institution_price, institution_value, cost_basis}],
     "securities": [{security_id, name, ticker_symbol, type, is_cash_equivalent}]}

When Plaid cannot answer for a bank (it does not offer investments, the person has not
agreed to share them, the login expired ...) the function raises FetchError and that
bank is reported in `errors` while the others still refresh.

Saved in two tables (schema.sql): investment_accounts and investment_holdings. Each
refresh REPLACES what was saved for that bank, so the page always matches Plaid's
latest answer and closed accounts disappear.
"""

from plaid_sync import plain, read_access_token, to_cents

# =============================================================================
# Names shown on the page
# =============================================================================
# Plaid account subtype -> label. Anything not listed is shown in Title Case.
SUBTYPE_LABELS = {
    "401k": "401(k)", "401a": "401(a)", "403b": "403(b)", "457b": "457(b)",
    "ira": "IRA", "roth": "Roth IRA", "roth 401k": "Roth 401(k)",
    "sep ira": "SEP IRA", "simple ira": "SIMPLE IRA", "rollover": "Rollover IRA",
    "brokerage": "Brokerage", "cash management": "Cash management", "hsa": "HSA",
    "529": "529 college savings", "education savings account": "Education savings",
    "pension": "Pension", "profit sharing plan": "Profit sharing plan", "keogh": "Keogh",
    "stock plan": "Stock plan", "trust": "Trust", "ugma": "UGMA", "utma": "UTMA",
    "non-taxable brokerage account": "Brokerage (non-taxable)", "other": "Other investment",
    "sipp": "SIPP", "isa": "ISA", "lif": "LIF", "lira": "LIRA", "rrsp": "RRSP", "tfsa": "TFSA",
}
# Which subtypes count as retirement accounts (for the grouping on the page)
RETIREMENT_SUBTYPES = {
    "401k", "401a", "403b", "457b", "ira", "roth", "roth 401k", "sep ira", "simple ira",
    "rollover", "pension", "profit sharing plan", "keogh", "sipp", "lif", "lira", "rrsp",
}
SECURITY_TYPE_LABELS = {
    "equity": "Stock", "etf": "ETF", "mutual fund": "Mutual fund", "fixed income": "Bond",
    "cash": "Cash", "derivative": "Derivative", "cryptocurrency": "Crypto", "loan": "Loan",
    "other": "Other",
}


class FetchError(Exception):
    """Plaid could not give investments for one bank. `code` is Plaid's error code
    (e.g. "PRODUCTS_NOT_SUPPORTED"), `message` is for the developer logs and `friendly` is
    a sentence that is safe to show the person."""

    def __init__(self, code, message, friendly=None):
        super().__init__(message)
        self.code = code or "UNKNOWN"
        self.message = message
        self.friendly = friendly or "Plaid could not read the investments for this bank right now."


def subtype_label(subtype):
    subtype = (subtype or "").strip().lower()
    return SUBTYPE_LABELS.get(subtype) or (subtype.title() if subtype else "Investment")


def group_of(subtype):
    return "Retirement" if (subtype or "").strip().lower() in RETIREMENT_SUBTYPES else "Investment"


# =============================================================================
# Saving what Plaid returned
# =============================================================================
def _dollars_to_cents(value):
    return to_cents(value)


def save_holdings(conn, user_id, item_id, response):
    """Replace the saved investment accounts + holdings of one bank with Plaid's answer.
    Returns {"accounts": how many, "holdings": how many}."""
    securities = {s["security_id"]: s for s in (response.get("securities") or [])}
    seen = []
    holdings_saved = 0

    for account in response.get("accounts") or []:
        account_type = str(plain(account.get("type")) or "investment").lower()
        if account_type != "investment":
            continue                               # only investment accounts belong on this page
        balances = account.get("balances") or {}
        subtype = str(plain(account.get("subtype")) or "").lower()
        mask = str(account.get("mask") or "")[:10] or None
        existing = conn.execute(
            "SELECT investment_account_id, user_id FROM investment_accounts WHERE plaid_account_id = ?",
            (account["account_id"],),
        ).fetchone()
        if existing is not None and existing["user_id"] != user_id:
            raise ValueError("This account belongs to another account.")

        values = (
            (account.get("name") or "Investment account").strip()[:100] or "Investment account",
            (account.get("official_name") or None),
            subtype, mask, _dollars_to_cents(balances.get("current")),
            str(balances.get("iso_currency_code") or "USD")[:3],
        )
        if existing is None:
            account_row = conn.execute(
                "INSERT INTO investment_accounts"
                " (user_id, item_id, plaid_account_id, name, official_name, subtype, mask, balance_cents, currency)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, item_id, account["account_id"], *values),
            ).lastrowid
        else:
            account_row = existing["investment_account_id"]
            conn.execute(
                "UPDATE investment_accounts SET name = ?, official_name = ?, subtype = ?, mask = ?,"
                " balance_cents = ?, currency = ?, item_id = ?, updated_at = datetime('now')"
                " WHERE investment_account_id = ?",
                (*values, item_id, account_row),
            )
            conn.execute("DELETE FROM investment_holdings WHERE investment_account_id = ?", (account_row,))
        seen.append(account_row)

        for holding in response.get("holdings") or []:
            if holding.get("account_id") != account["account_id"]:
                continue
            security = securities.get(holding.get("security_id")) or {}
            quantity = holding.get("quantity")
            price = holding.get("institution_price")
            value = _dollars_to_cents(holding.get("institution_value"))
            if value is None and quantity is not None and price is not None:
                value = _dollars_to_cents(quantity * price)
            name = (security.get("name") or security.get("ticker_symbol") or "Unnamed holding").strip()[:120]
            conn.execute(
                "INSERT INTO investment_holdings"
                " (investment_account_id, security_name, ticker, security_type, quantity, price, value_cents, cost_basis_cents)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (account_row, name, (security.get("ticker_symbol") or None),
                 str(plain(security.get("type")) or "other").lower(),
                 quantity, price, value, _dollars_to_cents(holding.get("cost_basis"))),
            )
            holdings_saved += 1

    # accounts Plaid no longer reports for this bank (closed / removed) disappear
    marks = ",".join("?" for _ in seen)
    conn.execute(
        f"DELETE FROM investment_accounts WHERE item_id = ? AND user_id = ?"
        + (f" AND investment_account_id NOT IN ({marks})" if seen else ""),
        (item_id, user_id, *seen),
    )
    return {"accounts": len(seen), "holdings": holdings_saved}


# =============================================================================
# Refreshing from Plaid
# =============================================================================
def refresh_item(conn, item, fetch_holdings):
    """Pull and save one bank. Returns (summary, None) or (None, FetchError)."""
    try:
        response = fetch_holdings(read_access_token(item))
    except FetchError as error:
        return None, error
    return save_holdings(conn, item["user_id"], item["item_id"], response), None


def refresh_user(conn, user_id, fetch_holdings):
    """Pull and save every bank the person has linked.

    Returns {"items": banks tried, "accounts": n, "holdings": n,
             "errors": [{"institution", "code", "message"(for the person), "detail"(for logs)}]}.
    A bank that does not offer investments (a normal checking-only bank) is NOT an error:
    it is listed under "no_investments" instead.
    """
    items = conn.execute(
        "SELECT item_id, user_id, access_token, institution_name FROM plaid_items WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    totals = {"items": len(items), "accounts": 0, "holdings": 0, "errors": [], "no_investments": []}
    for item in items:
        summary, error = refresh_item(conn, item, fetch_holdings)
        if error is None:
            totals["accounts"] += summary["accounts"]
            totals["holdings"] += summary["holdings"]
        elif error.code in NOT_AN_ERROR_CODES:
            # The bank simply has no investments for this person (or they did not agree
            # to share them). Anything saved earlier for it is no longer valid.
            conn.execute("DELETE FROM investment_accounts WHERE item_id = ?", (item["item_id"],))
            totals["no_investments"].append(item["institution_name"])
        else:
            totals["errors"].append({
                "institution": item["institution_name"], "code": error.code,
                "message": error.friendly, "detail": error.message,
            })
    return totals


# Plaid codes that just mean "this bank has no investments for you"
NOT_AN_ERROR_CODES = {"PRODUCTS_NOT_SUPPORTED", "NO_INVESTMENT_ACCOUNTS", "NO_INVESTMENT_AUTH_ACCOUNTS"}


# =============================================================================
# What the page shows
# =============================================================================
def _dollars(cents):
    return None if cents is None else cents / 100


def investments_payload(conn, user_id, format_date_text=lambda iso: iso):
    """Everything the Investments page needs, from what is saved.

    {
      investments: [one per investment account, largest first:
        {id, name, official_name, type ("401(k)"), subtype, group ("Retirement"|"Investment"),
         symbol ("···· 1234" or null), mask, institution_name, value, holdings_value,
         updated_at, updated_display,
         holdings: [{name, ticker, type, quantity, price, value, cost_basis, gain}]}],
      total_value, account_count, holding_count,
      by_subtype: [{subtype, label, group, count, total}],
      last_updated, last_updated_display,
      has_linked_banks:  the person has linked at least one bank/brokerage
    }
    `value` is what the bank says the account is worth (falls back to the holdings added up).
    """
    rows = conn.execute(
        "SELECT a.*, i.institution_name FROM investment_accounts a"
        " JOIN plaid_items i ON i.item_id = a.item_id WHERE a.user_id = ?",
        (user_id,),
    ).fetchall()

    investments = []
    for row in rows:
        holding_rows = conn.execute(
            "SELECT * FROM investment_holdings WHERE investment_account_id = ?"
            " ORDER BY COALESCE(value_cents, 0) DESC, security_name",
            (row["investment_account_id"],),
        ).fetchall()
        holdings = []
        for h in holding_rows:
            value, cost = _dollars(h["value_cents"]), _dollars(h["cost_basis_cents"])
            holdings.append({
                "name": h["security_name"],
                "ticker": h["ticker"],
                "type": SECURITY_TYPE_LABELS.get(h["security_type"], h["security_type"].title()),
                "quantity": h["quantity"],
                "price": h["price"],
                "value": value,
                "cost_basis": cost,
                "gain": round(value - cost, 2) if value is not None and cost is not None else None,
            })
        holdings_value = round(sum(h["value"] or 0 for h in holdings), 2)
        balance = _dollars(row["balance_cents"])
        investments.append({
            "id": row["investment_account_id"],
            "name": row["name"],
            "official_name": row["official_name"],
            "type": subtype_label(row["subtype"]),
            "subtype": row["subtype"],
            "group": group_of(row["subtype"]),
            "symbol": f"···· {row['mask']}" if row["mask"] else None,
            "mask": row["mask"],
            "institution_name": row["institution_name"],
            "value": balance if balance is not None else holdings_value,
            "holdings_value": holdings_value,
            "updated_at": row["updated_at"],
            "updated_display": format_date_text(row["updated_at"][:10]),
            "holdings": holdings,
        })
    investments.sort(key=lambda a: (-(a["value"] or 0), a["name"]))

    groups = {}
    for account in investments:
        entry = groups.setdefault(account["subtype"], {
            "subtype": account["subtype"], "label": account["type"], "group": account["group"],
            "count": 0, "total": 0.0,
        })
        entry["count"] += 1
        entry["total"] = round(entry["total"] + (account["value"] or 0), 2)
    last = max((a["updated_at"] for a in investments), default=None)

    return {
        "investments": investments,
        "total_value": round(sum(a["value"] or 0 for a in investments), 2),
        "account_count": len(investments),
        "holding_count": sum(len(a["holdings"]) for a in investments),
        "by_subtype": sorted(groups.values(), key=lambda g: -g["total"]),
        "last_updated": last,
        "last_updated_display": format_date_text(last[:10]) if last else None,
        "has_linked_banks": conn.execute(
            "SELECT 1 FROM plaid_items WHERE user_id = ?", (user_id,)
        ).fetchone() is not None,
    }
