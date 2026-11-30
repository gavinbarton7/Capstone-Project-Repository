# Cache Money Backend

A Flask + SQLite backend that works **two ways from the same files**:

| Mode | What you get | How |
|---|---|---|
| **Backend only** | The plain HTML pages in `templates/` (sign up, login, dashboard, profile, settings, ...) plus the JSON API. No React needed. | `python app.py`, then open http://127.0.0.1:8000 |
| **With the React frontend** | The JSON API only. The Vite dev server forwards every `/api/...` request to port 8000. | `python backend/app.py` in the repo, plus `npm run dev` in `frontend` |

Nothing has to be switched by hand. The HTML pages are served only when a `templates/` folder exists next to `app.py` (or `SERVE_HTML_PAGES=1`), and Plaid is loaded only when `plaid_routes.py` and its packages are there.

## What each file does

| File | Job |
|---|---|
| `app.py` | Starts the server. Creates the app, plugs in all the other files, makes errors JSON. Start here. |
| `db_connection.py` | Finds or creates the SQLite database. Gives every file `with db() as conn:`. Adds any missing profile columns to an older database. |
| `validation.py` | The rules for names, email, password, phone, ZIP, birthday. Change a rule here once and it applies everywhere. |
| `auth.py` | Sign up, log in, log out, "who am I?", and `@login_required`. Used by both the JSON API and the HTML pages, so there is one sign-in system. |
| `profile_routes.py` | Profile details, address, **changing the email**, password, delete account. |
| `settings_routes.py` | Language, date format, week start. Also the `format_date` helper for showing dates. |
| `budget_routes.py` | Budget plans. |
| `accounts_routes.py` | The credit cards / accounts a person tracks (max 5). Used by the Expenses and Profile pages. |
| `expense_routes.py` | Expenses: from the bank (Plaid) and added by hand (cash). |
| `investment_routes.py` | The Investments page: top 5 ETFs and top 5 mutual funds. |
| `market_data.py` | Which funds count as "top", and the once-a-day price lookup with its built-in fallback. No Flask in it. |
| `pages.py` | The HTML pages. The only file that serves web pages, and it can be turned off. |
| `plaid_routes.py` | Bank connection through Plaid (Sandbox): link a bank, then pull its transactions in as expenses. Optional: needs `plaid-python` + keys, otherwise left out automatically. |
| `plaid_sync.py` | Saves what Plaid returns (accounts and transactions) and holds the rules for what counts as an expense. No Plaid library in it, so it is fully testable. |
| `schema.sql` | The database tables. |
| `templates/` | The plain HTML pages. |
| `test_backend.py`, `test_money_features.py` | Automatic tests (157 of them). They can sit next to `app.py` or in a `tests/` folder. |

Every `.py` file starts with a comment block explaining what it does, and each function has a short description.

## Run it

**Backend only** (in the `Back_end` folder, one command at a time):
```
python -m venv venv
venv\Scripts\activate
pip install flask
python app.py
```
Open http://127.0.0.1:8000. The terminal prints which database, pages and Plaid mode is in use. Edits to anything in `templates/` show up on refresh. Python edits restart the server by themselves.

To also use **Connect bank with Plaid**: `pip install plaid-python python-dotenv`, then make a file called `.env` next to `app.py` with `PLAID_CLIENT_ID=...` and `PLAID_SECRET=...` (your Plaid Sandbox keys; never commit this file) and restart. Without them the terminal says `Plaid: off` and everything else still works. (`pip install -r requirements.txt` installs everything at once.)

**With the React frontend** (repo root, two terminals):
```
pip install -r backend/requirements.txt
python backend/app.py                 # API on http://localhost:8000
cd frontend && npm install && npm run dev
```

**Settings** (environment variables, all optional; on Windows: `set NAME=value` before `python app.py`):

| Variable | Meaning |
|---|---|
| `PORT` | Port to listen on. Default `8000` (the frontend's `vite.config.js` expects 8000). |
| `FLASK_DEBUG` | `0` turns off the auto-restart / debug mode. Default is on. |
| `SERVE_HTML_PAGES` | `0` = API only, `1` = force the pages on. Default: on if `templates/` exists. |
| `CACHE_MONEY_DB` | Use a different database file. |
| `COOKIE_SECURE` | `1` marks the sign-in cookie HTTPS-only (use when deployed). |
| `PLAID_CLIENT_ID`, `PLAID_SECRET` | Plaid keys (repo only), usually in a `.env` file. |

No `SECRET_KEY` is needed any more: sign-in uses a random token stored in the database, not a signed cookie.

## Where the database is

- **Team repo** (`backend/` next to `database/`): `database/cache_money.db`, built from `database/schema.sql`.
- **Stand-alone folder**: `cache_money.db` in the same folder as `app.py`, built from the `schema.sql` next to it. If the file does not exist it is created on start.
- On every start the app runs `schema.sql` (only creates what is missing, existing data is untouched) and adds any missing profile columns. Keep **one** copy of `schema.sql` per project: in the repo it is `database/schema.sql`.
- The profile fields live on `users` (`phone`, `birthday`, `street_address`, `city`, `state`, `zip_code`, all optional). Settings live in `user_settings` (`user_id`, `language`, `date_format`, `week_start`), one row per user, created the first time they change a setting.
- Dates are always stored as `YYYY-MM-DD`. Money is stored as whole cents.
- **Added for expenses and investments** (see "Database changes" near the end): table `tracked_accounts`, table `fund_quotes`, and new columns on `expenses` and `plaid_items`. An older database gets them automatically on start.

## How requests and responses work

- **JSON API**: send `Content-Type: application/json`. Successful answers wrap the data under a name: `{ "user": {...} }`, `{ "settings": {...} }`, `{ "budget": {...} }`, `{ "ok": true }`.
- **Errors** are always `{ "error": "message" }` with a status code: `400` bad input, `401` not signed in / wrong login, `403` wrong password, `404` not found, `405` wrong method, `409` email already used.
- **Signed in** means a `session_token` cookie (HttpOnly). Only a hash of it is stored, in the `sessions` table. It lasts 12 hours, or 30 days with "keep me signed in" (`remember_me`). Signing in on an HTML page or through `/api/auth/login` gives the same cookie, so both work together.
- **Needs sign-in** endpoints answer `401 {"error": "Not signed in."}` when nobody is signed in. HTML pages redirect to `/login` instead.
- **Names**: either style works for these keys: `first_name` / `firstName`, `last_name` / `lastName`, `street_address` / `street`, `zip_code` / `zip`, `date_format` / `dateFormat`, `week_start` / `weekStartsOn`, `remember_me` / `rememberMe`.
- **Every HTML page** can use: `{{ user.first_name }}`, `{{ user.last_name }}`, `{{ user.email }}`, `{{ user.phone }}`, `{{ user.birthday }}`, `{{ user.street_address }}`, `{{ user.city }}`, `{{ user.state }}`, `{{ user.zip_code }}`, `{{ user.created_at }}` (empty on the login and sign up pages); `{{ settings.language }}`, `{{ settings.date_format }}`, `{{ settings.week_start }}`, `{{ settings.options }}`; and the filter `{{ some_date | fmt_date }}` to show a date in the user's chosen format.

## HTML pages (`pages.py`, only when pages are on)

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/` | No | Sign up page. Signed in already: redirects to `/dashboard`. |
| GET | `/signup` | No | Sign up page. |
| POST | `/signup` | No | Form: `first_name`, `last_name`, `email`, `password`. Creates the account (password hashed), then redirects to `/login?created=1`. The user is **not** signed in yet. On a problem (bad email, short password, missing name, email taken) the page is shown again with `error` and `form` (what they typed, no password) and status `400` (`409` for a taken email). Sending JSON instead works like `POST /api/auth/register`. |
| GET | `/login` | No | Login page. With `?created=1` the template gets `message` ("Account created! Please log in."). Signed in already: redirects to `/dashboard`. |
| POST | `/login` | No | Form: `email`, `password`, optional `remember_me` checkbox. Success: sets the cookie and redirects to `/dashboard`. Wrong email **or** password: the page is shown again with `error` = "Incorrect email or password." and `form.email`, status `401` (same message for both on purpose). Sending JSON works like `POST /api/auth/login`. |
| GET or POST | `/logout` | No | Ends the session, redirects to `/`. |
| GET | `/dashboard` | Yes | `dashboard.html`: greeting with the user's name, budgets. |
| GET | `/budget` | Yes | `budget.html` |
| GET | `/profile` | Yes | `profile.html`: name, email, phone, birthday, address (saves through `PUT /api/profile`) and a **Cards & accounts** section (the same panel as on the Expenses page). |
| GET | `/setting` | Yes | `setting.html`: language, date format, week start (each dropdown saves by itself), **Account email** box, log out. |
| GET | `/expenses` | Yes | `expenses.html`: the expense list with a filter by card/account and totals, the **Cards & accounts** panel (with a prompt to add a card when there is none), **Add cash expense** (title, amount, optional description), **Connect bank with Plaid** and **Refresh from bank**. |
| GET | `/investments` | Yes | `investments.html`: the top 5 ETFs and top 5 mutual funds. |

Template and field names are the constants at the top of `pages.py`, so renaming a page or an input is a one-line change.

## Auth API (`auth.py`)

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| POST | `/api/auth/register` | No | Body: `first_name`, `last_name`, `email`, `password`. Creates the account. Returns `201 { user: { user_id, email, first_name, last_name } }`. Does **not** sign in. `400` missing name / bad email / password under 8 characters, `409` email taken. |
| POST | `/api/auth/login` | No | Body: `email`, `password`, optional `remember_me`. Sets the cookie, returns `{ user }`. `401 "Incorrect email or password."` |
| POST | `/api/auth/logout` | No | Deletes the session and the cookie. Returns `{ ok: true }`. |
| GET | `/api/auth/me` | Yes | `{ user: { user_id, email, first_name, last_name, created_at, phone, birthday, street_address, city, state, zip_code } }`. Profile fields are `null` until filled in. |

Rules: first and last name required (max 50 characters), valid email (saved in lowercase), password at least 8 characters. Passwords are stored only as a salted hash.

## Profile API (`profile_routes.py`)

| Field | Rule |
|---|---|
| `first_name`, `last_name` | Required, max 50 characters. |
| `email` | Required, valid email, not used by someone else. Saved lowercase. |
| `phone` | Optional. **Numbers only, 10 digits.** Brackets, spaces, dots and dashes are dropped: `(555) 123-4567` is saved as `5555551234`. |
| `birthday` | Optional. A real date as `YYYY-MM-DD` (what a date picker sends). Not in the future, not before 1900. |
| `street_address` | Optional, max 100. Letters, numbers, spaces and `. , # ' / -`. |
| `city`, `state` | Optional, max 50. Same characters. |
| `zip_code` | Optional. **Numbers only, 5 digits.** Saved as text so `02134` keeps its 0. |

Optional fields: send `""` or `null` to clear the saved value.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/profile` | Yes | `{ user }` with all fields above, plus `created_at_display` and `birthday_display` (dates in the user's chosen format), and the form-style names `firstName`, `lastName`, `street`, `zip`. |
| PUT or PATCH | `/api/profile` | Yes | Updates any of the fields. Send only what changed. Nothing is saved unless every field sent is valid. Returns `{ user }`. `400` with a message for an invalid value or nothing sent, `409` if the email belongs to someone else. |
| POST or PUT | `/api/profile/password` | Yes | Body: `password` (current) and `new_password`. `400` if the new one is under 8 characters, `403` if the current one is wrong. Signs out every **other** device. Returns `{ ok: true }`. |
| DELETE | `/api/profile` | Yes | Body: `{ "password": "..." }`. `403` if wrong. Deletes the account and everything it owns (sessions, settings, budgets, expenses, bank items), signs out, returns `{ ok: true }`. |

**Changing the email**: `PUT /api/profile` with `{ "email": "new@example.com" }`. It is written to the database straight away (lowercase), the user stays signed in, and from then on they log in with the new email and the old one stops working. Both the Profile page (Email field) and the Settings page (Account email box) use this.

## Settings API (`settings_routes.py`)

| Setting | Allowed values | Default | Effect today |
|---|---|---|---|
| `language` | `en-US` (English (US)), `es` (Spanish), `fr` (French) | `en-US` | **Saved only.** Spanish and French can be chosen, nothing changes yet. |
| `date_format` | `MM/DD/YYYY`, `DD/MM/YYYY`, `YYYY-MM-DD` | `MM/DD/YYYY` | **Works now** (see below). |
| `week_start` | `sunday` ... `saturday` (7 options) | `sunday` | **Saved only.** Nothing changes yet. |

Values may be written the way the React form writes them: `"English (US)"` or `en-US`, `"Monday"` or `monday`.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/settings` | Yes | `{ settings: { language, language_label, date_format, week_start, week_start_label }, options: { languages, date_formats, week_starts } }`. Each option is `{ value, label }`, so dropdowns can be built from it. |
| PUT or PATCH | `/api/settings` | Yes | Change one or more, e.g. `{ "date_format": "DD/MM/YYYY" }`. Returns the same shape as GET. `400` for a value that is not allowed, or nothing sent. |

**Date format.** Dates are stored as `YYYY-MM-DD`; the setting only changes how they are *shown*. HTML pages use `{{ date | fmt_date }}`. The API sends ready-made `created_at_display` and `birthday_display`. Any new endpoint that sends dates for display should do the same:
```python
from settings_routes import format_date, get_settings
with db() as conn:
    fmt = get_settings(conn, g.user["user_id"])["date_format"]
display = format_date(row["expense_date"], fmt)
```
To offer another format or language, add it to `DATE_FORMATS` / `LANGUAGES` at the top of `settings_routes.py`.

## Budget API (`budget_routes.py`)

A budget is `{ "id": 1, "items": [ { "title": "Rent", "amount": 1200.5 } ] }`. Amounts are dollars in the API and cents in the database. Each `title` becomes a row in `categories` (created if new, matched ignoring capitalization) and each amount a row in `budget_allocations`. The database needs a title and an amount above 0, so other rows are skipped, and the same title twice is added together. Users only see and change their own budgets.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/budgets` | Yes | `{ budgets: [...] }`, oldest first. |
| POST | `/api/budgets` | Yes | Body: `{ "items": [ { "title": "...", "amount": 100 } ] }`. Returns `201 { budget }`. `400` if no valid item. |
| PUT | `/api/budgets/<id>` | Yes | Replaces all items. Returns `{ budget }`. `400` if no valid item, `404` if it is not yours. |
| DELETE | `/api/budgets/<id>` | Yes | Deletes the budget and its items. `{ ok: true }` or `404`. |

## Cards & accounts API (`accounts_routes.py`)

The credit cards and accounts a person tracks. They appear on the Expenses page and on the Profile page (same list, same API). A person can track at most **5** in total; typed-in and Plaid-linked accounts count together. The database enforces the limit too (a trigger).

An account is `{ id, name, kind, kind_label, last4, balance, source, institution_name }`:

| Field | Meaning |
|---|---|
| `kind` | `credit_card`, `checking` or `savings` (`kind_label` is the readable version). |
| `last4` | The last four digits, or `null`. **Never the full number.** |
| `balance` | Dollars, or `null` if not entered. For a credit card it is the amount owed. |
| `source` | `manual` (typed in) or `plaid` (linked through a bank). |
| `institution_name` | The bank's name for Plaid accounts, otherwise `null`. |

**This app does not store card numbers, expiry dates or CVV codes.** A `last4` longer than four digits is rejected on purpose ("Never enter your full card number"). Nothing here is PCI-compliant storage, and it should not become one.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/accounts` | Yes | `{ accounts, limit: 5, remaining, plaid_available }`. `remaining` is how many more can be added. `plaid_available` is true when the Plaid routes are loaded and the keys are set (use it to show or hide **Connect bank**). An empty `accounts` list is the signal to invite the person to add a card. |
| POST | `/api/accounts` | Yes | Add by hand. Body: `name` (required, max 60), `kind` (default `credit_card`; `type` also works), `last4` (optional, 4 digits), `balance` (optional dollars, `amount` also works). Returns `201 { account }`. `400` for a bad value, `409` when 5 are already tracked. |
| PUT or PATCH | `/api/accounts/<id>` | Yes | Change one. Typed-in accounts: `name`, `kind`, `last4`, `balance` (blank clears `last4`/`balance`). Connected (Plaid) accounts: only `name`; their details come from the bank. `404` if it is not yours. |
| DELETE | `/api/accounts/<id>` | Yes | Removes the account **and the expenses saved under it**. Cash expenses are not affected. Returns `{ ok, removed_expenses }`. If it was the last account of a linked bank, the bank link is forgotten too. |

## Expenses API (`expense_routes.py`)

What a person spent: transactions from their linked bank/cards (`source: "plaid"`) and expenses they add by hand, e.g. paid in cash (`source: "manual"`).

An expense is `{ id, title, description, amount, date, date_display, category, account_id, account_name, source }`. `amount` is dollars and always above 0. `date` is stored as `YYYY-MM-DD`; `date_display` is the same date in the person's chosen date format (Settings). `account_id` is `null` for cash, and then `account_name` is `"Cash / other"`; otherwise it reads like `"Chase Sapphire ...1234"`.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/expenses` | Yes | `{ expenses, total, count, by_account, has_accounts }`, newest first. `total` and `by_account` (`[{ account_id, name, total }]`) cover **all** matches, not only the current page. `has_accounts` is false when the person has no card/account yet. Optional filters in the URL: `account_id=<id>` or `account_id=none` (cash), `from=YYYY-MM-DD`, `to=YYYY-MM-DD`, `limit` (default 100, max 500), `offset`. |
| POST | `/api/expenses` | Yes | Add one by hand. Body: `title` (required, max 100), `amount` (required, above 0, at most 2 decimals; `25`, `"25.50"` and `"$25.50"` all work), `description` (optional, max 500). Also accepted but optional: `date` (default today, not in the future), `account_id` (one of your own), `category` (default `Other`). Returns `201 { expense }`. |
| DELETE | `/api/expenses/<id>` | Yes | Deletes an expense **added by hand**. Bank transactions return `400` ("They come from your bank"). `404` if it is not yours. |

## Plaid API (`plaid_routes.py`, `plaid_sync.py`)

Needs `pip install plaid-python python-dotenv` and `PLAID_CLIENT_ID` / `PLAID_SECRET` (environment or a `.env` file). It runs against Plaid's **Sandbox**. Without the packages the file is skipped and everything else still works.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| POST | `/api/plaid/link-token` | Yes | Starts Plaid Link. Returns `{ link_token }`. |
| POST | `/api/plaid/exchange-token` | Yes | Body `{ public_token, institution_name? }`. Saves the bank, adds its accounts (up to the limit of 5) and does a first sync. Returns `{ item_id, accounts, added_accounts, skipped_accounts, sync, sync_error? }`. Each account keeps the keys the React Bank page already reads (`account_id`, `name`, `mask`, `subtype`, `current_balance`...) and gains `id` (our id) and `status`: `added`, `exists`, `skipped_limit` (already tracking 5) or `skipped_type` (a loan/investment account is not tracked). |
| POST | `/api/plaid/sync` | Yes | Fetches what is new for every connected bank. Returns `{ added, modified, removed, skipped, items, errors }`. Wire it to a **Refresh from bank** button. |

**The flow.** (1) The page asks `/link-token` and opens Plaid Link. (2) The person logs in to a bank (Sandbox: `user_good` / `pass_good`). (3) Link gives the page a `public_token`, which is posted to `/exchange-token`. (4) The backend swaps it for an access token, saves the accounts and fetches the transactions. (5) Later, `/sync` fetches only what is new, using a bookmark (cursor) kept per bank.

**What becomes an expense.** Plaid shows money going out as a positive amount. Only that is kept. Skipped: money coming in (refunds, paychecks), transfers between accounts, **credit card payments** (they would count twice, once as the purchases and once as the payment), amounts not in US dollars, and accounts the person is not tracking. Each Plaid transaction is stored once, so syncing twice never duplicates. Changed and removed transactions are applied too.

**Good to know**
- Plaid cannot call a laptop (webhooks), so new transactions only arrive when `/sync` runs. Right after linking, Plaid may need a few seconds to prepare history, so the first sync can be empty: press Refresh.
- The Sandbox bank has 9 accounts; 5 are trackable (checking, savings, CD, money market, credit card). If the person already tracks some, the extra ones are reported as `skipped_limit`.
- A failed sync changes nothing (the bookmark is not moved), so the next try picks up exactly where it was.

## Investments API (`investment_routes.py`, `market_data.py`)

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/investments/top-funds` | Yes | `{ etfs, mutual_funds, ranked_by, list_reviewed, source, message, updated }`. `etfs` and `mutual_funds` each hold 5 funds: `{ rank, ticker, name, price, change_percent, quote_date, quote_date_display, source }`. `price` and `change_percent` are `null` when unknown (`change_percent` 0.41 means +0.41%). Show `message` under the table. |

**Which funds.** A fixed list in `market_data.py` (`TOP_FUNDS`): the 5 largest US-listed ETFs (VOO, IVV, SPY, VTI, QQQ) and the 5 largest mutual funds (VTSAX, VFIAX, FXAIX, VTIAX, VBTLX), ranked by assets under management. These rankings change slowly, so the list is reviewed by hand (`LIST_REVIEWED`), not fetched. To rank by something else, e.g. today's biggest gainers, replace that list.

**Prices update daily.** The first time anyone opens the page each day, the backend looks up all 10 prices (in parallel, giving up after 8 seconds) and saves them in `fund_quotes`; everyone else that day reads the saved copy. There is no background job. `source` says what each price is: `live` (fetched today), `cached` (an earlier day), `snapshot` (built-in numbers) or `unavailable`; the top-level `source` is the overall state.

**When the price lookup fails** (offline, blocked, service changed) the page still works: it shows the last saved prices, or the built-in snapshot, and `message` says which. A failed lookup is not retried for 30 minutes.

**The price service** is Yahoo Finance's public chart endpoint: no API key, covers ETFs and mutual funds, but it is **unofficial** and meant for personal/school use. It can change or block requests at any time. Replace `fetch_quote()` in `market_data.py` to use another source; it only has to return `{ price, change_percent, quote_date }`.

**The built-in snapshot** has prices for the five mutual funds (read on 2026-11-28). The ETFs have none, so they show "-" until a live lookup succeeds.

## Utility

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | `{ status: "ok" }`. Use it to check the server is running. |

## What changed in this update (expenses and investments)

- New: cards/accounts API, expenses API, Plaid saving + syncing, Investments page and API (sections above).
- `plaid_routes.py` is now part of this folder and was extended: its routes **require sign-in**, use the real user id (it used one fixed id), and **save** the bank and accounts instead of returning them and forgetting them. The response of `/api/plaid/exchange-token` keeps its old keys, so the React Bank page keeps working.
- Cards and accounts live in a **new table** (`tracked_accounts`) and not in `bank_accounts`: that table requires Plaid ids, so it cannot hold a card typed in by hand. If the Bank accounts page later needs these accounts, it can read `tracked_accounts` (with `source = 'plaid'`).
- The Expenses page, a new Investments page and the Profile page's Cards section were added to `templates/`. Every page's navigation gained an Investments link.
- `test_backend.py` now finds `templates/` when it sits next to `app.py` (it assumed a `tests/` folder, which silently skipped the page tests).

## Database changes (`schema.sql`, `db_connection.py`)

| Change | Details |
|---|---|
| New table `tracked_accounts` | `tracked_account_id`, `user_id`, `name`, `kind` (`credit_card`/`checking`/`savings`), `last4`, `balance_cents` (NULL = not entered), `source` (`manual`/`plaid`), `item_id` + `plaid_account_id` (Plaid accounts only), `created_at`. A trigger stops a user from having more than 5. |
| New table `fund_quotes` | `ticker`, `price_cents`, `change_percent`, `quote_date`, `refreshed_at`: the saved daily prices for the Investments page. |
| `expenses` gains | `title`, `tracked_account_id` (which card; NULL = cash; deleted together with the account), `plaid_transaction_id` (unique; stops duplicates). |
| `plaid_items` gains | `sync_cursor`: Plaid's "what is new since last time" bookmark. |

A fresh database gets all of it from `schema.sql`. An older `cache_money.db` gets the new columns and indexes from `init_db()` when the backend starts (existing data is kept; tested on a copy of the team's database). `schema.sql` itself is safe to run on an older database. Running only `database/db.py` creates the new tables but not the new columns on old tables: start the backend once to add them. The change shows up in git if `database/cache_money.db` is committed.

## Using this from the React frontend

The Expenses page already has **Connect to Plaid** and **Manually Add Expense** buttons, but it shows sample data. All calls are `fetch('/api/...')` with `credentials: 'include'` (the Vite proxy sends them to this backend).

| React needs | Call | Use |
|---|---|---|
| Transaction rows (`name, category, account, date, amount`) | `GET /api/expenses` | `title`, `category`, `account_name`, `date_display`, `amount`; list is `data.expenses`; `data.total` for the total |
| Manually Add Expense (title, amount, optional description) | `POST /api/expenses` `{ title, amount, description }` | show `data.error` on a 400; add `data.expense` to the list |
| Delete a cash expense | `DELETE /api/expenses/<id>` | only when `source === "manual"` |
| Account cards, "no card yet" prompt, the Profile section | `GET /api/accounts` | `data.accounts`; empty list = show the add-card form; `data.remaining` = slots left |
| Add a card | `POST /api/accounts` `{ name, kind, last4, balance }` | `kind`: `credit_card` / `checking` / `savings`; show `data.error` (including the 5-account limit) |
| Remove a card | `DELETE /api/accounts/<id>` | confirm first: its expenses go too |
| Connect to Plaid | `POST /api/plaid/link-token` then `POST /api/plaid/exchange-token` | in `onSuccess(publicToken, metadata)` send `{ public_token: publicToken, institution_name: metadata.institution?.name }`; show `added_accounts` / `skipped_accounts`; then reload accounts and expenses. Show the button only when `plaid_available` is true |
| Refresh from bank | `POST /api/plaid/sync` | then reload expenses |
| Investments page | `GET /api/investments/top-funds` | `data.etfs`, `data.mutual_funds`, `data.message` |

`templates/expenses.html`, `templates/_accounts_panel.html` and `templates/investments.html` are working examples of every one of these calls in plain JavaScript.

## Limits and decisions to know about

- **Plaid access tokens are stored as plain text** in `plaid_items.access_token`, although the schema says "store encrypted". That is acceptable for Sandbox only. Before real bank data is used, encrypt them in the two functions `store_access_token` / `read_access_token` in `plaid_sync.py` (the only places that touch the token), and keep the database file out of git.
- **No card numbers are stored**, by design (see Cards & accounts).
- **Only US dollars.** Transactions in other currencies are skipped.
- **Removing the last account of a bank** deletes the saved link to it in our database; it is not removed on Plaid's side (fine in Sandbox; call Plaid's item remove before production).
- **The price service is unofficial** and **the ETF snapshot has no prices** (see Investments).
- The first Investments page view of a day can take a few seconds (up to 8) while prices are fetched.

## What changed from the previous single-file `app.py`

- The code is split into the files above. All the features are kept: sign up, login, profile fields, email change, settings, date format, budgets.
- **One sign-in system.** The old version kept the login in a Flask cookie signed with `SECRET_KEY`. Now both the HTML pages and the JSON API use the database-backed session cookie (the team's `/api/auth/...` system), including "keep me signed in". Anyone signed in before the update will be asked to sign in once.
- **JSON answers are wrapped** (`{ user }`, `{ settings }`, `{ budget }`, `{ budgets }`) instead of flat, to match the team's `/api/auth/...` routes. The HTML pages' scripts were updated to match.
- **Port 8000** by default (was 5000) so the React frontend's proxy finds it.
- Log out links on the budget, dashboard and expenses pages now point to `/logout` (the old `/` and `logout` links did not reliably sign anyone out).
- The login page has a "keep me signed in" checkbox, and the Settings page has an **Account email** box.

## Tests

```
pip install pytest
python -m pytest
```
Each test uses a temporary database, so the real `cache_money.db` is never touched, and **no test uses the network**: the price service and Plaid are replaced by fakes (the Plaid fake answers with the real Plaid library's own response classes). They cover sign up and login (JSON and forms), wrong passwords, remember me, expired sessions, every profile field and its rules, changing the email, password change and delete account, settings, date formats, budgets, the HTML pages, creating a new database, and upgrading an older one. For this update: adding/limiting/removing cards, every expense rule and filter, cash expenses, linking a bank, the 5-account limit, syncing (added, changed, removed, duplicates, refunds, transfers, card payments, failures), and the Investments prices (daily refresh, failure and fallback). `pytest` skips the Plaid tests if `plaid-python` is not installed.

## Adding a new endpoint (recipe)

1. Make `something_routes.py` with `bp = Blueprint("something", __name__, url_prefix="/api/something")`.
2. Under each `@bp.get(...)` / `@bp.post(...)` line put `@login_required` (from `auth`). The signed-in user is `g.user["user_id"]`.
3. Read the body with `json_body()` (from `auth`), check it with the functions in `validation.py`, use `with db() as conn:` and `?` placeholders, and always filter by `g.user["user_id"]`.
4. Answer with `jsonify(name=...)`; errors as `jsonify(error="...")` with a status code.
5. Add two lines to `create_app()` in `app.py`: the import and `app.register_blueprint(bp)`.
