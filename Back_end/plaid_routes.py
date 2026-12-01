"""Bank connection through Plaid (Sandbox): link a bank, then pull its transactions in as expenses.

Needs `pip install plaid-python python-dotenv` and PLAID_CLIENT_ID / PLAID_SECRET
(in the environment or a .env file). app.py leaves this file out automatically when the
packages are missing, so the rest of the backend still runs without them.

Endpoints (all need a signed-in user, otherwise 401)
    POST /api/plaid/link-token       -> {link_token}    start Plaid Link in the browser
    POST /api/plaid/exchange-token   {public_token, institution_name?}
                                     Plaid Link finished: save the bank, add its accounts
                                     (up to the limit of 5 per person) and do a first sync.
                                     -> {item_id, accounts: [...], added_accounts,
                                         skipped_accounts, sync | sync_error}
    POST /api/plaid/sync             pull new transactions for every connected bank
                                     -> {added, modified, removed, skipped, items, errors}

THE FLOW
    1. The page asks /link-token, opens Plaid Link with it.
    2. The person picks a bank and logs in (Sandbox: user_good / pass_good).
    3. Plaid Link gives the page a short-lived public_token -> POST it to /exchange-token.
    4. We swap it for a permanent access_token (kept in plaid_items), save the accounts
       (tracked_accounts) and fetch the transactions (expenses).
    5. Later: POST /sync fetches only what is new (plaid_sync.py explains the cursor).
    Plaid has no way to call us on a laptop (webhooks), so new transactions only arrive
    when /sync is called, e.g. by a "Refresh from bank" button.

Where the logic lives: this file only talks to Plaid. What gets saved, and the rules for
what counts as an expense, are in plaid_sync.py.

The response of /exchange-token keeps the keys the React Bank accounts page already
reads (item_id, accounts[].account_id/name/mask/subtype/current_balance ...) and adds
`id` (our tracked account id) and `status` to each account:
    "added" | "exists" | "skipped_limit" (already tracking 5) | "skipped_type" (a loan or investment account)
"""

import os

import plaid
from dotenv import load_dotenv
from flask import Blueprint, g, jsonify
from plaid.api import plaid_api
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.country_code import CountryCode
from plaid.model.institutions_get_by_id_request import InstitutionsGetByIdRequest
from plaid.model.item_get_request import ItemGetRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.products import Products
from plaid.model.transactions_sync_request import TransactionsSyncRequest
from plaid.model.transactions_sync_request_options import TransactionsSyncRequestOptions

import plaid_sync
from auth import json_body, login_required
from db_connection import db

load_dotenv()

plaid_bp = Blueprint('plaid', __name__)

configuration = plaid.Configuration(
    host=plaid.Environment.Sandbox,
    api_key={
        'clientId': os.getenv('PLAID_CLIENT_ID'),
        'secret': os.getenv('PLAID_SECRET')
    }
)

api_client = plaid.ApiClient(configuration)
plaid_client = plaid_api.PlaidApi(api_client)


# =============================================================================
# Helpers that talk to Plaid (everything else is in plaid_sync.py)
# =============================================================================
def _fetch_page(access_token, cursor):
    """One page of /transactions/sync as plain dicts (the shape plaid_sync.sync_item expects)."""
    arguments = {
        'access_token': access_token,
        'count': 500,
        'options': TransactionsSyncRequestOptions(include_personal_finance_category=True),
    }
    if cursor:
        arguments['cursor'] = cursor

    response = plaid_client.transactions_sync(TransactionsSyncRequest(**arguments)).to_dict()
    return {
        'added': response.get('added') or [],
        'modified': response.get('modified') or [],
        'removed': response.get('removed') or [],
        'next_cursor': response.get('next_cursor'),
        'has_more': bool(response.get('has_more')),
        'accounts': response.get('accounts') or [],
    }


def _institution_name(access_token):
    """The bank's name (e.g. "First Platypus Bank"), or None if Plaid will not say."""
    try:
        item = plaid_client.item_get(ItemGetRequest(access_token=access_token)).to_dict()['item']
        institution_id = item.get('institution_id')
        if not institution_id:
            return None
        institution = plaid_client.institutions_get_by_id(
            InstitutionsGetByIdRequest(
                institution_id=institution_id,
                country_codes=[CountryCode('US')],
            )
        ).to_dict()['institution']
        return institution.get('name')
    except Exception as error:
        print('Plaid institution lookup error:', error)
        return None


# =============================================================================
# Endpoints
# =============================================================================
@plaid_bp.route('/link-token', methods=['POST'])
@login_required
def create_link_token():
    try:
        link_request = LinkTokenCreateRequest(
            products=[
                Products('transactions')
            ],
            client_name='Cache Money',
            country_codes=[
                CountryCode('US')
            ],
            language='en',
            user=LinkTokenCreateRequestUser(
                client_user_id=str(g.user['user_id'])   # Plaid's id for this person = ours
            )
        )

        response = plaid_client.link_token_create(link_request)

        return jsonify({
            'link_token': response['link_token']
        })

    except Exception as error:
        print('Plaid link token error:', error)

        return jsonify({
            'error': 'Unable to create Plaid link token'
        }), 500


@plaid_bp.route('/exchange-token', methods=['POST'])
@login_required
def exchange_token():
    data = json_body()
    if not data.get('public_token'):
        return jsonify({
            'error': 'Public token is required'
        }), 400

    try:
        exchange_response = plaid_client.item_public_token_exchange(
            ItemPublicTokenExchangeRequest(public_token=data['public_token'])
        )
        access_token = exchange_response['access_token']
        item_id = exchange_response['item_id']

        accounts_response = plaid_client.accounts_get(
            AccountsGetRequest(access_token=access_token)
        ).to_dict()

        accounts = []
        for account in accounts_response['accounts']:
            accounts.append({
                'account_id': account['account_id'],
                'name': account['name'],
                'official_name': account.get('official_name'),
                'mask': account.get('mask'),
                'type': str(plaid_sync.plain(account.get('type'))),
                'subtype': str(plaid_sync.plain(account.get('subtype'))),
                'current_balance': account['balances'].get('current'),
                'available_balance': account['balances'].get('available'),
                'currency': account['balances'].get('iso_currency_code')
            })

        # Plaid Link tells the page the bank's name; fall back to asking Plaid.
        institution_name = data.get('institution_name') or _institution_name(access_token)
    except Exception as error:
        print('Plaid token exchange error:', error)

        return jsonify({
            'error': 'Unable to retrieve Plaid accounts'
        }), 500

    # Save the bank connection and its accounts (up to the limit of 5 per person).
    try:
        with db() as conn:
            linked = plaid_sync.save_link(
                conn, g.user['user_id'], item_id, access_token, institution_name, accounts
            )
    except ValueError as error:
        return jsonify({'error': str(error)}), 409

    # First pull of transactions. Plaid can need a few seconds after linking, so an
    # empty result is normal: "Refresh from bank" (/sync) picks the rest up later.
    sync, sync_error = None, None
    try:
        with db() as conn:
            sync = plaid_sync.sync_user(conn, g.user['user_id'], _fetch_page)
    except Exception as error:
        print('Plaid first sync error:', error)
        sync_error = 'Bank connected, but the first update of your expenses failed. Try Refresh.'
    if sync and sync['errors']:          # the bank itself could not be read right now
        sync_error = 'Bank connected, but the first update of your expenses failed. Try Refresh.'

    statuses = [account['status'] for account in linked['accounts']]
    response = {
        'item_id': item_id,
        'accounts': linked['accounts'],
        'added_accounts': statuses.count('added'),
        'skipped_accounts': statuses.count('skipped_limit'),
    }
    if sync is not None:
        response['sync'] = sync
    if sync_error:
        response['sync_error'] = sync_error
    return jsonify(response)


@plaid_bp.route('/sync', methods=['POST'])
@login_required
def sync_transactions():
    try:
        with db() as conn:
            totals = plaid_sync.sync_user(conn, g.user['user_id'], _fetch_page)
    except Exception as error:
        print('Plaid sync error:', error)
        return jsonify({'error': 'Unable to update expenses from your bank'}), 500
    return jsonify(totals)
