"""Tests for POST /api/plaid/disconnect (the Disconnect Plaid button on Bank Accounts).

Run:  python -m pytest test_disconnect_plaid.py
"""
import pytest

import test_investments_and_logs as base
from test_investments_and_logs import ALEX, link, sign_in, sql

SAM = {**ALEX, "first_name": "Sam", "email": "sam@example.com"}


class FakePlaid(base.FakePlaid):
    """The investments fake, plus Plaid's /item/remove."""
    def __init__(self):
        super().__init__()
        self.removed_tokens = []
        self.fail_remove = False

    def item_remove(self, request):
        if self.fail_remove:
            raise RuntimeError("network down")
        self.removed_tokens.append(request.to_dict()["access_token"])
        return {"request_id": "req-1"}


@pytest.fixture
def fake(monkeypatch):
    import plaid_routes
    fake = FakePlaid()
    monkeypatch.setattr(plaid_routes, "plaid_client", fake)
    return fake


app = base.app
client = base.client


def test_disconnect_removes_linked_banks_but_keeps_manual_data(app, client, fake):
    card = client.post("/api/accounts", json={"name": "Cash card", "kind": "checking"})
    assert card.status_code == 201
    assert client.post("/api/expenses", json={"title": "Coffee", "amount": 4.5, "category": "Dining"}).status_code == 201
    assert link(client).status_code == 200

    plaid_accounts = [a for a in client.get("/api/accounts").get_json()["accounts"] if a["source"] == "plaid"]
    assert plaid_accounts
    assert client.post("/api/expenses", json={"title": "Bank lunch", "amount": 12, "category": "Dining",
                                              "account_id": plaid_accounts[0]["id"]}).status_code == 201
    assert client.get("/api/plaid/investments").get_json()["investments"]

    response = client.post("/api/plaid/disconnect")
    body = response.get_json()
    assert response.status_code == 200 and body["ok"] is True
    assert body["removed_banks"] == 1
    assert body["removed_accounts"] == len(plaid_accounts)
    assert body["removed_expenses"] == 1
    assert fake.removed_tokens == ["access-secret-token-1"]       # Plaid was told to cancel it

    accounts = client.get("/api/accounts").get_json()["accounts"]
    assert [a["name"] for a in accounts] == ["Cash card"]
    assert [e["title"] for e in client.get("/api/expenses").get_json()["expenses"]] == ["Coffee"]
    investments = client.get("/api/plaid/investments").get_json()
    assert investments["investments"] == [] and investments["has_linked_banks"] is False
    assert sql(app, "SELECT COUNT(*) FROM plaid_items")[0][0] == 0
    assert sql(app, "SELECT COUNT(*) FROM investment_holdings")[0][0] == 0


def test_disconnect_only_touches_the_signed_in_person(app, client, fake):
    assert client.post("/api/accounts", json={"name": "Alex card", "kind": "checking"}).status_code == 201
    sam = sign_in(app, SAM)
    assert link(sam).status_code == 200

    assert client.post("/api/plaid/disconnect").get_json()["removed_banks"] == 0   # Alex has no bank
    assert sql(app, "SELECT COUNT(*) FROM plaid_items")[0][0] == 1                  # Sam's is still there

    assert sam.post("/api/plaid/disconnect").get_json()["removed_banks"] == 1
    assert sam.get("/api/accounts").get_json()["accounts"] == []
    assert [a["name"] for a in client.get("/api/accounts").get_json()["accounts"]] == ["Alex card"]


def test_disconnect_with_nothing_linked_is_fine(client, fake):
    body = client.post("/api/plaid/disconnect").get_json()
    assert body == {"ok": True, "removed_banks": 0, "removed_accounts": 0, "removed_expenses": 0}
    assert fake.removed_tokens == []


def test_bank_is_forgotten_even_if_plaid_cannot_be_reached(app, client, fake):
    assert link(client).status_code == 200
    fake.fail_remove = True
    assert client.post("/api/plaid/disconnect").get_json()["removed_banks"] == 1
    assert sql(app, "SELECT COUNT(*) FROM plaid_items")[0][0] == 0


def test_disconnect_needs_sign_in(app, fake):
    assert app.test_client().post("/api/plaid/disconnect").status_code == 401


# =============================================================================
# Plaid accounts are copied to bank_accounts (Testing Website change)
# =============================================================================
def test_linked_accounts_are_also_saved_in_bank_accounts(app, client, fake):
    assert link(client).status_code == 200
    tracked = sql(app, "SELECT plaid_account_id, name FROM tracked_accounts WHERE source = 'plaid' ORDER BY 1")
    mirrored = sql(app, "SELECT plaid_account_id, name FROM bank_accounts ORDER BY 1")
    assert tracked and mirrored == tracked
    types = {row[0] for row in sql(app, "SELECT type FROM bank_accounts")}
    assert types <= {"checking", "savings", "credit"}
    assert all(number.startswith("****") for (number,) in sql(app, "SELECT account_number FROM bank_accounts"))


def test_bank_accounts_follows_renames_removals_and_disconnect(app, client, fake):
    assert link(client).status_code == 200
    accounts = [a for a in client.get("/api/accounts").get_json()["accounts"] if a["source"] == "plaid"]
    first = accounts[0]
    client.put(f"/api/accounts/{first['id']}", json={"name": "Renamed"})
    assert ("Renamed",) in sql(app, "SELECT name FROM bank_accounts")
    client.delete(f"/api/accounts/{first['id']}")
    assert sql(app, "SELECT COUNT(*) FROM bank_accounts")[0][0] == len(accounts) - 1
    link(client)                                          # link again, then disconnect
    assert sql(app, "SELECT COUNT(*) FROM bank_accounts")[0][0] > 0
    client.post("/api/plaid/disconnect")
    assert sql(app, "SELECT COUNT(*) FROM bank_accounts")[0][0] == 0


def test_manual_cards_are_not_put_in_bank_accounts(app, client, fake):
    assert client.post("/api/accounts", json={"name": "Cash card", "kind": "checking"}).status_code == 201
    assert sql(app, "SELECT COUNT(*) FROM bank_accounts")[0][0] == 0


def test_accounts_linked_before_the_change_are_copied_at_startup(app, client, fake):
    import db_connection
    assert link(client).status_code == 200
    conn = db_connection.get_connection()
    conn.execute("DELETE FROM bank_accounts")             # as in a database from before this change
    conn.commit(); conn.close()
    db_connection.init_db()
    assert sql(app, "SELECT COUNT(*) FROM bank_accounts")[0][0] == \
        sql(app, "SELECT COUNT(*) FROM tracked_accounts WHERE source = 'plaid'")[0][0] > 0
