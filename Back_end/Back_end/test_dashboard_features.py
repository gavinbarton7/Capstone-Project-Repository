"""Tests for the Dashboard, budget plan, expenses summary, settings switches and profile photo.

Run:  python -m pytest -q          (they use a throw-away database, never the real one)
"""

import base64
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BACKEND_DIR = HERE if (HERE / "app.py").exists() else HERE.parent
sys.path.insert(0, str(BACKEND_DIR))

import market_data  # noqa: E402
from app import create_app  # noqa: E402
from dashboard_routes import MONTH_NAMES, previous_months  # noqa: E402
from db_connection import get_connection  # noqa: E402
from validation import EXPENSE_CATEGORIES  # noqa: E402

ALEX = {"first_name": "Alex", "last_name": "Lee", "email": "alex@example.com", "password": "correct-horse"}
SAM = {**ALEX, "first_name": "Sam", "email": "sam@example.com"}
TODAY = date.today()

# A real 1x1 PNG and a tiny JPEG start, as the browser would send them
PNG = "data:image/png;base64," + base64.b64encode(
    bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489")).decode()
JPG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 20).decode()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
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


def spend(client, description, amount, category="Groceries", day=None, **extra):
    body = {"description": description, "amount": amount, "category": category, **extra}
    if day:
        body["date"] = day
    response = client.post("/api/expenses", json=body)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["expense"]


def months_ago(count):
    """A date `count` months before today (the 15th, so it is always valid)."""
    year, month = previous_months(TODAY.year, TODAY.month, count + 1)[0]
    return date(year, month, 15).isoformat()


def dashboard(client):
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    return response.get_json()


# =============================================================================
# Dashboard: the empty start
# =============================================================================
def test_dashboard_needs_sign_in(app):
    for method, path in (("get", "/api/dashboard"), ("get", "/api/budget"), ("put", "/api/budget"),
                         ("delete", "/api/budget"), ("get", "/api/plaid/investments")):
        assert getattr(app.test_client(), method)(path).status_code == 401


def test_new_account_dashboard_is_empty(client):
    d = dashboard(client)
    assert d["month_label"] == f"{MONTH_NAMES[TODAY.month - 1]} {TODAY.year}"
    assert d["first_name"] == "Alex"
    assert d["budget"] == {"exists": False, "monthly_spent": 0, "total_budget": 0, "left_to_spend": 0,
                           "percent_used": 0, "categories": []}
    assert d["assets"] == {"total": 0, "bank_balance": 0, "savings": 0, "connected_accounts": 0}
    assert d["recent_transactions"] == []
    assert len(d["monthly_spending"]) == 6 and all(m["total"] == 0 for m in d["monthly_spending"])


# =============================================================================
# Budget plan: New budget / Save budget / Cancel
# =============================================================================
def test_template_has_the_nine_boxes_and_saves_nothing(client):
    body = client.get("/api/budget").get_json()
    assert body["category_names"] == EXPENSE_CATEGORIES and len(EXPENSE_CATEGORIES) == 9
    assert [box["name"] for box in body["budget"]["template"]] == EXPENSE_CATEGORIES
    assert body["budget"]["exists"] is False and all(v == 0 for v in body["budget"]["limits"].values())
    # Opening the form and pressing Cancel sends nothing, so the dashboard is unchanged
    assert dashboard(client)["budget"]["exists"] is False


def test_save_budget_updates_the_plan_and_left_to_spend(client):
    response = client.put("/api/budget", json={"limits": {"Groceries": 200, "Dining": "50.50", "Car": 0}})
    assert response.status_code == 200
    plan = response.get_json()["budget"]
    assert plan["exists"] and plan["total_budget"] == 250.5 and plan["limits"]["Groceries"] == 200
    budget = dashboard(client)["budget"]
    assert budget["left_to_spend"] == 250.5 and budget["monthly_spent"] == 0
    assert [(c["name"], c["limit"], c["spent"], c["percent"]) for c in budget["categories"]] == [
        ("Groceries", 200, 0, 0), ("Dining", 50.5, 0, 0)]       # Car (0) is not in the plan


def test_expenses_move_the_budget_bars(client):
    client.put("/api/budget", json={"limits": {"Groceries": 200, "Dining": 100}})
    spend(client, "Market", 50, "Groceries")
    spend(client, "Pizza", 25, "Dining")
    spend(client, "Bus", 10, "Car")                                 # not in the plan, still counts as spending
    budget = dashboard(client)["budget"]
    assert budget["monthly_spent"] == 85 and budget["total_budget"] == 300 and budget["left_to_spend"] == 215
    by_name = {c["name"]: c for c in budget["categories"]}
    assert (by_name["Groceries"]["spent"], by_name["Groceries"]["percent"]) == (50, 25)
    assert (by_name["Dining"]["spent"], by_name["Dining"]["percent"]) == (25, 25)
    assert budget["percent_used"] == 28


def test_over_budget_bar_stops_at_100_and_left_to_spend_at_zero(client):
    client.put("/api/budget", json={"limits": {"Dining": 20}})
    spend(client, "Feast", 30, "Dining")
    budget = dashboard(client)["budget"]
    assert budget["categories"][0]["percent"] == 100 and budget["categories"][0]["over_budget"] is True
    assert budget["left_to_spend"] == 0


def test_deleting_an_expense_moves_the_numbers_back(client):
    client.put("/api/budget", json={"limits": {"Groceries": 100}})
    item = spend(client, "Market", 40)
    assert dashboard(client)["budget"]["monthly_spent"] == 40
    assert client.delete(f"/api/expenses/{item['id']}").status_code == 200
    assert dashboard(client)["budget"]["monthly_spent"] == 0


def test_only_this_months_expenses_count(client):
    client.put("/api/budget", json={"limits": {"Groceries": 100}})
    spend(client, "Old", 70, day=months_ago(2))
    spend(client, "New", 5)
    assert dashboard(client)["budget"]["monthly_spent"] == 5


def test_saving_again_replaces_and_all_zero_clears(client):
    client.put("/api/budget", json={"limits": {"Groceries": 100}})
    client.put("/api/budget", json={"limits": {"Dining": 40}})
    plan = client.get("/api/budget").get_json()["budget"]
    assert plan["total_budget"] == 40 and plan["limits"]["Groceries"] == 0
    with get_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM budgets").fetchone()[0] == 1     # replaced, not piled up
    cleared = client.put("/api/budget", json={"limits": {c: 0 for c in EXPENSE_CATEGORIES}}).get_json()["budget"]
    assert cleared["exists"] is False
    assert client.delete("/api/budget").status_code == 200


@pytest.mark.parametrize("body", [
    {}, {"limits": []}, {"limits": {"Pets": 5}}, {"limits": {"Dining": -5}},
    {"limits": {"Dining": "abc"}}, {"limits": {"Dining": 1.234}}, {"limits": {"Dining": 99_999_999}},
])
def test_bad_budget_is_rejected_and_nothing_is_saved(client, body):
    assert client.put("/api/budget", json=body).status_code == 400
    assert client.get("/api/budget").get_json()["budget"]["exists"] is False


def test_budget_accepts_the_older_items_style_and_category_spellings(client):
    client.put("/api/budget", json={"items": [{"title": "rent/mortgage", "amount": 900}, {"title": "DINING", "amount": 10}]})
    assert client.get("/api/budget").get_json()["budget"]["limits"]["Rent / Mortgage"] == 900


def test_a_plan_keeps_working_next_month_and_old_budgets_api_still_works(app, client):
    client.put("/api/budget", json={"limits": {"Groceries": 100}})
    with get_connection() as conn:                  # pretend the plan was saved last month
        conn.execute("UPDATE budgets SET month = '2020-01'"); conn.commit()
    assert dashboard(client)["budget"]["total_budget"] == 100
    client.put("/api/budget", json={"limits": {"Groceries": 150}})     # a new month gets its own row
    assert dashboard(client)["budget"]["total_budget"] == 150
    # the older list-of-items API is untouched
    assert client.post("/api/budgets", json={"items": [{"title": "Trip", "amount": 5}]}).status_code == 201
    assert len(client.get("/api/budgets").get_json()["budgets"]) == 3


def test_budgets_are_private(app, client):
    client.put("/api/budget", json={"limits": {"Groceries": 100}})
    sam = sign_in(app, SAM)
    assert sam.get("/api/budget").get_json()["budget"]["exists"] is False
    assert dashboard(sam)["budget"]["total_budget"] == 0


# =============================================================================
# Recent transactions + the 6 month chart
# =============================================================================
def test_recent_transactions_are_the_5_newest_first_with_a_minus(client):
    for i in range(7):
        spend(client, f"Item {i}", 10 + i, "Dining", day=f"2026-0{i + 1}-10" if date(2026, i + 1, 10) <= TODAY else None)
    recent = dashboard(client)["recent_transactions"]
    assert len(recent) == 5
    dates = [r["date"] for r in recent]
    assert dates == sorted(dates, reverse=True)
    first = recent[0]
    assert first["category"] == "Dining" and first["amount_display"] == f"-${first['amount']:,.2f}"
    assert {"description", "date", "date_display", "amount", "category"} <= first.keys()


def test_recent_transactions_follow_the_date_format_setting(client):
    spend(client, "Coffee", 3, "Dining", day="2026-03-04")
    client.put("/api/settings", json={"date_format": "DD/MM/YYYY"})
    assert dashboard(client)["recent_transactions"][0]["date_display"] == "04/03/2026"


def test_six_month_chart_has_short_names_oldest_first_and_current_last(client):
    spend(client, "Now", 12.5)
    spend(client, "Two ago", 40, day=months_ago(2))
    spend(client, "Seven ago", 99, day=months_ago(7))              # outside the chart
    chart = dashboard(client)["monthly_spending"]
    assert [m["month"] for m in chart] == [MONTH_NAMES[m - 1][:3] for _, m in previous_months(TODAY.year, TODAY.month, 6)]
    assert chart[-1]["current"] is True and sum(m["current"] for m in chart) == 1
    assert chart[-1]["total"] == 12.5 and chart[-3]["total"] == 40 and sum(m["total"] for m in chart) == 52.5


def test_change_against_last_month(client):
    spend(client, "Last", 100, day=months_ago(1))
    spend(client, "Now", 150)
    change = dashboard(client)["spending_change"]
    assert change == {"previous_month_total": 100, "difference": 50, "percent": 50}


def test_previous_months_crosses_the_year_boundary():
    assert previous_months(2026, 2, 4) == [(2025, 11), (2025, 12), (2026, 1), (2026, 2)]


# =============================================================================
# Bank assets
# =============================================================================
def test_assets_bank_savings_and_connected_count(client):
    client.post("/api/accounts", json={"name": "Checking", "kind": "checking", "balance": 1000})
    client.post("/api/accounts", json={"name": "Rainy day", "kind": "savings", "balance": 500.25})
    client.post("/api/accounts", json={"name": "Visa", "kind": "credit_card", "balance": 300, "last4": "4242"})
    client.post("/api/accounts", json={"name": "No balance yet", "kind": "checking"})
    assets = dashboard(client)["assets"]
    # the card's balance is money owed, so it is not an asset; but it is a connected account
    assert assets == {"total": 1500.25, "bank_balance": 1000, "savings": 500.25, "connected_accounts": 4}


def test_account_json_also_has_the_react_names(client):
    client.post("/api/accounts", json={"name": "Rainy day", "kind": "savings", "balance": 5, "last4": "1234"})
    account = client.get("/api/accounts").get_json()["accounts"][0]
    assert (account["current_balance"], account["subtype"], account["mask"]) == (5, "savings", "1234")


# =============================================================================
# Expenses page: required category, summary boxes, Manual / Automated
# =============================================================================
def test_expenses_summary_is_blank_until_something_is_added(client):
    body = client.get("/api/expenses").get_json()
    assert body["summary"] == {"total_spent": 0, "total_expenses": 0, "top_categories": [], "top_category": ""}
    assert body["expenses"] == []


def test_summary_total_count_and_top_category(client):
    spend(client, "A", 10, "Dining")
    spend(client, "B", 5.5, "Dining")
    spend(client, "C", 12, "Car")
    summary = client.get("/api/expenses").get_json()["summary"]
    assert summary == {"total_spent": 27.5, "total_expenses": 3, "top_categories": ["Dining"], "top_category": "Dining"}


def test_tied_top_categories_are_all_shown(client):
    spend(client, "A", 10, "Car")
    spend(client, "B", 10, "Dining")
    spend(client, "C", 3, "Other")
    summary = client.get("/api/expenses").get_json()["summary"]
    assert summary["top_categories"] == ["Dining", "Car"] and summary["top_category"] == "Dining, Car"   # list order


def test_description_is_the_text_and_manual_label(client):
    item = spend(client, "Haircut", 25, "Other")
    assert (item["description"], item["title"], item["note"]) == ("Haircut", "Haircut", None)
    assert item["source"] == "manual" and item["source_label"] == "Manual"


@pytest.mark.parametrize("category", ["Groceries", "dining", "RENT / MORTGAGE", "rent/mortgage", "Credit Cards"])
def test_category_spellings_are_matched_to_the_nine(client, category):
    assert spend(client, "x", 1, category)["category"] in EXPENSE_CATEGORIES


def test_category_is_required_and_must_be_one_of_the_nine(client):
    assert "required" in client.post("/api/expenses", json={"description": "x", "amount": 1}).get_json()["error"]
    assert "one of" in client.post("/api/expenses", json={"description": "x", "amount": 1, "category": "Pets"}).get_json()["error"]
    assert client.get("/api/expenses").get_json()["count"] == 0


def test_automated_plaid_expenses_use_the_nine_categories():
    import plaid_sync
    def tx(primary, detailed):
        return plaid_sync.expense_from_transaction({
            "amount": 5, "date": "2026-11-01", "name": "x", "iso_currency_code": "USD",
            "personal_finance_category": {"primary": primary, "detailed": detailed}})["category"]
    assert tx("FOOD_AND_DRINK", "FOOD_AND_DRINK_GROCERIES") == "Groceries"
    assert tx("FOOD_AND_DRINK", "FOOD_AND_DRINK_COFFEE") == "Dining"
    assert tx("RENT_AND_UTILITIES", "RENT_AND_UTILITIES_RENT") == "Rent / Mortgage"
    assert tx("RENT_AND_UTILITIES", "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY") == "Utilities"
    assert tx("TRANSPORTATION", "TRANSPORTATION_GAS") == "Car"
    assert tx("GENERAL_MERCHANDISE", "GENERAL_MERCHANDISE_CLOTHING") == "Shopping"
    assert tx("ENTERTAINMENT", "ENTERTAINMENT_MUSIC") == "Entertainment"
    assert tx("MEDICAL", "MEDICAL_DENTAL") == "Other"
    assert tx("LOAN_PAYMENTS", "LOAN_PAYMENTS_CAR_PAYMENT") == "Car"


# =============================================================================
# Settings: language / date format / week start + the two switches
# =============================================================================
def test_settings_defaults_include_the_switches_on(client):
    s = client.get("/api/settings").get_json()["settings"]
    assert s["email_notifications"] is True and s["budget_alerts"] is True
    assert s["week_starts_on"] == "Sunday" and s["language_label"] == "English (US)"


def test_switches_are_saved_and_come_back_after_signing_in_again(app, client):
    r = client.put("/api/settings", json={"email_notifications": False})
    assert r.status_code == 200 and r.get_json()["settings"]["email_notifications"] is False
    assert r.get_json()["settings"]["budget_alerts"] is True               # the other one is untouched
    client.put("/api/settings", json={"budgetAlerts": False})              # the React spelling
    again = app.test_client()
    again.post("/api/auth/login", json={"email": ALEX["email"], "password": ALEX["password"]})
    s = again.get("/api/settings").get_json()["settings"]
    assert (s["email_notifications"], s["budget_alerts"]) == (False, False)
    client.put("/api/settings", json={"email_notifications": True, "budget_alerts": True})
    assert client.get("/api/settings").get_json()["settings"]["budget_alerts"] is True


@pytest.mark.parametrize("value", ["yes", 1, 0, None, "false"])
def test_a_switch_must_be_true_or_false(client, value):
    assert client.put("/api/settings", json={"email_notifications": value}).status_code == 400


def test_react_wording_for_the_dropdowns(client):
    r = client.put("/api/settings", json={"language": "English (UK)", "dateFormat": "YYYY-MM-DD", "weekStartsOn": "Monday"})
    s = r.get_json()["settings"]
    assert (s["language"], s["date_format"], s["week_start"], s["week_starts_on"]) == ("en-GB", "YYYY-MM-DD", "monday", "Monday")


def test_settings_do_not_leak_between_people(app, client):
    client.put("/api/settings", json={"budget_alerts": False, "date_format": "DD/MM/YYYY"})
    s = sign_in(app, SAM).get("/api/settings").get_json()["settings"]
    assert s["budget_alerts"] is True and s["date_format"] == "MM/DD/YYYY"


# =============================================================================
# Profile: React shape, photo
# =============================================================================
FULL = {"first_name": "Alex", "last_name": "Lee", "email": "alex@example.com", "phone": "(555) 123-4567",
        "birthday": "1990-05-17", "street": "1 Main St", "city": "Boston", "state": "MA", "zip": "02134", "photo": None}


def test_profile_starts_with_empty_text_and_no_photo(client):
    p = client.get("/api/profile").get_json()["profile"]
    assert p["first_name"] == "Alex" and p["last_name"] == "Lee" and p["photo"] is None
    assert (p["phone"], p["birthday"], p["street"], p["city"], p["state"], p["zip"]) == ("",) * 6
    assert p["member_since"] and client.get("/api/profile").get_json()["user"]["first_name"] == "Alex"


def test_save_profile_with_the_whole_form(client):
    r = client.put("/api/profile", json=FULL)
    assert r.status_code == 200
    p = r.get_json()["profile"]
    assert p["phone"] == "5551234567" and p["zip"] == "02134" and p["street"] == "1 Main St" and p["birthday"] == "1990-05-17"
    assert client.get("/api/profile").get_json()["profile"] == p
    assert client.get("/api/auth/me").get_json()["user"]["city"] == "Boston"


def test_nothing_is_saved_without_a_put(client):
    client.get("/api/profile")
    assert client.get("/api/profile").get_json()["profile"]["city"] == ""


@pytest.mark.parametrize("photo", [PNG, JPG])
def test_change_photo_saves_png_and_jpg(client, photo):
    r = client.put("/api/profile", json={**FULL, "photo": photo})
    assert r.status_code == 200 and r.get_json()["profile"]["photo"] == photo
    assert client.get("/api/profile").get_json()["profile"]["photo"] == photo


def test_photo_can_be_removed(client):
    client.put("/api/profile", json={"photo": PNG})
    assert client.put("/api/profile", json={"photo": None}).get_json()["profile"]["photo"] is None
    client.put("/api/profile", json={"photo": PNG})
    assert client.put("/api/profile", json={"photo": ""}).get_json()["profile"]["photo"] is None


@pytest.mark.parametrize("photo", [
    "data:image/gif;base64,R0lGODlh", "data:image/svg+xml;base64,PHN2Zz4=", "https://example.com/me.png",
    "data:image/png;base64,!!!!", "data:image/png;base64," + base64.b64encode(b"not a picture at all").decode(),
    "data:image/png;base64," + "A" * 600_000, 12345,
])
def test_bad_photos_are_rejected_and_the_old_one_stays(client, photo):
    client.put("/api/profile", json={"photo": PNG})
    r = client.put("/api/profile", json={"photo": photo})
    assert r.status_code == 400 and "JPG or PNG" in r.get_json()["error"] or "too large" in r.get_json()["error"]
    assert client.get("/api/profile").get_json()["profile"]["photo"] == PNG


def test_the_photo_is_private(app, client):
    client.put("/api/profile", json={"photo": PNG})
    assert sign_in(app, SAM).get("/api/profile").get_json()["profile"]["photo"] is None


def test_email_change_still_works_with_the_new_profile_shape(app, client):
    client.put("/api/profile", json={**FULL, "email": "new@example.com"})
    assert app.test_client().post("/api/auth/login", json={"email": "new@example.com", "password": ALEX["password"]}).status_code == 200


# =============================================================================
# React investments call, serving the built site, older databases
# =============================================================================
def test_plaid_investments_lists_own_holdings(client):
    assert client.get("/api/plaid/investments").get_json() == {"investments": []}
    with get_connection() as conn:
        uid = conn.execute("SELECT user_id FROM users").fetchone()[0]
        conn.execute("INSERT INTO investments (user_id, type, ticker, value_cents) VALUES (?, 'stock', 'AAPL', 12345)", (uid,))
        conn.commit()
    item = client.get("/api/plaid/investments").get_json()["investments"][0]
    assert (item["symbol"], item["type"], item["value"]) == ("AAPL", "stock", 123.45)


def test_serves_a_built_react_site_when_there_is_one(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>REACT</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setenv("CACHE_MONEY_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("FRONTEND_DIST", str(dist))
    monkeypatch.delenv("SERVE_HTML_PAGES", raising=False)
    client = create_app().test_client()
    assert b"REACT" in client.get("/").data and b"REACT" in client.get("/dashboard").data   # React Router paths
    assert client.get("/assets/app.js").data == b"console.log(1)"
    assert client.get("/api/health").get_json()["status"] == "ok"                           # the API still works
    assert client.get("/api/nope").status_code == 404 and client.get("/api/nope").is_json
    assert b"secret" not in client.get("/..%2fsecret.txt").data and b"secret" not in client.get("/../secret.txt").data


def test_html_pages_are_used_when_there_is_no_react_build(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_MONEY_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "does-not-exist"))
    monkeypatch.setenv("SERVE_FRONTEND", "1")
    app = create_app()
    assert app.config["FRONTEND_DIST"] is None and app.config["PAGES_ENABLED"] is True


def test_an_older_database_is_upgraded_without_losing_data(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE users (user_id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            first_name TEXT NOT NULL, last_name TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now'))) STRICT;
        CREATE TABLE user_settings (user_id INTEGER PRIMARY KEY, language TEXT NOT NULL DEFAULT 'en-US',
            date_format TEXT NOT NULL DEFAULT 'MM/DD/YYYY', week_start TEXT NOT NULL DEFAULT 'sunday') STRICT;
        INSERT INTO users (email, password_hash, first_name, last_name) VALUES ('a@b.co', 'x', 'Old', 'Timer');
        INSERT INTO user_settings (user_id, language) VALUES (1, 'es');
    """)
    old.commit(); old.close()
    monkeypatch.setenv("CACHE_MONEY_DB", str(path))
    create_app()
    conn = sqlite3.connect(path)
    settings_columns = {r[1] for r in conn.execute("PRAGMA table_info(user_settings)")}
    user_columns = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
    assert {"email_notifications", "budget_alerts"} <= settings_columns and "photo" in user_columns
    assert conn.execute("SELECT language, email_notifications FROM user_settings").fetchone() == ("es", 1)      # older rows start with the switches on
    names = {r[0] for r in conn.execute("SELECT name FROM categories")}
    assert set(EXPENSE_CATEGORIES) <= names


def test_percent_rounds_halves_up_like_the_react_page():
    from dashboard_routes import percent_of
    assert percent_of(4250, 10000) == 43 and percent_of(4225, 20000) == 21 and percent_of(1, 0) == 0
    assert percent_of(1, 3) == 33 and percent_of(2, 3) == 67
