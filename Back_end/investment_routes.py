"""Investments page: the investment accounts Plaid reports (brokerage, 401(k), IRA, Roth IRA ...).

Nothing is typed in and no market prices are fetched. The page only DISPLAYS what was
pulled from Plaid and saved by investment_sync.py. Pulling happens in plaid_routes.py
(POST /api/plaid/investments/refresh, and once automatically when a bank is linked).

Endpoints (need a signed-in user, otherwise 401)
    GET /api/investments
        -> {investments: [...], total_value, account_count, holding_count,
            by_subtype: [...], last_updated, last_updated_display, has_linked_banks,
            plaid_available}
           Each entry of `investments`:
             {id, name, official_name, type ("401(k)", "IRA", "Brokerage" ...), subtype,
              group ("Retirement" | "Investment"), symbol ("···· 1234" | null), mask,
              institution_name, value, holdings_value, updated_at, updated_display,
              holdings: [{name, ticker, type, quantity, price, value, cost_basis, gain}]}
           (dollars, largest account first)

    GET /api/plaid/investments
        -> the same object. The React Investments page reads `investments[].id/name/type/
           symbol/value`, which is why those four keys are on every entry.

    POST /api/plaid/investments/refresh   (in plaid_routes.py)  pull from Plaid again.
"""

import importlib.util

from flask import Blueprint, g, jsonify

import investment_sync
from auth import login_required
from db_connection import db
from settings_routes import format_date, get_settings

investments_bp = Blueprint("investments", __name__, url_prefix="/api/investments")

# Separate blueprint (same data) so the React page's URL exists even when plaid_routes.py
# (and the plaid packages) are not installed.
holdings_bp = Blueprint("holdings", __name__, url_prefix="/api/plaid")


def plaid_available():
    """True when the plaid packages are installed (so the page can offer "Connect")."""
    return importlib.util.find_spec("plaid") is not None


def build_payload(user_id):
    with db() as conn:
        date_format = get_settings(conn, user_id)["date_format"]
        payload = investment_sync.investments_payload(
            conn, user_id, lambda iso: format_date(iso, date_format)
        )
    payload["plaid_available"] = plaid_available()
    return payload


@investments_bp.get("")
@login_required
def list_investments():
    return jsonify(build_payload(g.user["user_id"]))


@holdings_bp.get("/investments")
@login_required
def my_investments():
    return jsonify(build_payload(g.user["user_id"]))
