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
    DELETE /api/plaid/connection     DISCONNECT Plaid: removes every linked bank and everything that
                                     came from Plaid (its cards/accounts, imported expenses and
                                     investments) so the app looks empty again. Expenses and cards
                                     typed in by hand, the budget and the profile are kept.
                                     -> {banks, accounts, expenses, investments}
    POST /api/plaid/investments/refresh
                                     pull investment accounts + holdings (brokerage, 401(k), IRA ...)
                                     for every connected bank -> {items, accounts, holdings,
                                     errors: [{institution, code, message}], no_investments: [...]}

INVESTMENTS
    /link-token accepts {"product": "investments"} to open Plaid Link for brokerage /
    retirement logins. Without it the normal bank flow is used and investments are
    requested as an OPTIONAL extra, so a bank that has them shares them too. /exchange-token
    accepts the same "product" and, when it is "investments", skips the transactions pull.
    After any link the holdings are pulled once quietly (`investments` in the response).
    What is saved and shown is in investment_sync.py / investment_routes.py.

LOGGING  (developer logs only, see dev_logging.py): every call to Plaid is written to
    logs/api.log as plaid_call (name, ms) or plaid_error (Plaid's error code, type and
    request id). Tokens and keys are never written.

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
import time

import plaid
from dotenv import load_dotenv
from flask import Blueprint, g, jsonify
from plaid.api import plaid_api
from plaid.model.accounts_get_request import AccountsGetRequest
from plaid.model.country_code import CountryCode
from plaid.model.institutions_get_by_id_request import InstitutionsGetByIdRequest
from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest
from plaid.model.item_get_request import ItemGetRequest
from plaid.model.item_remove_request import ItemRemoveRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.products import Products
from plaid.model.transactions_sync_request import TransactionsSyncRequest
from plaid.model.transactions_sync_request_options import TransactionsSyncRequestOptions

import investment_sync
import plaid_sync
from auth import json_body, login_required
from db_connection import db
from dev_logging import log_event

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
# =============================================================================
# Every call to Plaid goes through here so it ends up in the developer log
# =============================================================================
def _error_details(error):
    """(code, type, message, plaid_request_id) of a plaid.ApiException; safe on anything."""
    import json
    body = getattr(error, 'body', None)
    try:
        info = json.loads(body) if isinstance(body, (str, bytes)) else {}
    except ValueError:
        info = {}
    if not isinstance(info, dict):
        info = {}
    return (info.get('error_code'), info.get('error_type'),
            info.get('display_message') or info.get('error_message') or str(error)[:200],
            info.get('request_id'))


def _call(name, function, *args, **kwargs):
    """Run one Plaid SDK call and log it: plaid_call on success, plaid_error on failure
    (then re-raise). Never logs the request, so no tokens or keys can leak."""
    started = time.perf_counter()
    try:
        result = function(*args, **kwargs)
    except plaid.ApiException as error:
        code, kind, message, plaid_request = _error_details(error)
        log_event('api', 'plaid_error', 'ERROR', call=name, code=code, type=kind,
                  status=getattr(error, 'status', None), plaid_request_id=plaid_request,
                  message=message, ms=round((time.perf_counter() - started) * 1000))
        raise
    except Exception as error:
        log_event('api', 'plaid_error', 'ERROR', error=error, call=name,
                  ms=round((time.perf_counter() - started) * 1000))
        raise
    log_event('api', 'plaid_call', 'INFO', call=name, ms=round((time.perf_counter() - started) * 1000))
    return result


def _fetch_holdings(access_token):
    """Investment accounts, holdings and securities of one bank as plain dicts (the shape
    investment_sync.save_holdings expects). Raises investment_sync.FetchError when Plaid says no."""
    try:
        response = _call('investments_holdings_get', plaid_client.investments_holdings_get,
                         InvestmentsHoldingsGetRequest(access_token=access_token)).to_dict()
    except plaid.ApiException as error:
        code, _kind, message, _request = _error_details(error)
        friendly = {
            'ITEM_LOGIN_REQUIRED': 'The bank needs you to log in again.',
            'PRODUCTS_NOT_SUPPORTED': 'This bank does not offer investments through Plaid.',
            'PRODUCT_NOT_READY': 'Plaid is still preparing your investments. Try again in a minute.',
            'ADDITIONAL_CONSENT_REQUIRED': 'Connect this bank again and agree to share investments.',
        }.get(code)
        raise investment_sync.FetchError(code, message, friendly)
    return {
        'accounts': response.get('accounts') or [],
        'holdings': response.get('holdings') or [],
        'securities': response.get('securities') or [],
    }


def _refresh_investments(user_id):
    """Pull + save investments for a person. Returns the totals (see investment_sync.refresh_user)."""
    with db() as conn:
        totals = investment_sync.refresh_user(conn, user_id, _fetch_holdings)
    for problem in totals['errors']:
        log_event('api', 'investments_bank_failed', 'WARNING', institution=problem['institution'],
                  code=problem['code'], message=problem['detail'])
    log_event('api', 'investments_refreshed', 'INFO', banks=totals['items'], accounts=totals['accounts'],
              holdings=totals['holdings'], errors=len(totals['errors']))
    return totals


def _fetch_page(access_token, cursor):
    """One page of /transactions/sync as plain dicts (the shape plaid_sync.sync_item expects)."""
    arguments = {
        'access_token': access_token,
        'count': 500,
        'options': TransactionsSyncRequestOptions(include_personal_finance_category=True),
    }
    if cursor:
        arguments['cursor'] = cursor

    response = _call('transactions_sync', plaid_client.transactions_sync,
                     TransactionsSyncRequest(**arguments)).to_dict()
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
        item = _call('item_get', plaid_client.item_get,
                     ItemGetRequest(access_token=access_token)).to_dict()['item']
        institution_id = item.get('institution_id')
        if not institution_id:
            return None
        institution = _call('institutions_get_by_id', plaid_client.institutions_get_by_id,
                            InstitutionsGetByIdRequest(
                                institution_id=institution_id,
                                country_codes=[CountryCode('US')],
                            )).to_dict()['institution']
        return institution.get('name')
    except Exception:                      # already logged by _call
        return None


# =============================================================================
# Endpoints
# =============================================================================
@plaid_bp.route('/link-token', methods=['POST'])
@login_required
def create_link_token():
    data = json_body()
    investments_only = data.get('product') == 'investments'

    def make_request(with_optional_investments):
        arguments = {
            'products': [Products('investments' if investments_only else 'transactions')],
            'client_name': 'Cache Money',
            'country_codes': [CountryCode('US')],
            'language': 'en',
            'user': LinkTokenCreateRequestUser(
                client_user_id=str(g.user['user_id'])   # Plaid's id for this person = ours
            ),
        }
        if with_optional_investments:
            # Asks the bank to share investments too, if it has them. Banks without
            # investments still link normally.
            arguments['additional_consented_products'] = [Products('investments')]
        return LinkTokenCreateRequest(**arguments)

    try:
        try:
            response = _call('link_token_create', plaid_client.link_token_create,
                             make_request(not investments_only))
        except plaid.ApiException:
            if investments_only:
                raise
            # Plaid account without investments enabled: link the bank the old way.
            response = _call('link_token_create', plaid_client.link_token_create, make_request(False))
        return jsonify({'link_token': response['link_token']})
    except Exception:                          # details are in the developer log
        return jsonify({'error': 'Unable to create Plaid link token'}), 500


@plaid_bp.route('/exchange-token', methods=['POST'])
@login_required
def exchange_token():
    data = json_body()
    if not data.get('public_token'):
        return jsonify({
            'error': 'Public token is required'
        }), 400

    try:
        exchange_response = _call('item_public_token_exchange', plaid_client.item_public_token_exchange,
                                  ItemPublicTokenExchangeRequest(public_token=data['public_token']))
        access_token = exchange_response['access_token']
        item_id = exchange_response['item_id']

        accounts_response = _call('accounts_get', plaid_client.accounts_get,
                                  AccountsGetRequest(access_token=access_token)).to_dict()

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
    except Exception:                          # details are in the developer log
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
    if data.get('product') != 'investments':        # an investments-only link has no transactions
        try:
            with db() as conn:
                sync = plaid_sync.sync_user(conn, g.user['user_id'], _fetch_page)
        except Exception as error:
            log_event('api', 'plaid_first_sync_failed', 'ERROR', error=error)
            sync_error = 'Bank connected, but the first update of your expenses failed. Try Refresh.'
        if sync and sync['errors']:          # the bank itself could not be read right now
            sync_error = 'Bank connected, but the first update of your expenses failed. Try Refresh.'

    # Quietly pull investments too (a bank without any is normal and not an error).
    investments = None
    try:
        investments = _refresh_investments(g.user['user_id'])
    except Exception as error:
        log_event('api', 'investments_first_pull_failed', 'ERROR', error=error)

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
    if investments is not None:
        response['investments'] = {key: investments[key] for key in ('accounts', 'holdings')}
    return jsonify(response)


@plaid_bp.route('/sync', methods=['POST'])
@login_required
def sync_transactions():
    try:
        with db() as conn:
            totals = plaid_sync.sync_user(conn, g.user['user_id'], _fetch_page)
    except Exception as error:
        log_event('api', 'plaid_sync_crashed', 'ERROR', error=error)
        return jsonify({'error': 'Unable to update expenses from your bank'}), 500
    return jsonify(totals)


@plaid_bp.route('/investments/refresh', methods=['POST'])
@login_required
def refresh_investments():
    try:
        totals = _refresh_investments(g.user['user_id'])
    except Exception as error:
        log_event('api', 'investments_refresh_crashed', 'ERROR', error=error)
        return jsonify({'error': 'Unable to update investments from Plaid'}), 500
    for problem in totals['errors']:
        problem.pop('detail', None)         # developer detail is logged, not sent to the browser
    return jsonify(totals)


@plaid_bp.route('/connection', methods=['DELETE'])
@login_required
def disconnect_plaid():
    """Unhook Plaid for the signed-in person (see the module docstring)."""
    user_id = g.user['user_id']
    with db() as conn:
        items = conn.execute(
            'SELECT item_id, access_token, institution_name FROM plaid_items WHERE user_id = ?',
            (user_id,),
        ).fetchall()

    # Tell Plaid to forget the bank too. Best effort: if it fails (offline, already removed)
    # we still clear our own data, and the reason is in the developer log.
    for item in items:
        try:
            _call('item_remove', plaid_client.item_remove,
                  ItemRemoveRequest(access_token=plaid_sync.read_access_token(item)))
        except Exception:                      # already logged by _call
            pass

    with db() as conn:
        # imported expenses first (also covers any not tied to a card), then the banks:
        # deleting a bank also deletes its cards/accounts and its investment accounts + holdings.
        expenses = conn.execute(
            "DELETE FROM expenses WHERE user_id = ? AND source = 'plaid'", (user_id,)
        ).rowcount
        accounts = conn.execute(
            "SELECT COUNT(*) FROM tracked_accounts WHERE user_id = ? AND source = 'plaid'", (user_id,)
        ).fetchone()[0]
        investments = conn.execute(
            'SELECT COUNT(*) FROM investment_accounts WHERE user_id = ?', (user_id,)
        ).fetchone()[0]
        conn.execute('DELETE FROM plaid_items WHERE user_id = ?', (user_id,))
    log_event('api', 'plaid_disconnected', 'INFO', banks=len(items), accounts=accounts,
              expenses=expenses, investments=investments)
    return jsonify({'banks': len(items), 'accounts': accounts, 'expenses': expenses,
                    'investments': investments})
