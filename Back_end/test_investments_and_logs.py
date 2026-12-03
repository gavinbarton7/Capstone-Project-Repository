"""Tests for the Plaid-based Investments page and for the developer logs.

Plaid is faked with the same SDK error classes the real library raises; no network is used.
Run:  python -m pytest -q
"""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

plaid = pytest.importorskip("plaid", reason="plaid-python is not installed")

import investment_sync  # noqa: E402
from app import create_app  # noqa: E402

ALEX = {"first_name": "Alex", "last_name": "Lee", "email": "alex@example.com", "password": "correct-horse"}
SAM = {**ALEX, "first_name": "Sam", "email": "sam@example.com"}

HOLDINGS = {
    "accounts": [
        {"account_id": "inv_401k", "name": "Plaid 401k", "official_name": "Plaid Gold 401k", "mask": "6666",
         "type": "investment", "subtype": "401k", "balances": {"current": 23631.98, "iso_currency_code": "USD"}},
        {"account_id": "inv_ira", "name": "Plaid IRA", "mask": "4444", "type": "investment", "subtype": "ira",
         "balances": {"current": 320.76}},
        {"account_id": "inv_roth", "name": "Plaid Roth", "mask": None, "type": "investment", "subtype": "roth",
         "balances": {"current": None}},
        {"account_id": "inv_broker", "name": "Plaid Brokerage", "mask": "9999", "type": "investment",
         "subtype": "brokerage", "balances": {"current": 100000.0}},
        {"account_id": "dep_checking", "name": "Checking", "mask": "0000", "type": "depository",
         "subtype": "checking", "balances": {"current": 110.0}},
    ],
    "holdings": [
        {"account_id": "inv_401k", "security_id": "s1", "quantity": 10.5, "institution_price": 100.0,
         "institution_value": 1050.0, "cost_basis": 900.0},
        {"account_id": "inv_401k", "security_id": "s2", "quantity": 2, "institution_price": 50.25,
         "institution_value": None, "cost_basis": None},
        {"account_id": "inv_roth", "security_id": "s1", "quantity": 1, "institution_price": 100.0,
         "institution_value": 100.0, "cost_basis": 120.0},
    ],
    "securities": [
        {"security_id": "s1", "name": "Vanguard 500 Index", "ticker_symbol": "VFIAX", "type": "mutual fund"},
        {"security_id": "s2", "name": "Some Bond", "ticker_symbol": None, "type": "fixed income"},
    ],
}


def api_error(code, message="boom"):
    body = json.dumps({"error_code": code, "error_type": "ITEM_ERROR", "error_message": message,
                       "request_id": "plaid-req-1"})
    return plaid.ApiException(status=400, reason="Bad Request", http_resp=SimpleNamespace(
        status=400, reason="Bad Request", data=body, getheaders=lambda: {}))


class FakePlaid:
    def __init__(self):
        self.holdings = HOLDINGS
        self.link_requests = []
        self.fail_link_with_optional = False
        self.only_investment_accounts = False     # what an investments-only Plaid Link returns

    def link_token_create(self, request):
        self.link_requests.append(request.to_dict())
        if self.fail_link_with_optional and request.to_dict().get("additional_consented_products"):
            raise api_error("INVALID_FIELD")
        return {"link_token": "link-sandbox-1"}

    def item_public_token_exchange(self, request):
        return {"access_token": "access-secret-token-1", "item_id": "item-1"}

    def accounts_get(self, request):
        accounts = HOLDINGS["accounts"]
        if self.only_investment_accounts:
            accounts = [a for a in accounts if a["type"] == "investment"]
        return SimpleNamespace(to_dict=lambda: {"accounts": accounts})

    def item_get(self, request):
        return SimpleNamespace(to_dict=lambda: {"item": {"institution_id": "ins_1"}})

    def institutions_get_by_id(self, request):
        return SimpleNamespace(to_dict=lambda: {"institution": {"name": "First Platypus Bank"}})

    def item_remove(self, request):
        self.removed = getattr(self, "removed", 0) + 1
        if getattr(self, "fail_remove", False):
            raise api_error("INTERNAL_SERVER_ERROR")
        return {"request_id": "r"}

    def investments_holdings_get(self, request):
        if isinstance(self.holdings, Exception):
            raise self.holdings
        return SimpleNamespace(to_dict=lambda: self.holdings)

    def transactions_sync(self, request):
        raise api_error("PRODUCTS_NOT_SUPPORTED")


@pytest.fixture
def fake(monkeypatch):
    import plaid_routes
    fake = FakePlaid()
    monkeypatch.setattr(plaid_routes, "plaid_client", fake)
    return fake


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_MONEY_DB", str(tmp_path / "test.db"))
    return create_app()


def sign_in(app, person=ALEX):
    client = app.test_client()
    client.post("/api/auth/register", json=person)
    assert client.post("/api/auth/login", json={"email": person["email"], "password": person["password"]}).status_code == 200
    return client


@pytest.fixture
def client(app):
    return sign_in(app)


def link(client, **body):
    return client.post("/api/plaid/exchange-token", json={"public_token": "public-x", **body})


def read_log(tmp_path, channel):
    path = tmp_path / "logs" / f"{channel}.log"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def sql(app, query, *args):
    conn = sqlite3.connect(app.config["DATABASE_PATH"] if "DATABASE_PATH" in app.config else __import__("os").environ["CACHE_MONEY_DB"])
    try:
        return conn.execute(query, args).fetchall()
    finally:
        conn.close()


# =============================================================================
# Investments from Plaid
# =============================================================================
def test_linking_pulls_every_investment_account_and_leaves_out_the_checking_account(client, fake):
    body = link(client, product="investments").get_json()
    assert body["investments"] == {"accounts": 4, "holdings": 3}
    data = client.get("/api/investments").get_json()
    names = [a["name"] for a in data["investments"]]
    assert names == ["Plaid Brokerage", "Plaid 401k", "Plaid IRA", "Plaid Roth"]      # largest first
    assert "Checking" not in names
    assert data["account_count"] == 4 and data["holding_count"] == 3
    assert data["total_value"] == round(100000 + 23631.98 + 320.76 + 100, 2)          # Roth: no balance -> holdings sum


def test_account_labels_groups_and_react_keys(client, fake):
    link(client, product="investments")
    accounts = {a["name"]: a for a in client.get("/api/plaid/investments").get_json()["investments"]}
    assert accounts["Plaid 401k"]["type"] == "401(k)" and accounts["Plaid 401k"]["group"] == "Retirement"
    assert accounts["Plaid IRA"]["type"] == "IRA" and accounts["Plaid Roth"]["type"] == "Roth IRA"
    assert accounts["Plaid Brokerage"]["type"] == "Brokerage" and accounts["Plaid Brokerage"]["group"] == "Investment"
    for a in accounts.values():                                       # keys the React page reads
        assert {"id", "name", "type", "symbol", "value"} <= a.keys()
    assert accounts["Plaid 401k"]["symbol"] == "···· 6666" and accounts["Plaid Roth"]["symbol"] is None
    assert accounts["Plaid 401k"]["institution_name"] == "First Platypus Bank"


def test_holdings_values_and_gain(client, fake):
    link(client, product="investments")
    k401 = {a["name"]: a for a in client.get("/api/investments").get_json()["investments"]}["Plaid 401k"]
    first, second = k401["holdings"]
    assert (first["name"], first["ticker"], first["type"], first["value"], first["gain"]) == (
        "Vanguard 500 Index", "VFIAX", "Mutual fund", 1050.0, 150.0)
    assert second["value"] == 100.5 and second["gain"] is None and second["type"] == "Bond"   # quantity x price


def test_by_subtype_totals(client, fake):
    link(client, product="investments")
    groups = {g["label"]: g for g in client.get("/api/investments").get_json()["by_subtype"]}
    assert groups["401(k)"]["total"] == 23631.98 and groups["Brokerage"]["count"] == 1


def test_refresh_replaces_what_was_saved_and_removes_closed_accounts(client, fake):
    link(client, product="investments")
    fake.holdings = {**HOLDINGS, "accounts": HOLDINGS["accounts"][:1], "holdings": HOLDINGS["holdings"][:1]}
    body = client.post("/api/plaid/investments/refresh").get_json()
    assert body["accounts"] == 1 and body["errors"] == []
    data = client.get("/api/investments").get_json()
    assert [a["name"] for a in data["investments"]] == ["Plaid 401k"] and data["holding_count"] == 1


def test_refresh_twice_does_not_duplicate(client, fake):
    link(client, product="investments")
    client.post("/api/plaid/investments/refresh"); client.post("/api/plaid/investments/refresh")
    data = client.get("/api/investments").get_json()
    assert data["account_count"] == 4 and data["holding_count"] == 3


def test_a_bank_without_investments_is_not_an_error(client, fake):
    fake.holdings = api_error("PRODUCTS_NOT_SUPPORTED")
    body = link(client).get_json()                                    # normal bank flow
    assert body["investments"] == {"accounts": 0, "holdings": 0}
    refreshed = client.post("/api/plaid/investments/refresh").get_json()
    assert refreshed["errors"] == [] and refreshed["no_investments"] == ["First Platypus Bank"]
    assert client.get("/api/investments").get_json()["has_linked_banks"] is True


def test_a_real_plaid_error_is_reported_politely_and_details_stay_in_the_log(app, client, fake, tmp_path):
    link(client, product="investments")
    fake.holdings = api_error("ITEM_LOGIN_REQUIRED", "the user must re-authenticate with secret detail")
    response = client.post("/api/plaid/investments/refresh")
    body = response.get_json()
    assert response.status_code == 200
    assert body["errors"][0]["code"] == "ITEM_LOGIN_REQUIRED" and "log in again" in body["errors"][0]["message"]
    assert "detail" not in body["errors"][0] and "secret detail" not in json.dumps(body)
    assert client.get("/api/investments").get_json()["account_count"] == 4          # old data kept
    api_log = read_log(tmp_path, "api")
    assert "plaid_error" in api_log and "ITEM_LOGIN_REQUIRED" in api_log and "plaid-req-1" in api_log
    assert "investments_bank_failed" in api_log


def test_exchange_survives_a_crash_while_pulling_investments(client, fake):
    fake.holdings = RuntimeError("network down")
    response = link(client, product="investments")
    assert response.status_code == 200 and "investments" not in response.get_json()


def test_investments_only_link_skips_transactions_and_later_syncs_ignore_it(client, fake):
    fake.only_investment_accounts = True
    body = link(client, product="investments").get_json()
    assert "sync" not in body and "sync_error" not in body
    sync = client.post("/api/plaid/sync").get_json()
    assert sync["items"] == 0 and sync["errors"] == []


def test_link_token_products(client, fake):
    client.post("/api/plaid/link-token", json={"product": "investments"})
    only = fake.link_requests[-1]
    assert [str(p) for p in only["products"]] == ["investments"] and not only.get("additional_consented_products")
    client.post("/api/plaid/link-token")
    normal = fake.link_requests[-1]
    assert [str(p) for p in normal["products"]] == ["transactions"]
    assert [str(p) for p in normal["additional_consented_products"]] == ["investments"]


def test_link_token_falls_back_when_plaid_rejects_the_optional_investments(client, fake):
    fake.fail_link_with_optional = True
    response = client.post("/api/plaid/link-token")
    assert response.get_json() == {"link_token": "link-sandbox-1"}
    assert not fake.link_requests[-1].get("additional_consented_products")


def test_investments_are_private_to_each_person(app, client, fake):
    link(client, product="investments")
    other = sign_in(app, SAM)
    data = other.get("/api/investments").get_json()
    assert data["investments"] == [] and data["has_linked_banks"] is False
    assert other.post("/api/plaid/investments/refresh").get_json()["accounts"] == 0


def test_another_person_cannot_claim_the_same_account(app, client, fake):
    link(client, product="investments")
    other = sign_in(app, SAM)
    assert link(other, product="investments").status_code == 409


def test_dates_use_the_persons_date_format(client, fake):
    link(client, product="investments")
    client.put("/api/settings", json={"date_format": "DD/MM/YYYY"})
    data = client.get("/api/investments").get_json()
    day, month, year = data["last_updated_display"].split("/")
    assert len(year) == 4 and data["investments"][0]["updated_at"][:4] == year


def test_removing_the_last_tracked_account_keeps_the_bank_while_investments_use_it(client, fake):
    link(client)                                                      # normal flow: checking etc. + investments
    for account in client.get("/api/accounts").get_json()["accounts"]:
        assert client.delete(f"/api/accounts/{account['id']}").status_code == 200
    assert client.get("/api/investments").get_json()["account_count"] == 4


def test_deleting_the_person_removes_their_investments(app, client, fake):
    link(client, product="investments")
    assert client.delete("/api/profile", json={"password": ALEX["password"]}).status_code == 200
    assert sql(app, "SELECT COUNT(*) FROM investment_accounts")[0][0] == 0
    assert sql(app, "SELECT COUNT(*) FROM investment_holdings")[0][0] == 0


def test_the_response_never_contains_the_access_token(client, fake):
    body = link(client, product="investments").get_data(as_text=True)
    body += client.get("/api/investments").get_data(as_text=True)
    assert "access-secret-token-1" not in body


def test_fetch_error_helpers():
    assert investment_sync.subtype_label("401k") == "401(k)" and investment_sync.subtype_label("weird thing") == "Weird Thing"
    assert investment_sync.subtype_label("") == "Investment"
    assert investment_sync.group_of("roth") == "Retirement" and investment_sync.group_of("brokerage") == "Investment"


def test_the_old_top_funds_endpoint_is_gone(client):
    assert client.get("/api/investments/top-funds").status_code == 404


# =============================================================================
# Disconnect Plaid ("unhook it so the app looks empty again")
# =============================================================================
def count(app, table, where="1=1"):
    return sql(app, f"SELECT COUNT(*) FROM {table} WHERE {where}")[0][0]


def add_plaid_expense(app, user_email="alex@example.com"):
    """An expense that 'came from Plaid' (the fake Plaid cannot sync transactions)."""
    conn = sqlite3.connect(__import__("os").environ["CACHE_MONEY_DB"])
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        user_id = conn.execute("SELECT user_id FROM users WHERE email = ?", (user_email,)).fetchone()[0]
        account = conn.execute("SELECT tracked_account_id FROM tracked_accounts WHERE user_id = ? AND source = 'plaid'",
                               (user_id,)).fetchone()[0]
        conn.execute("INSERT INTO expenses (user_id, category_id, amount_cents, title, expense_date, source,"
                     " tracked_account_id, plaid_transaction_id) VALUES (?, 1, 500, 'Coffee from bank', date('now'),"
                     " 'plaid', ?, 'tx-1')", (user_id, account))
        conn.commit()
    finally:
        conn.close()


def test_disconnect_plaid_empties_everything_from_plaid_and_keeps_the_rest(app, client, fake):
    link(client)                                                       # banks, cards, investments
    add_plaid_expense(app)
    client.post("/api/expenses", json={"description": "Pizza", "amount": 12.5, "category": "Dining"})
    client.put("/api/budget", json={"limits": {"Dining": 200}})
    assert count(app, "plaid_items") == 1 and count(app, "tracked_accounts") > 0 and count(app, "investment_accounts") == 4

    response = client.delete("/api/plaid/connection")
    body = response.get_json()
    assert response.status_code == 200 and body["banks"] == 1 and body["investments"] == 4 and body["expenses"] == 1
    assert fake.removed == 1                                           # Plaid was told to forget the bank
    assert count(app, "plaid_items") == 0 and count(app, "tracked_accounts") == 0
    assert count(app, "investment_accounts") == 0 and count(app, "investment_holdings") == 0
    assert client.get("/api/accounts").get_json()["accounts"] == []
    assert client.get("/api/investments").get_json()["has_linked_banks"] is False
    expenses = client.get("/api/expenses").get_json()["expenses"]
    assert [e["title"] for e in expenses] == ["Pizza"]                 # typed-in expense kept
    assert client.get("/api/budget").get_json()["budget"]["limits"]["Dining"] == 200


def test_disconnect_still_clears_our_data_when_plaid_refuses_to_forget_the_bank(app, client, fake, tmp_path):
    link(client)
    fake.fail_remove = True
    assert client.delete("/api/plaid/connection").status_code == 200
    assert count(app, "plaid_items") == 0
    assert "plaid_error" in read_log(tmp_path, "api") and "plaid_disconnected" in read_log(tmp_path, "api")


def test_disconnect_with_nothing_linked_is_fine(client, fake):
    assert client.delete("/api/plaid/connection").get_json() == {"banks": 0, "accounts": 0, "expenses": 0, "investments": 0}


def test_disconnect_only_touches_the_signed_in_person(app, client, fake):
    link(client, product="investments")
    other = sign_in(app, SAM)
    other.delete("/api/plaid/connection")
    assert client.get("/api/investments").get_json()["account_count"] == 4


def test_disconnect_needs_sign_in(app, fake):
    assert app.test_client().delete("/api/plaid/connection").status_code == 401


# =============================================================================
# Developer logs
# =============================================================================
def test_the_three_log_files_are_created(app, tmp_path):
    for name in ("auth.log", "database.log", "api.log"):
        assert (tmp_path / "logs" / name).exists()


def test_failed_login_is_logged_with_a_masked_email_and_no_password(app, tmp_path):
    client = app.test_client()
    client.post("/api/auth/register", json=ALEX)
    client.post("/api/auth/login", json={"email": "alex@example.com", "password": "WRONG-password-1"})
    client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "another-secret-2"})
    log = read_log(tmp_path, "auth")
    assert "login_failed" in log and "wrong_password" in log and "unknown_email" in log
    assert "a***@example.com" in log and "alex@example.com" not in log
    assert "WRONG-password-1" not in log and "another-secret-2" not in log and "correct-horse" not in log


def test_login_register_logout_are_logged_and_the_cookie_value_is_not(app, tmp_path):
    client = sign_in(app)
    cookie = client.get_cookie("session_token").value if client.get_cookie("session_token") else None
    client.post("/api/auth/logout")
    log = read_log(tmp_path, "auth")
    assert "register_ok" in log and "login_ok" in log and "logout" in log
    if cookie:
        assert cookie not in log


def test_unauthorized_requests_are_logged(app, tmp_path):
    app.test_client().get("/api/expenses")
    assert "unauthorized" in read_log(tmp_path, "auth")


def test_api_requests_are_logged_without_query_or_body(app, tmp_path):
    client = sign_in(app)
    client.get("/api/expenses?secret_filter=hunter2")
    client.put("/api/profile", json={"first_name": "Alex", "last_name": "Lee", "email": "alex@example.com",
                                     "photo": "data:image/png;base64,AAAA"})
    log = read_log(tmp_path, "api")
    assert "request" in log and "/api/expenses" in log and "status=200" in log
    assert "hunter2" not in log and "base64" not in log and "correct-horse" not in log


def test_a_database_error_is_logged_with_where_it_happened(app, tmp_path):
    from db_connection import db
    with pytest.raises(sqlite3.Error):
        with db() as conn:
            conn.execute("SELECT * FROM table_that_does_not_exist")
    log = read_log(tmp_path, "database")
    assert "table_that_does_not_exist" in log and "ERROR" in log and "test_investments_and_logs.py" in log


def test_a_constraint_violation_is_a_warning(app, tmp_path):
    from db_connection import db
    with pytest.raises(sqlite3.IntegrityError):
        with db() as conn:
            conn.execute("INSERT INTO plaid_items (user_id, plaid_item_id, access_token, institution_name) VALUES (999, 'x', 'y', 'z')")
            conn.execute("INSERT INTO plaid_items (user_id, plaid_item_id, access_token, institution_name) VALUES (999, 'x', 'y', 'z')")
    assert "WARNING" in read_log(tmp_path, "database") and "constraint" in read_log(tmp_path, "database")


def test_a_crash_in_a_custom_route_is_generic_for_the_person(app, tmp_path):
    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    response = app.test_client().get("/api/boom")
    body = response.get_json()
    assert response.status_code == 500 and "secret internal detail" not in json.dumps(body)
    assert body["error"].startswith("Something went wrong") and body["request_id"] in body["error"]
    assert response.headers["X-Request-ID"]
    log = read_log(tmp_path, "api")
    assert "unhandled_exception" in log and "Traceback" in log and "secret internal detail" in log and body["request_id"] in log


def test_no_url_serves_the_logs(app):
    client = sign_in(app)
    for path in ("/logs", "/logs/auth.log", "/static/../logs/auth.log", "/api/logs", "/auth.log", "/api.log"):
        response = client.get(path)
        assert b"login_ok" not in response.data and b"register_ok" not in response.data, path


def test_log_dir_is_honoured(tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    monkeypatch.setenv("LOG_DIR", str(elsewhere))
    monkeypatch.setenv("CACHE_MONEY_DB", str(tmp_path / "t.db"))
    create_app()
    assert (elsewhere / "auth.log").exists()


def test_the_app_still_starts_if_the_log_folder_cannot_be_made(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("LOG_DIR", str(blocker / "logs"))               # a folder inside a file: impossible
    monkeypatch.setenv("CACHE_MONEY_DB", str(tmp_path / "t.db"))
    client = sign_in(create_app())
    assert client.get("/api/health").status_code == 200


def test_plaid_tokens_never_reach_the_logs(app, client, fake, tmp_path):
    link(client, product="investments")
    fake.holdings = api_error("ITEM_LOGIN_REQUIRED")
    client.post("/api/plaid/investments/refresh")
    everything = "".join(read_log(tmp_path, c) for c in ("auth", "database", "api"))
    assert "access-secret-token-1" not in everything and "public-x" not in everything
    assert "plaid_call" in everything


def test_view_logs_command(app, tmp_path, monkeypatch):
    app.test_client().post("/api/auth/login", json={"email": "x@example.com", "password": "pw-secret-9"})
    result = subprocess.run([sys.executable, str(HERE / "view_logs.py"), "auth", "--find", "login_failed"],
                            capture_output=True, text=True, env={**__import__("os").environ, "LOG_DIR": str(tmp_path / "logs")})
    assert result.returncode == 0 and "login_failed" in result.stdout and "pw-secret-9" not in result.stdout
