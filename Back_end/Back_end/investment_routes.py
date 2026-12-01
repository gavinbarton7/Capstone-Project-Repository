"""Investments page: the top 5 ETFs and top 5 mutual funds.

Endpoint (needs a signed-in user, otherwise 401)
    GET /api/investments/top-funds
        -> {
             etfs:         [ {rank, ticker, name, price, change_percent, quote_date, quote_date_display, source}, ... 5 ],
             mutual_funds: [ ... 5 ],
             ranked_by:    "assets under management, largest first",
             list_reviewed:"2026-11-28",
             source:       "live" | "cached" | "snapshot" | "mixed" | "unavailable",
             message:      a sentence to show under the table ("Prices refreshed today." ...),
             updated:      the date prices were last refreshed, or null
           }
      price          dollars per share, or null when no price is known yet
      change_percent change since the previous close, e.g. 0.41 means +0.41%, or null
      source         per fund: "live" (fetched today), "cached" (an earlier day),
                     "snapshot" (built-in numbers), "unavailable" (no price at all)

Prices are fetched at most once a day. How, and what happens when that fails, is
explained at the top of market_data.py.

    GET /api/plaid/investments
        -> {investments: [{id, name, type, symbol, value}]}   the person's OWN holdings
           (the `investments` table), which the React Investments page reads. Empty for now.

The top-funds list is general market information, the same for everyone.
"""

from flask import Blueprint, g, jsonify

import market_data
from auth import login_required
from db_connection import db
from settings_routes import format_date, get_settings

investments_bp = Blueprint("investments", __name__, url_prefix="/api/investments")

# The React Investments page asks /api/plaid/investments for the person's OWN holdings.
# It is a separate blueprint so it exists even when plaid_routes.py (and the plaid
# packages) are not installed.
holdings_bp = Blueprint("holdings", __name__, url_prefix="/api/plaid")


@holdings_bp.get("/investments")
@login_required
def my_investments():
    """-> {investments: [{id, name, type, symbol, value}]}  the rows of the `investments`
    table (value in dollars). Empty list until a person has holdings."""
    with db() as conn:
        rows = conn.execute(
            "SELECT investment_id, type, ticker, value_cents FROM investments"
            " WHERE user_id = ? ORDER BY investment_id", (g.user["user_id"],),
        ).fetchall()
    return jsonify(investments=[
        {"id": r["investment_id"], "name": r["ticker"], "type": r["type"],
         "symbol": r["ticker"], "value": r["value_cents"] / 100}
        for r in rows
    ])


@investments_bp.get("/top-funds")
@login_required
def top_funds():
    with db() as conn:
        data = market_data.get_top_funds(conn)
        date_format = get_settings(conn, g.user["user_id"])["date_format"]
    for key in ("etfs", "mutual_funds"):
        for fund in data[key]:
            fund["quote_date_display"] = format_date(fund["quote_date"], date_format)
    return jsonify(data)
