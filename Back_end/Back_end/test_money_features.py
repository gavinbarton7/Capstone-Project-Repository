"""Tests for cards/accounts, expenses, Plaid syncing and the Investments page.

Run from the folder that holds app.py:   python -m pytest
These tests NEVER touch the network: the price service and Plaid are replaced by fakes.
(The Plaid fake builds its answers with the real Plaid library's own response classes,
so the parsing code is exercised on the same objects the real service produces.)
"""

import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE if (HERE / "app.py").exists() else HERE.parent
sys.path.insert(0, str(BACKEND_DIR))

import market_data  # noqa: E402
from app import create_app  # noqa: E402
from db_connection import get_connection  # noqa: E402

ALEX = {"first_name": "Alex", "last_name": "Lee", "email": "alex@example.com", "password": "correct-horse"}
SAM = {**ALEX, "first_name": "Sam", "email": "sam@example.com"}
TODAY = date.today().isoformat()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Safety net: the price lookup is 'offline' unless a test provides its own."""
    monkeypatch.setattr(market_data, "fetch_quotes", lambda tickers: {})
    market_data.reset_failure_timer()
    yield
    market_data.reset_failure_timer()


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


def add_card(client, name="Visa", **extra):
    response = client.post("/api/accounts", json={"name": name, **extra})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["account"]


def add_expense(client, title="Coffee", amount=4.5, **extra):
    extra.setdefault("category", "Other")          # the category is required
    response = client.post("/api/expenses", json={"title": title, "amount": amount, **extra})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["expense"]


def sql(query, params=()):
    conn = get_connection()
    try:
        return conn.execute(query, params).fetchall()
    finally:
        conn.close()


# =============================================================================
# Sign-in is required everywhere
# =============================================================================
@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/accounts"), ("post", "/api/accounts"), ("put", "/api/accounts/1"), ("delete", "/api/accounts/1"),
        ("get", "/api/expenses"), ("post", "/api/expenses"), ("delete", "/api/expenses/1"),
        ("get", "/api/investments/top-funds"),
        ("post", "/api/plaid/link-token"), ("post", "/api/plaid/exchange-token"), ("post", "/api/plaid/sync"),
    ],
)
def test_signed_out_requests_get_401(app, method, path):
    assert getattr(app.test_client(), method)(path, json={}).status_code == 401


# =============================================================================
# Cards & accounts
# =============================================================================
def test_new_user_has_no_accounts_and_five_slots(client):
    body = client.get("/api/accounts").get_json()
    assert body["accounts"] == [] and body["limit"] == 5 and body["remaining"] == 5
    assert body["plaid_available"] is False          # no keys in the test environment


def test_add_a_credit_card(client):
    card = add_card(client, "Chase Sapphire", last4="1234", balance="250.75")
    assert card["name"] == "Chase Sapphire" and card["kind"] == "credit_card" and card["kind_label"] == "Credit card"
    assert card["last4"] == "1234" and card["balance"] == 250.75 and card["source"] == "manual"
    body = client.get("/api/accounts").get_json()
    assert [a["id"] for a in body["accounts"]] == [card["id"]] and body["remaining"] == 4


def test_card_details_are_optional_and_kind_defaults_to_credit_card(client):
    card = add_card(client, "Cash back card")
    assert card["last4"] is None and card["balance"] is None and card["kind"] == "credit_card"
    assert add_card(client, "Main", type="Checking account")["kind"] == "checking"
    assert add_card(client, "Rainy day", kind="savings", amount=10)["balance"] == 10


@pytest.mark.parametrize(
    "body, fragment",
    [
        ({"name": ""}, "Name is required"),
        ({"name": "x" * 61}, "too long"),
        ({"name": "Visa", "last4": "4111111111111111"}, "Never enter your full card number"),
        ({"name": "Visa", "last4": "12"}, "exactly 4"),
        ({"name": "Visa", "kind": "loan"}, "Type must be"),
        ({"name": "Visa", "balance": "-5"}, "cannot be negative"),
        ({"name": "Visa", "balance": "abc"}, "must be a number"),
        ({"name": "Visa", "balance": "1.234"}, "2 decimal"),
    ],
)
def test_bad_card_input_is_rejected(client, body, fragment):
    response = client.post("/api/accounts", json=body)
    assert response.status_code == 400 and fragment in response.get_json()["error"]
    assert client.get("/api/accounts").get_json()["accounts"] == []


def test_no_more_than_five_accounts(client):
    for i in range(5):
        add_card(client, f"Card {i}")
    sixth = client.post("/api/accounts", json={"name": "Card 6"})
    assert sixth.status_code == 409 and "up to 5" in sixth.get_json()["error"]
    assert client.get("/api/accounts").get_json()["remaining"] == 0
    # the database itself refuses a sixth, even if the API check were skipped
    conn = get_connection()
    with pytest.raises(Exception, match="at most 5"):
        conn.execute("INSERT INTO tracked_accounts (user_id, name, kind) VALUES (?, 'x', 'checking')",
                     (sql("SELECT user_id FROM users")[0][0],))
    conn.close()


def test_the_limit_is_per_person(app, client):
    for i in range(5):
        add_card(client, f"Card {i}")
    assert sign_in(app, SAM).post("/api/accounts", json={"name": "Sam's card"}).status_code == 201


def test_update_a_manual_account(client):
    card = add_card(client, "Visa", balance=100)
    updated = client.put(f"/api/accounts/{card['id']}", json={"name": "Visa Platinum", "last4": "9999", "balance": 42.5}).get_json()["account"]
    assert (updated["name"], updated["last4"], updated["balance"]) == ("Visa Platinum", "9999", 42.5)
    cleared = client.put(f"/api/accounts/{card['id']}", json={"balance": "", "last4": ""}).get_json()["account"]
    assert cleared["balance"] is None and cleared["last4"] is None
    assert client.put(f"/api/accounts/{card['id']}", json={}).status_code == 400
    assert client.put(f"/api/accounts/{card['id']}", json={"last4": "123456789"}).status_code == 400


def test_people_cannot_see_or_change_each_others_accounts(app, client):
    card = add_card(client, "Mine")
    other = sign_in(app, SAM)
    assert other.get("/api/accounts").get_json()["accounts"] == []
    assert other.put(f"/api/accounts/{card['id']}", json={"name": "Hacked"}).status_code == 404
    assert other.delete(f"/api/accounts/{card['id']}").status_code == 404
    assert client.get("/api/accounts").get_json()["accounts"][0]["name"] == "Mine"


def test_deleting_an_account_removes_its_expenses_but_not_cash(client):
    card = add_card(client, "Visa")
    add_expense(client, "On card", 10, account_id=card["id"])
    add_expense(client, "Cash lunch", 7)
    result = client.delete(f"/api/accounts/{card['id']}").get_json()
    assert result == {"ok": True, "removed_expenses": 1}
    assert [e["title"] for e in client.get("/api/expenses").get_json()["expenses"]] == ["Cash lunch"]
    assert client.delete(f"/api/accounts/{card['id']}").status_code == 404


# =============================================================================
# Expenses
# =============================================================================
def test_add_a_cash_expense_with_only_title_and_amount(client):
    expense = add_expense(client, "Haircut", 25)
    # `description` is the text people see; `title` is the same text; there is no extra note
    assert expense["title"] == "Haircut" and expense["description"] == "Haircut" and expense["note"] is None
    assert expense["amount"] == 25.0
    assert expense["date"] == TODAY and expense["category"] == "Other" and expense["source"] == "manual"
    assert expense["source_label"] == "Manual"
    assert expense["account_id"] is None and expense["account_name"] == "Cash / other"


def test_optional_description_date_category_and_account(client):
    card = add_card(client, "Visa", last4="4242")
    expense = add_expense(client, "Dinner", "$1,234.50", description="Anniversary", date="2026-11-01",
                          category="Dining", account_id=card["id"])
    # title + description both sent: the description becomes the longer note
    assert expense["amount"] == 1234.5 and expense["note"] == "Anniversary" and expense["description"] == "Dinner"
    assert expense["date"] == "2026-11-01"
    assert expense["category"] == "Dining" and expense["account_name"] == "Visa ...4242"


@pytest.mark.parametrize(
    "body, fragment",
    [
        ({"amount": 5}, "Description is required"),
        ({"title": "  ", "amount": 5}, "Description is required"),
        ({"title": "x" * 101, "amount": 5, "category": "Other"}, "too long"),
        ({"title": "Gum", "category": "Other"}, "Amount is required"),
        ({"title": "Gum", "amount": 0, "category": "Other"}, "more than 0"),
        ({"title": "Gum", "amount": -3, "category": "Other"}, "more than 0"),
        ({"title": "Gum", "amount": "abc", "category": "Other"}, "must be a number"),
        ({"title": "Gum", "amount": 1.234, "category": "Other"}, "2 decimal"),
        ({"title": "Gum", "amount": 2_000_000, "category": "Other"}, "too large"),
        ({"title": "Gum", "amount": 5, "description": "x" * 501, "category": "Other"}, "too long"),
        ({"title": "Gum", "amount": 5, "date": "2999-01-01", "category": "Other"}, "not a valid date"),
        ({"title": "Gum", "amount": 5, "date": "yesterday", "category": "Other"}, "valid date"),
        ({"title": "Gum", "amount": 5, "account_id": 999, "category": "Other"}, "your own"),
        ({"title": "Gum", "amount": 5, "account_id": "abc", "category": "Other"}, "your own"),
        ({"title": "Gum", "amount": 5}, "Category is required"),
        ({"title": "Gum", "amount": 5, "category": "Pets"}, "must be one of"),
    ],
)
def test_bad_expense_input_is_rejected(client, body, fragment):
    response = client.post("/api/expenses", json=body)
    assert response.status_code == 400 and fragment in response.get_json()["error"]
    assert client.get("/api/expenses").get_json()["count"] == 0


def test_cannot_use_someone_elses_account(app, client):
    theirs = add_card(sign_in(app, SAM), "Sam's card")
    assert client.post("/api/expenses", json={"title": "x", "amount": 1, "category": "Other", "account_id": theirs["id"]}).status_code == 400


def test_list_totals_and_groups_are_exact_to_the_cent(client):
    card = add_card(client, "Visa", last4="1111")
    add_expense(client, "A", 10.10, account_id=card["id"], date="2026-11-03")
    add_expense(client, "B", 20.20, account_id=card["id"], date="2026-11-05")
    add_expense(client, "C", 0.30, date="2026-11-04")
    body = client.get("/api/expenses").get_json()
    assert [e["title"] for e in body["expenses"]] == ["B", "C", "A"]            # newest first
    assert body["count"] == 3 and body["total"] == 30.6 and body["has_accounts"] is True
    assert body["by_account"] == [
        {"account_id": card["id"], "name": "Visa ...1111", "total": 30.3},
        {"account_id": None, "name": "Cash / other", "total": 0.3},
    ]


def test_filters_and_paging(client):
    card = add_card(client, "Visa")
    add_expense(client, "A", 1, account_id=card["id"], date="2026-10-01")
    add_expense(client, "B", 2, account_id=card["id"], date="2026-11-01")
    add_expense(client, "C", 4, date="2026-11-15")
    get = lambda query: client.get("/api/expenses" + query).get_json()
    assert [e["title"] for e in get(f"?account_id={card['id']}")["expenses"]] == ["B", "A"]
    assert [e["title"] for e in get("?account_id=none")["expenses"]] == ["C"]
    assert [e["title"] for e in get("?from=2026-11-01")["expenses"]] == ["C", "B"]
    assert [e["title"] for e in get("?from=2026-10-15&to=2026-11-10")["expenses"]] == ["B"]
    page = get("?limit=1&offset=1")
    assert [e["title"] for e in page["expenses"]] == ["B"] and page["count"] == 3 and page["total"] == 7.0
    for bad in ("?account_id=x", "?from=nope", "?limit=0", "?limit=abc", "?limit=9999"):
        assert client.get("/api/expenses" + bad).status_code == 400


def test_no_accounts_means_the_page_can_ask_for_one(client):
    assert client.get("/api/expenses").get_json()["has_accounts"] is False
    add_card(client, "Visa")
    assert client.get("/api/expenses").get_json()["has_accounts"] is True


def test_dates_are_shown_in_the_users_date_format(client):
    add_expense(client, "A", 5, date="2026-11-03")
    assert client.get("/api/expenses").get_json()["expenses"][0]["date_display"] == "11/03/2026"
    client.put("/api/settings", json={"date_format": "DD/MM/YYYY"})
    row = client.get("/api/expenses").get_json()["expenses"][0]
    assert row["date_display"] == "03/11/2026" and row["date"] == "2026-11-03"


def test_older_rows_without_a_title_still_display(app, client):
    uid = sql("SELECT user_id FROM users")[0][0]
    conn = get_connection()
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES ('Car')")
    cat = conn.execute("SELECT category_id FROM categories WHERE name = 'Car'").fetchone()[0]
    conn.execute("INSERT INTO expenses (user_id, category_id, amount_cents, description, expense_date, source)"
                 " VALUES (?, ?, 1500, 'Oil change', '2026-11-02', 'manual')", (uid, cat))
    conn.commit(); conn.close()
    assert client.get("/api/expenses").get_json()["expenses"][0]["title"] == "Oil change"


def test_delete_a_manual_expense(app, client):
    mine = add_expense(client, "Oops", 3)
    other = sign_in(app, SAM)
    assert other.delete(f"/api/expenses/{mine['id']}").status_code == 404
    assert client.delete(f"/api/expenses/{mine['id']}").status_code == 200
    assert client.get("/api/expenses").get_json()["count"] == 0
    assert client.delete(f"/api/expenses/{mine['id']}").status_code == 404


def test_expenses_belong_to_one_person(app, client):
    add_expense(client, "Private", 9)
    assert sign_in(app, SAM).get("/api/expenses").get_json()["count"] == 0


# =============================================================================
# Investments: top funds
# =============================================================================
def all_quotes(price=100.0, change=1.0, day="2026-11-27"):
    return lambda tickers: {t: {"price": price, "change_percent": change, "quote_date": day} for t in tickers}


def test_top_funds_shape_and_snapshot_when_offline(client):
    body = client.get("/api/investments/top-funds").get_json()
    assert [f["ticker"] for f in body["etfs"]] == ["VOO", "IVV", "SPY", "VTI", "QQQ"]
    assert [f["ticker"] for f in body["mutual_funds"]] == ["VTSAX", "VFIAX", "FXAIX", "VTIAX", "VBTLX"]
    assert [f["rank"] for f in body["etfs"]] == [1, 2, 3, 4, 5]
    assert body["source"] == "snapshot" and "snapshot" in body["message"]
    assert body["mutual_funds"][1]["price"] == 709.96 and body["mutual_funds"][1]["source"] == "snapshot"
    assert body["etfs"][0]["price"] is None and body["etfs"][0]["source"] == "unavailable"
    assert body["ranked_by"] and body["list_reviewed"]


def test_prices_are_fetched_once_a_day_and_saved(client, monkeypatch):
    calls = []
    def fetcher(tickers):
        calls.append(list(tickers))
        return all_quotes(123.45, -0.5)(tickers)
    monkeypatch.setattr(market_data, "fetch_quotes", fetcher)

    first = client.get("/api/investments/top-funds").get_json()
    assert first["source"] == "live" and first["updated"] and len(calls) == 1 and len(calls[0]) == 10
    assert first["etfs"][0]["price"] == 123.45 and first["etfs"][0]["change_percent"] == -0.5
    assert first["etfs"][0]["quote_date"] == "2026-11-27" and first["etfs"][0]["quote_date_display"] == "11/27/2026"

    client.get("/api/investments/top-funds")
    assert len(calls) == 1                                  # second view the same day: no new lookup
    assert sql("SELECT COUNT(*) FROM fund_quotes")[0][0] == 10


def test_a_new_day_looks_prices_up_again(app, monkeypatch):
    calls = []
    def fetcher(tickers):
        calls.append(len(tickers)); return all_quotes()(tickers)
    conn = get_connection()
    market_data.get_top_funds(conn, today="2026-11-27", fetcher=fetcher); conn.commit()
    market_data.get_top_funds(conn, today="2026-11-27", fetcher=fetcher)
    assert calls == [10]
    result = market_data.get_top_funds(conn, today="2026-11-28", fetcher=fetcher)
    assert calls == [10, 10] and result["source"] == "live"
    conn.close()


def test_a_failed_lookup_keeps_showing_the_last_prices_and_backs_off(app):
    conn = get_connection()
    market_data.get_top_funds(conn, today="2026-11-27", fetcher=all_quotes(50.0)); conn.commit()
    calls = []
    def failing(tickers):
        calls.append(1); return {}
    later = market_data.get_top_funds(conn, today="2026-11-28", fetcher=failing)
    assert later["source"] == "cached" and later["etfs"][0]["price"] == 50.0 and "2026-11-27" in later["message"]
    market_data.get_top_funds(conn, today="2026-11-28", fetcher=failing)
    assert len(calls) == 1                                  # not retried right away
    market_data.reset_failure_timer()
    market_data.get_top_funds(conn, today="2026-11-28", fetcher=failing)
    assert len(calls) == 2
    conn.close()


def test_partial_success_is_reported_as_mixed(app):
    conn = get_connection()
    some = lambda tickers: {t: {"price": 10.0, "change_percent": None, "quote_date": None} for t in tickers if t in ("VOO", "VTSAX")}
    result = market_data.get_top_funds(conn, fetcher=some)
    assert result["source"] == "mixed"
    assert result["etfs"][0]["source"] == "live" and result["etfs"][0]["change_percent"] is None
    assert result["mutual_funds"][1]["source"] == "snapshot"
    conn.close()


def test_yahoo_response_parsing():
    sample = {"chart": {"result": [{"meta": {"gmtoffset": -18000},
              "timestamp": [1795000000, 1795086400, 1795172800, 1795432000, 1795518400],
              "indicators": {"quote": [{"close": [684.0, None, 686.5, 688.12, 690.89]}]}}], "error": None}}
    assert market_data.parse_yahoo_chart(sample) == {"price": 690.89, "change_percent": 0.4, "quote_date": "2026-11-24"}
    only_meta = {"chart": {"result": [{"meta": {"regularMarketPrice": 9.29, "chartPreviousClose": 9.32}, "indicators": {"quote": [{}]}}]}}
    assert market_data.parse_yahoo_chart(only_meta)["change_percent"] == -0.32
    for junk in (None, "x", {}, {"chart": {"result": None}}, {"chart": {"result": [{"meta": {}, "indicators": {"quote": [{"close": [None]}]}}]}}):
        assert market_data.parse_yahoo_chart(junk) is None


# =============================================================================
# Plaid (fake client built on the real Plaid response classes)
# =============================================================================
plaid = pytest.importorskip("plaid", reason="plaid-python is not installed")
from plaid.model.transactions_sync_response import TransactionsSyncResponse  # noqa: E402

LOCATION = {k: None for k in ("address", "city", "region", "postal_code", "country", "lat", "lon", "store_number")}
PAYMENT_META = {k: None for k in ("by_order_of", "payee", "payer", "payment_method", "payment_processor", "ppd_id", "reason", "reference_number")}


def tx(transaction_id, amount, account_id="acc_credit", name="Merchant", merchant="Merchant", day="2026-11-20",
       primary="GENERAL_MERCHANDISE", detailed="GENERAL_MERCHANDISE_OTHER", currency="USD", pending=False):
    return {"account_id": account_id, "amount": amount, "iso_currency_code": currency, "unofficial_currency_code": None,
            "date": day, "name": name, "merchant_name": merchant, "pending": pending, "transaction_id": transaction_id,
            "payment_channel": "online", "category": None, "category_id": None, "authorized_date": None,
            "authorized_datetime": None, "datetime": None, "location": LOCATION, "payment_meta": PAYMENT_META,
            "personal_finance_category": {"primary": primary, "detailed": detailed, "confidence_level": "HIGH"},
            "transaction_code": None, "counterparties": []}


def sync_page(added=(), modified=(), removed=(), cursor="cursor-1", has_more=False, accounts=()):
    return {"accounts": list(accounts), "added": list(added), "modified": list(modified),
            "removed": [{"transaction_id": r, "account_id": "acc_credit"} for r in removed],
            "next_cursor": cursor, "has_more": has_more, "transactions_update_status": "HISTORICAL_UPDATE_COMPLETE",
            "request_id": "req"}


def plaid_account(account_id, name, type_, subtype, mask="0000", current=100.0):
    return {"account_id": account_id, "name": name, "official_name": None, "mask": mask, "type": type_, "subtype": subtype,
            "balances": {"current": current, "available": current, "iso_currency_code": "USD",
                         "limit": None, "unofficial_currency_code": None}}


SANDBOX_ACCOUNTS = [
    plaid_account("acc_checking", "Plaid Checking", "depository", "checking", "0000", 110.0),
    plaid_account("acc_saving", "Plaid Saving", "depository", "savings", "1111", 210.0),
    plaid_account("acc_cd", "Plaid CD", "depository", "cd", "2222", 1000.0),
    plaid_account("acc_credit", "Plaid Credit Card", "credit", "credit card", "3333", 410.0),
    plaid_account("acc_mm", "Plaid Money Market", "depository", "money market", "4444", 43200.0),
    plaid_account("acc_ira", "Plaid IRA", "investment", "ira", "5555", 320.76),
    plaid_account("acc_loan", "Plaid Student Loan", "loan", "student", "6666", 65262.0),
]


class FakePlaid:
    """Stands in for plaid_routes.plaid_client."""
    def __init__(self, accounts=SANDBOX_ACCOUNTS, pages=()):
        self.accounts, self.pages, self.sync_requests, self.link_requests = accounts, list(pages), [], []
        self.fail_sync = False
        self.fail_exchange = False
        self.sdk = plaid.ApiClient(plaid.Configuration())

    def link_token_create(self, request):
        self.link_requests.append(request)
        return {"link_token": "link-sandbox-abc"}

    def item_public_token_exchange(self, request):
        if self.fail_exchange:
            raise RuntimeError("INVALID_PUBLIC_TOKEN")
        return {"access_token": "access-sandbox-1", "item_id": "item-1"}

    def accounts_get(self, request):
        return SimpleNamespace(to_dict=lambda: {"accounts": self.accounts})

    def item_get(self, request):
        return SimpleNamespace(to_dict=lambda: {"item": {"institution_id": "ins_1"}})

    def institutions_get_by_id(self, request):
        return SimpleNamespace(to_dict=lambda: {"institution": {"name": "First Platypus Bank"}})

    def transactions_sync(self, request):
        self.sync_requests.append(request.to_dict())
        if self.fail_sync:
            raise RuntimeError("ITEM_LOGIN_REQUIRED")
        payload = self.pages.pop(0) if self.pages else sync_page(cursor=self.sync_requests[-1].get("cursor") or "cursor-0")
        class Response:                      # what the real library would hand back
            data = json.dumps(payload)
        return self.sdk.deserialize(Response, (TransactionsSyncResponse,), True)


@pytest.fixture
def fake_plaid(monkeypatch):
    import plaid_routes
    fake = FakePlaid()
    monkeypatch.setattr(plaid_routes, "plaid_client", fake)
    return fake


def link_bank(client, **body):
    return client.post("/api/plaid/exchange-token", json={"public_token": "public-sandbox-xyz", **body})


def test_link_token_is_made_for_the_signed_in_person(client, fake_plaid):
    assert client.post("/api/plaid/link-token").get_json() == {"link_token": "link-sandbox-abc"}
    user_id = sql("SELECT user_id FROM users")[0][0]
    assert fake_plaid.link_requests[0].to_dict()["user"]["client_user_id"] == str(user_id)


def test_linking_a_bank_saves_accounts_and_first_expenses(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[
        tx("t1", 12.5, "acc_credit", "Starbucks #123", "Starbucks", primary="FOOD_AND_DRINK", detailed="FOOD_AND_DRINK_COFFEE"),
        tx("t2", 89.99, "acc_checking", "KROGER 123", None, day="2026-11-18")])]
    response = link_bank(client)
    body = response.get_json()
    assert response.status_code == 200 and body["item_id"] == "item-1"
    assert body["added_accounts"] == 5 and body["skipped_accounts"] == 0
    statuses = {a["name"]: a["status"] for a in body["accounts"]}
    assert statuses["Plaid IRA"] == statuses["Plaid Student Loan"] == "skipped_type"
    assert statuses["Plaid Credit Card"] == "added"
    first = body["accounts"][0]                                 # same keys the React page already reads
    assert {"account_id", "name", "mask", "subtype", "current_balance"} <= first.keys()
    assert body["sync"]["added"] == 2 and "sync_error" not in body

    accounts = {a["name"]: a for a in client.get("/api/accounts").get_json()["accounts"]}
    assert len(accounts) == 5 and accounts["Plaid Credit Card"]["kind"] == "credit_card"
    assert accounts["Plaid Credit Card"]["balance"] == 410.0 and accounts["Plaid Credit Card"]["last4"] == "3333"
    assert accounts["Plaid CD"]["kind"] == "savings" and accounts["Plaid Credit Card"]["source"] == "plaid"
    assert accounts["Plaid Checking"]["institution_name"] == "First Platypus Bank"

    expenses = {e["title"]: e for e in client.get("/api/expenses").get_json()["expenses"]}
    assert expenses["Starbucks"]["amount"] == 12.5 and expenses["Starbucks"]["category"] == "Dining"
    assert expenses["Starbucks"]["note"] == "Starbucks #123" and expenses["Starbucks"]["source_label"] == "Automated" and expenses["Starbucks"]["source"] == "plaid"
    assert expenses["Starbucks"]["account_name"] == "Plaid Credit Card ...3333"
    assert expenses["KROGER 123"]["account_name"] == "Plaid Checking ...0000"      # no merchant: the name is the title


def test_the_institution_name_from_plaid_link_is_used_when_given(client, fake_plaid):
    link_bank(client, institution_name="Chase")
    assert client.get("/api/accounts").get_json()["accounts"][0]["institution_name"] == "Chase"


def test_linking_respects_the_five_account_limit(client, fake_plaid):
    add_card(client, "Cash back card"); add_card(client, "Rewards card"); add_card(client, "Debit")
    body = link_bank(client).get_json()
    assert body["added_accounts"] == 2 and body["skipped_accounts"] == 3
    assert [a["status"] for a in body["accounts"]][:5] == ["added", "added", "skipped_limit", "skipped_limit", "skipped_limit"]
    assert len(client.get("/api/accounts").get_json()["accounts"]) == 5


def test_linking_the_same_bank_twice_adds_nothing_new_and_keeps_renames(client, fake_plaid):
    link_bank(client)
    account = next(a for a in client.get("/api/accounts").get_json()["accounts"] if a["name"] == "Plaid Checking")
    client.put(f"/api/accounts/{account['id']}", json={"name": "My checking"})
    again = link_bank(client).get_json()
    assert again["added_accounts"] == 0 and [a["status"] for a in again["accounts"]].count("exists") == 5
    names = {a["name"] for a in client.get("/api/accounts").get_json()["accounts"]}
    assert "My checking" in names and len(names) == 5
    assert sql("SELECT COUNT(*) FROM plaid_items")[0][0] == 1


def test_connected_accounts_can_only_be_renamed(client, fake_plaid):
    link_bank(client)
    account = client.get("/api/accounts").get_json()["accounts"][0]
    assert client.put(f"/api/accounts/{account['id']}", json={"balance": 5}).status_code == 400
    assert client.put(f"/api/accounts/{account['id']}", json={"name": "Renamed"}).get_json()["account"]["name"] == "Renamed"


def test_only_real_spending_becomes_an_expense(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[
        tx("keep", 20.0, "acc_credit"),
        tx("pending", 5.0, "acc_checking", pending=True),
        tx("refund", -15.0, "acc_credit", name="Refund"),
        tx("paycheck", -2000.0, "acc_checking", primary="INCOME", detailed="INCOME_WAGES"),
        tx("transfer", 300.0, "acc_checking", primary="TRANSFER_OUT", detailed="TRANSFER_OUT_ACCOUNT_TRANSFER"),
        tx("cc_payment", 25.0, "acc_checking", primary="LOAN_PAYMENTS", detailed="LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"),
        tx("euros", 9.0, "acc_credit", currency="EUR"),
        tx("untracked", 50.0, "acc_ira"),
        tx("unknown_account", 50.0, "acc_not_ours"),
        tx("zero", 0.0, "acc_credit"),
    ])]
    body = link_bank(client).get_json()
    assert body["sync"]["added"] == 2 and body["sync"]["skipped"] >= 2
    assert sorted(e["title"] for e in client.get("/api/expenses").get_json()["expenses"]) == ["Merchant", "Merchant"]
    assert client.get("/api/expenses").get_json()["total"] == 25.0


def test_sync_picks_up_new_modified_and_removed_transactions(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[tx("a", 10.0), tx("b", 20.0), tx("c", 30.0)], cursor="cursor-1")]
    link_bank(client)
    assert client.get("/api/expenses").get_json()["total"] == 60.0

    fake_plaid.pages = [sync_page(
        added=[tx("d", 5.0)],
        modified=[tx("a", 11.25, name="Updated name", merchant="Updated")],
        removed=["b"], cursor="cursor-2")]
    result = client.post("/api/plaid/sync").get_json()
    assert (result["added"], result["modified"], result["removed"]) == (1, 1, 1) and result["errors"] == []
    assert fake_plaid.sync_requests[-1]["cursor"] == "cursor-1"       # asked only for what is new
    rows = sorted((e["title"], e["amount"]) for e in client.get("/api/expenses").get_json()["expenses"])
    assert rows == [("Merchant", 5.0), ("Merchant", 30.0), ("Updated", 11.25)]     # a changed, b gone, d new
    assert sql("SELECT sync_cursor FROM plaid_items")[0][0] == "cursor-2"


def test_syncing_the_same_data_twice_never_duplicates(client, fake_plaid):
    page = sync_page(added=[tx("a", 10.0), tx("b", 20.0)])
    fake_plaid.pages = [page]
    link_bank(client)
    fake_plaid.pages = [page, page]
    client.post("/api/plaid/sync"); client.post("/api/plaid/sync")
    assert client.get("/api/expenses").get_json()["count"] == 2


def test_a_transaction_that_becomes_a_refund_is_removed(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[tx("a", 10.0)])]
    link_bank(client)
    fake_plaid.pages = [sync_page(modified=[tx("a", -10.0)])]
    assert client.post("/api/plaid/sync").get_json()["removed"] == 1
    assert client.get("/api/expenses").get_json()["count"] == 0


def test_large_histories_are_read_page_by_page(client, fake_plaid):
    fake_plaid.pages = [
        sync_page(added=[tx("a", 1.0)], cursor="p1", has_more=True),
        sync_page(added=[tx("b", 2.0)], cursor="p2", has_more=True),
        sync_page(added=[tx("c", 4.0)], cursor="p3", has_more=False),
    ]
    link_bank(client)
    assert client.get("/api/expenses").get_json()["total"] == 7.0
    assert [r.get("cursor") for r in fake_plaid.sync_requests] == [None, "p1", "p2"]
    assert sql("SELECT sync_cursor FROM plaid_items")[0][0] == "p3"


def test_balances_are_refreshed_by_a_sync(client, fake_plaid):
    link_bank(client)
    fake_plaid.pages = [sync_page(accounts=[plaid_account("acc_credit", "Plaid Credit Card", "credit", "credit card", current=777.7)])]
    client.post("/api/plaid/sync")
    card = next(a for a in client.get("/api/accounts").get_json()["accounts"] if a["kind"] == "credit_card")
    assert card["balance"] == 777.7


def test_a_failed_sync_changes_nothing_and_says_so(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[tx("a", 10.0)], cursor="cursor-1")]
    link_bank(client)
    fake_plaid.fail_sync = True
    result = client.post("/api/plaid/sync")
    assert result.status_code == 200 and result.get_json()["errors"] == ["Could not update First Platypus Bank."]
    assert client.get("/api/expenses").get_json()["count"] == 1
    assert sql("SELECT sync_cursor FROM plaid_items")[0][0] == "cursor-1"


def test_if_the_first_sync_fails_the_bank_is_still_connected(client, fake_plaid):
    fake_plaid.fail_sync = True
    body = link_bank(client).get_json()
    assert "Try Refresh" in body["sync_error"] and body["added_accounts"] == 5
    assert body["sync"]["errors"] == ["Could not update First Platypus Bank."]
    assert len(client.get("/api/accounts").get_json()["accounts"]) == 5


def test_exchange_errors_are_reported_cleanly(client, fake_plaid):
    assert client.post("/api/plaid/exchange-token", json={}).status_code == 400
    fake_plaid.fail_exchange = True
    response = link_bank(client)
    assert response.status_code == 500 and response.get_json() == {"error": "Unable to retrieve Plaid accounts"}
    assert client.get("/api/accounts").get_json()["accounts"] == []


def test_a_bank_cannot_be_claimed_by_two_people(app, client, fake_plaid):
    link_bank(client)
    other = sign_in(app, SAM)
    assert link_bank(other).status_code == 409
    assert other.get("/api/accounts").get_json()["accounts"] == []


def test_removing_connected_accounts_stops_their_expenses_and_forgets_the_bank(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[tx("a", 10.0, "acc_credit"), tx("b", 20.0, "acc_checking")])]
    link_bank(client)
    accounts = client.get("/api/accounts").get_json()["accounts"]
    credit = next(a for a in accounts if a["kind"] == "credit_card")
    assert client.delete(f"/api/accounts/{credit['id']}").get_json()["removed_expenses"] == 1
    assert sql("SELECT COUNT(*) FROM plaid_items")[0][0] == 1            # other accounts still use it
    fake_plaid.pages = [sync_page(added=[tx("c", 99.0, "acc_credit")])]
    client.post("/api/plaid/sync")
    assert client.get("/api/expenses").get_json()["total"] == 20.0       # the removed card is not re-added
    for account in client.get("/api/accounts").get_json()["accounts"]:
        client.delete(f"/api/accounts/{account['id']}")
    assert sql("SELECT COUNT(*) FROM plaid_items")[0][0] == 0


def test_plaid_available_needs_the_keys(client, monkeypatch):
    monkeypatch.setenv("PLAID_CLIENT_ID", "id"); monkeypatch.setenv("PLAID_SECRET", "secret")
    assert client.get("/api/accounts").get_json()["plaid_available"] is True


def test_deleting_your_account_removes_money_data_too(client, fake_plaid):
    fake_plaid.pages = [sync_page(added=[tx("a", 10.0)])]
    link_bank(client)
    add_expense(client, "Cash", 3)
    assert client.delete("/api/profile", json={"password": ALEX["password"]}).status_code == 200
    for table in ("tracked_accounts", "expenses", "plaid_items"):
        assert sql(f"SELECT COUNT(*) FROM {table}")[0][0] == 0


# =============================================================================
# Upgrading an older database
# =============================================================================
def test_an_older_database_gets_the_new_columns_and_keeps_its_data(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, first_name TEXT NOT NULL, last_name TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))) STRICT;
        CREATE TABLE categories (category_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE) STRICT;
        CREATE TABLE plaid_items (item_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            plaid_item_id TEXT NOT NULL UNIQUE, access_token TEXT NOT NULL, institution_name TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))) STRICT;
        CREATE TABLE expenses (expense_id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL REFERENCES categories(category_id), amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
            description TEXT, expense_date TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual') STRICT;
        INSERT INTO users (email, password_hash, first_name, last_name) VALUES ('a@b.co', 'x', 'A', 'B');
        INSERT INTO categories (name) VALUES ('Car');
        INSERT INTO expenses (user_id, category_id, amount_cents, description, expense_date) VALUES (1, 1, 500, 'Gas', '2026-11-01');
    """)
    conn.commit(); conn.close()
    monkeypatch.setenv("CACHE_MONEY_DB", str(path))
    create_app(); create_app()                       # twice: must be safe to repeat
    conn = sqlite3.connect(path)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(expenses)")}
    assert {"title", "tracked_account_id", "plaid_transaction_id"} <= columns
    assert "sync_cursor" in {r[1] for r in conn.execute("PRAGMA table_info(plaid_items)")}
    assert conn.execute("SELECT description, title FROM expenses").fetchone() == ("Gas", None)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    assert {"tracked_accounts", "fund_quotes", "idx_expenses_plaid_tx", "trg_tracked_accounts_max_five"} <= names
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


# =============================================================================
# The HTML pages
# =============================================================================
pages = pytest.mark.skipif(not (BACKEND_DIR / "templates").is_dir(), reason="no templates folder")


@pages
@pytest.mark.parametrize("path", ["/expenses", "/investments", "/profile", "/setting", "/dashboard", "/budget"])
def test_every_page_renders_and_links_to_investments(client, path):
    page = client.get(path)
    assert page.status_code == 200 and b'<a href="/investments">Investments</a>' in page.data


@pages
def test_expenses_page_has_the_add_card_and_cash_expense_parts(client):
    html = client.get("/expenses").data.decode()
    for fragment in ('id="no-accounts-banner"', 'id="add-expense-btn"', 'id="expense-form"', 'name="category"',
                     'name="amount"', 'name="description"', 'name="date"', 'id="account-form"', 'id="plaid-btn"',
                     "Never enter your full card number"):
        assert fragment in html, fragment


@pages
def test_profile_page_also_has_the_cards_section(client):
    html = client.get("/profile").data.decode()
    assert 'id="accounts-panel"' in html and 'id="account-form"' in html and 'id="profile-form"' in html


@pages
def test_investments_page_loads_its_data_from_the_api(client):
    assert "/api/investments/top-funds" in client.get("/investments").data.decode()


@pages
def test_new_pages_need_sign_in(app):
    for path in ("/expenses", "/investments"):
        assert app.test_client().get(path).status_code == 302
