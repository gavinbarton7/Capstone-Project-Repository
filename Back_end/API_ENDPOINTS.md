# Cache Money Backend

A Flask + SQLite backend that works **three ways from the same files**:

| Mode | What you get | How |
|---|---|---|
| **Backend only** | The plain HTML pages in `templates/` (sign up, login, dashboard, profile, settings, ...) plus the JSON API. No React needed. | `python app.py`, then open http://127.0.0.1:8000 |
| **With the React frontend** | The JSON API only. The Vite dev server forwards every `/api/...` request to port 8000. | `python Back_end/app.py` in the repo, plus `npm run dev` in `frontend` |
| **One server (React built)** | The real React site **and** the API from one command and one port. | `cd frontend && npm run build`, then `python Back_end/app.py`, open http://127.0.0.1:8000 |

Nothing has to be switched by hand. If a built React site exists (`../frontend/dist`) it is served; otherwise the HTML pages are served when a `templates/` folder exists next to `app.py` (or `SERVE_HTML_PAGES=1`). Plaid is loaded only when `plaid_routes.py` and its packages are there.

**The team's React pages as they are today need the optional `wip_frontend/` version to save through the backend** (see "Using this from the React frontend"): before it, the Dashboard, Expenses, Bank accounts and Settings pages kept their data in the browser's `localStorage` and never called the backend.

## What each file does

| File | Job |
|---|---|
| `app.py` | Starts the server. Creates the app, plugs in all the other files, makes errors JSON. Start here. |
| `db_connection.py` | Finds or creates the SQLite database. Gives every file `with db() as conn:`. Adds any missing profile columns to an older database. |
| `validation.py` | The rules for names, email, password, phone, ZIP, birthday. Change a rule here once and it applies everywhere. |
| `auth.py` | Sign up, log in, log out, "who am I?", and `@login_required`. Used by both the JSON API and the HTML pages, so there is one sign-in system. |
| `profile_routes.py` | Profile details, address, **changing the email**, password, delete account. |
| `settings_routes.py` | Language, date format, week start, the two notification switches. Also the `format_date` helper for showing dates. Has a commented template for adding a new setting. |
| `budget_routes.py` | The older "list of budgets with free titles" API (`/api/budgets`). Still works. |
| `dashboard_routes.py` | **New.** Everything on the Dashboard in one call (`GET /api/dashboard`) and the monthly budget plan (`/api/budget`: New budget / Save budget). |
| `spa.py` | **New.** Serves the built React site from this same server (optional). |
| `accounts_routes.py` | The credit cards / accounts a person tracks (max 5). Used by the Expenses and Profile pages. |
| `expense_routes.py` | Expenses: from the bank (Plaid) and added by hand (cash). |
| `investment_routes.py` | The Investments page API: the investment accounts (brokerage, 401(k), IRA ...) that Plaid reports. Only displays what was pulled. |
| `investment_sync.py` | Saves what Plaid's investments product returns and shapes it for the page. No Flask or Plaid library in it, so it is fully testable. |
| `dev_logging.py` | **New.** The developer-only logs (`logs/auth.log`, `database.log`, `api.log`). See "Developer logs". |
| `view_logs.py` | **New.** Command-line reader for those logs (`python view_logs.py api --level ERROR`). |
| `conftest.py` | Test setup: sends test logs to a temporary folder. |
| `.gitignore` | Keeps `.env`, `logs/`, the database and `venv/` out of git. |
| `pages.py` | The HTML pages. The only file that serves web pages, and it can be turned off. |
| `plaid_routes.py` | Bank connection through Plaid (Sandbox): link a bank, then pull its transactions in as expenses. Optional: needs `plaid-python` + keys, otherwise left out automatically. |
| `plaid_sync.py` | Saves what Plaid returns (accounts and transactions) and holds the rules for what counts as an expense. No Plaid library in it, so it is fully testable. |
| `schema.sql` | The database tables. |
| `templates/` | The plain HTML pages. |
| `test_backend.py`, `test_money_features.py`, `test_dashboard_features.py`, `test_investments_and_logs.py` | Automatic tests (259 of them). They can sit next to `app.py` or in a `tests/` folder. |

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
pip install -r Back_end/requirements.txt
python Back_end/app.py                 # API on http://localhost:8000
cd frontend && npm install && npm run dev
```

**One server, real React site** (repo root; no `npm run dev` needed):
```
cd frontend && npm install && npm run build && cd ..
python Back_end/app.py                 # open http://127.0.0.1:8000
```
Rebuild (`npm run build`) after changing React code. `SERVE_FRONTEND=0` turns this off even when a build exists, and `FRONTEND_DIST=path` points at a build somewhere else (see `spa.py`).

**Settings** (environment variables, all optional; on Windows: `set NAME=value` before `python app.py`):

| Variable | Meaning |
|---|---|
| `PORT` | Port to listen on. Default `8000` (the frontend's `vite.config.js` expects 8000). |
| `FLASK_DEBUG` | `0` turns off the auto-restart / debug mode. Default is on. |
| `SERVE_HTML_PAGES` | `0` = API only, `1` = force the pages on. Default: on if `templates/` exists. |
| `SERVE_FRONTEND` | `0` = do not serve a built React site even if `frontend/dist` exists. |
| `FRONTEND_DIST` | Folder of the built React site, when it is not `../frontend/dist`. |
| `CACHE_MONEY_DB` | Use a different database file. |
| `COOKIE_SECURE` | `1` marks the sign-in cookie HTTPS-only (use when deployed). |
| `LOG_DIR` / `LOG_LEVEL` / `LOG_TO_CONSOLE` | Developer logs: folder (default `logs/`), level (default `INFO`), `1` = also print to the terminal. See "Developer logs". |
| `PLAID_CLIENT_ID`, `PLAID_SECRET` | Plaid keys (repo only), usually in a `.env` file. |

No `SECRET_KEY` is needed any more: sign-in uses a random token stored in the database, not a signed cookie.

## Where the database is

- **Team repo** (`Back_end/` next to `database/`): `database/cache_money.db`, built from `database/schema.sql`.
- **Stand-alone folder**: `cache_money.db` in the same folder as `app.py`, built from the `schema.sql` next to it. If the file does not exist it is created on start.
- On every start the app runs `schema.sql` (only creates what is missing, existing data is untouched) and adds any missing profile columns. Keep **one** copy of `schema.sql` per project: in the repo it is `database/schema.sql`.
- The profile fields live on `users` (`phone`, `birthday`, `street_address`, `city`, `state`, `zip_code`, all optional). Settings live in `user_settings` (`user_id`, `language`, `date_format`, `week_start`), one row per user, created the first time they change a setting.
- Dates are always stored as `YYYY-MM-DD`. Money is stored as whole cents.
- **Added for expenses and investments** (see "Database changes" near the end): table `tracked_accounts`, tables `investment_accounts` and `investment_holdings`, and new columns on `expenses` and `plaid_items`. An older database gets them automatically on start.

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
| GET | `/dashboard` | Yes | `dashboard.html`: month + year and **New budget** (9 boxes, Cancel / Save budget), total connected bank assets with Bank accounts / Savings / connected count, **Expense budget plans** (monthly spending `$x/$total`, left to spend, a bar per category), **Recent transactions** (5, with View all) and the 6-month **Monthly spending** chart. |
| GET | `/budget` | Yes | `budget.html` (the older free-form budget boxes; no longer in the menu). |
| GET | `/profile` | Yes | `profile.html`: picture (first-name initial until one is chosen) + real name, **Change photo** (JPG/PNG), first/last name, email, phone, birthday, street, city, state, ZIP. **Nothing is saved until Save profile** (it also saves the picture). Plus the **Cards & accounts** panel. |
| GET | `/setting` | Yes | `setting.html` with three tabs: **General** (language, date format, week starts on; each dropdown saves by itself; Account email; log out), **Notifications** (two on/off slides, saved but they send nothing yet) and **Connected bank** (the connected accounts and **Manage accounts**). |
| GET | `/accounts` | Yes | `accounts.html`: **Bank accounts**: the Cards & accounts panel, Connect bank with Plaid, and the total of checking + savings. |
| GET | `/expenses` | Yes | `expenses.html`: the three boxes (Total spent, Total expenses, Top category), **Add Expense** (description, amount, **category (required)**, date; Cancel / Save expense), **Recent expenses** (description, category, date, source Manual/Automated, account, amount, Delete), the account filter and the Cards & accounts panel, Connect bank with Plaid / Refresh from bank. |
| GET | `/investments` | Yes | `investments.html`: every investment account Plaid reports, with its holdings, a total, **Connect investment account** and **Refresh from Plaid** buttons. |

Every signed-in page shares one menu: `templates/_nav.html`. Template and field names are the constants at the top of `pages.py`, so renaming a page or an input is a one-line change.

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
| `photo` | Optional. The picture as a data URL (`data:image/png;base64,...`), **JPG or PNG only**, at most 500,000 characters (about 370 KB). The bytes are checked to really be a PNG/JPEG. `""` or `null` removes it (the initial shows again). |

Optional fields: send `""` or `null` to clear the saved value.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/profile` | Yes | `{ user, profile }`. `user`: all fields above, plus `created_at_display` and `birthday_display` (dates in the user's chosen format), and the form-style names `firstName`, `lastName`, `street`, `zip`. `profile`: the shape the React Profile page reads: `first_name, last_name, email, phone, birthday, street, city, state, zip, photo, member_since` (empty text instead of `null`; `photo` is `null` when there is none). |
| PUT or PATCH | `/api/profile` | Yes | Updates any of the fields. Send only what changed (the React page sends all of them). Nothing is saved unless every field sent is valid. Returns `{ user, profile }`. `400` with a message for an invalid value or nothing sent, `409` if the email belongs to someone else. |
| POST or PUT | `/api/profile/password` | Yes | Body: `password` (current) and `new_password`. `400` if the new one is under 8 characters, `403` if the current one is wrong. Signs out every **other** device. Returns `{ ok: true }`. |
| DELETE | `/api/profile` | Yes | Body: `{ "password": "..." }`. `403` if wrong. Deletes the account and everything it owns (sessions, settings, budgets, expenses, bank items), signs out, returns `{ ok: true }`. |

**Changing the email**: `PUT /api/profile` with `{ "email": "new@example.com" }`. It is written to the database straight away (lowercase), the user stays signed in, and from then on they log in with the new email and the old one stops working. Both the Profile page (Email field) and the Settings page (Account email box) use this.

## Settings API (`settings_routes.py`)

| Setting | Allowed values | Default | Effect today |
|---|---|---|---|
| `language` | `en-US` (English (US)), `en-GB` (English (UK)), `es` (Spanish), `fr` (French) | `en-US` | **Saved only.** Nothing changes yet. |
| `date_format` | `MM/DD/YYYY`, `DD/MM/YYYY`, `YYYY-MM-DD` | `MM/DD/YYYY` | **Works now** (see below). |
| `week_start` | `sunday` ... `saturday` (7 options) | `sunday` | **Saved only.** Nothing changes yet. |
| `email_notifications` | `true` / `false` | `true` | **Saved only.** The Notifications slide. Sends nothing yet. |
| `budget_alerts` | `true` / `false` | `true` | **Saved only.** The Notifications slide. Sends nothing yet. |

Values may be written the way the React form writes them: `"English (US)"` or `en-US`, `"Monday"` or `monday`, `weekStartsOn`, `emailNotifications`, `budgetAlerts`. A switch must be a real `true` / `false` (anything else is `400`).

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/settings` | Yes | `{ settings: { language, language_label, date_format, week_start, week_start_label, week_starts_on, email_notifications, budget_alerts }, options: { languages, date_formats, week_starts } }`. Each option is `{ value, label }`, so dropdowns can be built from it. |
| PUT or PATCH | `/api/settings` | Yes | Change one or more, e.g. `{ "date_format": "DD/MM/YYYY" }`. Returns the same shape as GET. `400` for a value that is not allowed, or nothing sent. |

**Date format.** Dates are stored as `YYYY-MM-DD`; the setting only changes how they are *shown*. HTML pages use `{{ date | fmt_date }}`. The API sends ready-made `created_at_display` and `birthday_display`. Any new endpoint that sends dates for display should do the same:
```python
from settings_routes import format_date, get_settings
with db() as conn:
    fmt = get_settings(conn, g.user["user_id"])["date_format"]
display = format_date(row["expense_date"], fmt)
```
To offer another format or language, add it to `DATE_FORMATS` / `LANGUAGES` at the top of `settings_routes.py`.

**Adding a whole new setting** (a dropdown or a switch): `settings_routes.py` has a commented **NEW SETTING TEMPLATE** with the 4 steps (database column in `schema.sql` + `ADDED_COLUMNS`, default, allowed values, column list), and `templates/setting.html` has a commented block showing the dropdown to copy.

## Dashboard and budget plan API (`dashboard_routes.py`)

The numbers on the Dashboard. Spending is **never typed on the Dashboard**: it is added up from the Expenses page, so adding or deleting an expense moves the bars.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/dashboard` | Yes | Everything the page shows (below), in one call. |
| GET | `/api/budget` | Yes | `{ budget: { exists, id, limits, template, total_budget, left_to_spend, monthly_spent, categories }, category_names }`. `template` is the 9 boxes of **New budget** in order `[{ name, limit }]` (`limit` is 0 when there is no plan); `limits` is the same as `{ name: amount }`. |
| PUT | `/api/budget` | Yes | **Save budget.** Body `{ "limits": { "Groceries": 200, "Dining": 100 } }`. Replaces the plan. A category left out, blank or 0 is not in the plan; all 0 removes the plan. `400` for an unknown category, a negative number, or more than 2 decimals. Returns `{ budget }`. (The older `{ "items": [{ "title", "amount" }] }` style also works.) |
| DELETE | `/api/budget` | Yes | Removes the plan. `{ ok: true }`. |

**New budget / Cancel / Save budget.** *New budget* opens the 9 boxes (fill them from `GET /api/budget`). *Cancel* just closes them: nothing was sent, so nothing changed. *Save budget* sends one `PUT /api/budget`.

`GET /api/dashboard` returns:

| Key | Meaning |
|---|---|
| `month`, `year`, `month_name`, `month_label` | `12`, `2026`, `"December"`, `"December 2026"`: shown next to **New budget**. |
| `first_name` | For the greeting. |
| `budget.exists` | `false` until a plan is saved. The page then shows only monthly spending and left to spend. |
| `budget.monthly_spent` | Everything spent **this month**, all categories. |
| `budget.total_budget` | The plan's amounts added together. |
| `budget.left_to_spend` | `total_budget - monthly_spent`, never below 0. With a plan and no spending it equals the total. |
| `budget.percent_used` | 0 to 100. Shown as `$spent/$total` under Monthly spending. |
| `budget.categories` | `[]` with no plan, otherwise one entry per budgeted category, in the fixed order: `{ name, limit, spent, percent, over_budget }`. `$spent/$limit` plus a bar `percent` wide (stops at 100). |
| `assets.total` | Checking + savings balances (credit cards are money owed, so they are not counted). |
| `assets.bank_balance`, `assets.savings` | Checking only / savings only. |
| `assets.connected_accounts` | How many cards/accounts are connected (Plaid or typed in), cards included. |
| `recent_transactions` | The 5 newest expenses, newest first. Same object as in `/api/expenses` plus `amount_display` (`"-$12.50"`). Show `description` bold, `category` plain, `date_display` and `amount_display` on the right. |
| `monthly_spending` | The last 6 months, oldest first: `[{ month: "Jul", month_number, year, total, current }]`. |
| `spending_change` | `{ previous_month_total, difference, percent }` against last month. |

The plan is the newest saved budget, so it keeps working in the next month until changed (saving in a new month creates that month's plan). It is stored in `budgets` + `budget_allocations` + `categories` (no new table).

## Budget API (`budget_routes.py`, the older free-form version)

A budget is `{ "id": 1, "items": [ { "title": "Rent", "amount": 1200.5 } ] }`. Amounts are dollars in the API and cents in the database. Each `title` becomes a row in `categories` (created if new, matched ignoring capitalization) and each amount a row in `budget_allocations`. The database needs a title and an amount above 0, so other rows are skipped, and the same title twice is added together. Users only see and change their own budgets.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/budgets` | Yes | `{ budgets: [...] }`, oldest first. |
| POST | `/api/budgets` | Yes | Body: `{ "items": [ { "title": "...", "amount": 100 } ] }`. Returns `201 { budget }`. `400` if no valid item. |
| PUT | `/api/budgets/<id>` | Yes | Replaces all items. Returns `{ budget }`. `400` if no valid item, `404` if it is not yours. |
| DELETE | `/api/budgets/<id>` | Yes | Deletes the budget and its items. `{ ok: true }` or `404`. |

## Cards & accounts API (`accounts_routes.py`)

The credit cards and accounts a person tracks. They appear on the Expenses page and on the Profile page (same list, same API). A person can track at most **5** in total; typed-in and Plaid-linked accounts count together. The database enforces the limit too (a trigger).

An account is `{ id, name, kind, kind_label, last4, balance, source, institution_name }`, plus `current_balance`, `subtype` (`checking` / `savings` / `credit card`) and `mask` (= `last4`), the names the React bank pages read:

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

**The nine categories** (exactly these names, see `EXPENSE_CATEGORIES` in `validation.py`): Groceries, Dining, Rent / Mortgage, Utilities, Car, Credit Card, Shopping, Entertainment, Other. Bank (Plaid) transactions are sorted into the same nine automatically (`plaid_sync.py`).

An expense is `{ id, description, title, note, amount, date, date_display, category, account_id, account_name, source, source_label }`. `description` is what people see (`title` is the same text); `note` is an optional extra text or `null`. `source_label` is `"Manual"` or `"Automated"` (bank). `amount` is dollars and always above 0. `date` is stored as `YYYY-MM-DD`; `date_display` is the same date in the person's chosen date format (Settings). `account_id` is `null` for cash, and then `account_name` is `"Cash / other"`; otherwise it reads like `"Chase Sapphire ...1234"`.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/expenses` | Yes | `{ expenses, total, count, summary, by_account, has_accounts }`, newest first. `summary` feeds the three boxes: `{ total_spent, total_expenses, top_categories, top_category }`: with no expenses `0`, `0`, `[]` and `""` (the boxes stay blank); a tie lists **every** tied category (`"Dining, Car"`). `total` and `by_account` (`[{ account_id, name, total }]`) cover **all** matches, not only the current page. `has_accounts` is false when the person has no card/account yet. Optional filters in the URL: `account_id=<id>` or `account_id=none` (cash), `from=YYYY-MM-DD`, `to=YYYY-MM-DD`, `limit` (default 100, max 500), `offset`. |
| POST | `/api/expenses` | Yes | Add one by hand. Body: `description` (required, max 100; `title` also works), `amount` (required, above 0, at most 2 decimals; `25`, `"25.50"` and `"$25.50"` all work), **`category` (required, one of the nine)**, `date` (optional, default today, not in the future). Also optional: `account_id` (one of your own), `note` (max 500). Returns `201 { expense }`. `400` with a message for anything missing or invalid (nothing is saved). |
| DELETE | `/api/expenses/<id>` | Yes | Deletes an expense **added by hand**. Bank transactions return `400` ("They come from your bank"). `404` if it is not yours. |

## Plaid API (`plaid_routes.py`, `plaid_sync.py`)

Needs `pip install plaid-python python-dotenv` and `PLAID_CLIENT_ID` / `PLAID_SECRET` (environment or a `.env` file). It runs against Plaid's **Sandbox**. Without the packages the file is skipped and everything else still works.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| POST | `/api/plaid/link-token` | Yes | Starts Plaid Link. Returns `{ link_token }`. Optional body `{ "product": "investments" }` opens Link for brokerage/retirement logins; without it the normal bank flow is used and investments are requested as an optional extra (if Plaid rejects that, it falls back to a plain bank link). |
| POST | `/api/plaid/exchange-token` | Yes | Body `{ public_token, institution_name?, product? }` (`product: "investments"` skips the transactions pull). Saves the bank, adds its accounts (up to the limit of 5) and does a first sync. Returns `{ item_id, accounts, added_accounts, skipped_accounts, sync, sync_error? }`. Each account keeps the keys the React Bank page already reads (`account_id`, `name`, `mask`, `subtype`, `current_balance`...) and gains `id` (our id) and `status`: `added`, `exists`, `skipped_limit` (already tracking 5) or `skipped_type` (a loan/investment account is not tracked as a card; investment accounts go to the Investments page instead). Also returns `investments: { accounts, holdings }` from a quiet first pull of investments. |
| POST | `/api/plaid/sync` | Yes | Fetches what is new for every connected bank. Returns `{ added, modified, removed, skipped, items, errors }`. Wire it to a **Refresh from bank** button. Banks linked only for investments are skipped. |
| DELETE | `/api/plaid/connection` | Yes | **Disconnect Plaid.** Tells Plaid to forget each linked bank, then deletes the person's linked banks and everything that came from Plaid (its cards/accounts, imported expenses, investment accounts and holdings) so the app looks empty again. Expenses and cards typed in by hand, the budget and the profile are kept. Returns `{ banks, accounts, expenses, investments }`. The Settings page's "Connected bank" tab has a button for it. |
| POST | `/api/plaid/investments/refresh` | Yes | Pulls investment accounts and holdings for every connected bank. Returns `{ items, accounts, holdings, errors: [{ institution, code, message }], no_investments: [bank names] }`. A bank with no investments is listed in `no_investments`, not `errors`. |

**The flow.** (1) The page asks `/link-token` and opens Plaid Link. (2) The person logs in to a bank (Sandbox: `user_good` / `pass_good`). (3) Link gives the page a `public_token`, which is posted to `/exchange-token`. (4) The backend swaps it for an access token, saves the accounts and fetches the transactions. (5) Later, `/sync` fetches only what is new, using a bookmark (cursor) kept per bank.

**What becomes an expense.** Plaid shows money going out as a positive amount. Only that is kept. Skipped: money coming in (refunds, paychecks), transfers between accounts, **credit card payments** (they would count twice, once as the purchases and once as the payment), amounts not in US dollars, and accounts the person is not tracking. Each Plaid transaction is stored once, so syncing twice never duplicates. Changed and removed transactions are applied too.

**Good to know**
- Plaid cannot call a laptop (webhooks), so new transactions only arrive when `/sync` runs. Right after linking, Plaid may need a few seconds to prepare history, so the first sync can be empty: press Refresh.
- The Sandbox bank has 9 accounts; 5 are trackable (checking, savings, CD, money market, credit card). If the person already tracks some, the extra ones are reported as `skipped_limit`.
- A failed sync changes nothing (the bookmark is not moved), so the next try picks up exactly where it was.

## Investments API (`investment_routes.py`, `investment_sync.py`)

The page shows **only what Plaid pulls**: no ETF/fund lists, no market prices, nothing typed in. Pulling is done by `POST /api/plaid/investments/refresh` and once automatically when a bank is linked; the page reads what was saved.

| Method | Path | Sign-in needed | What it does |
|---|---|---|---|
| GET | `/api/investments` | Yes | `{ investments, total_value, account_count, holding_count, by_subtype, last_updated, last_updated_display, has_linked_banks, plaid_available }`. |
| GET | `/api/plaid/investments` | Yes | The same object (the React Investments page's URL). |

Each entry of `investments` (largest first, dollars): `{ id, name, official_name, type, subtype, group, symbol, mask, institution_name, value, holdings_value, updated_at, updated_display, holdings }`.
- `type` is the label ("401(k)", "IRA", "Roth IRA", "Brokerage" ...); `group` is `Retirement` or `Investment`; `symbol` is `"···· 1234"` (the account's last digits) or `null`. `id`, `name`, `type`, `symbol`, `value` are the keys the React page already reads.
- `value` is what the bank says the account is worth; if it gives none, the holdings are added up.
- `holdings`: `{ name, ticker, type, quantity, price, value, cost_basis, gain }`. `gain` is `null` when the cost basis is unknown.
- `by_subtype`: totals per account type, for a summary row.

**Linking.** Use `POST /api/plaid/link-token` with `{ "product": "investments" }`, then `/exchange-token` with the same `product`. In Sandbox use a bank that has investments (Plaid's `user_good` / `pass_good` with an investment-capable institution; the Sandbox "Plaid 401k / IRA / Roth / Brokerage" test accounts). The normal bank link asks for investments as an optional extra, so a bank that has them shares them too.

**Refresh rules.** Each refresh *replaces* what was saved for that bank, so closed accounts disappear. A bank that has no investments is normal (`no_investments`). A real Plaid problem (login expired, product not ready, consent missing) is returned as `errors[].message` in plain words; the technical detail goes only to the developer log, and the previously saved data is kept. Removing the last tracked card of a bank keeps the bank link while investment accounts still use it.

**Not done:** only accounts and holdings are shown; Plaid's investment *transactions* (buys/sells) are not pulled.

## Developer logs (`dev_logging.py`, `view_logs.py`)

Three files in the `logs/` folder next to `app.py`, **for the team only**: nothing in the website or API shows them, and people using the app only ever see a generic message.

| File | What goes in |
|---|---|
| `logs/auth.log` | register (ok/failed), login (ok/failed with reason `unknown_email` or `wrong_password`), logout, `unauthorized` (signed-out request), `session_rejected` (stale cookie), password change/failed, account deleted. |
| `logs/database.log` | database errors (with file:line of our code that ran the query), constraint violations (warning), slow queries (over 0.5 s), `db_ready`, columns added to an old database. |
| `logs/api.log` | every `/api/...` request (method, status, ms, request id), every call to Plaid (`plaid_call`, `plaid_error` with Plaid's error code/type/request id), investment refresh results, and unexpected crashes with the full traceback. |

Read them: `python view_logs.py` (last 40 lines of each), `python view_logs.py api --level ERROR --lines 100`, `python view_logs.py auth --find login_failed`, `python view_logs.py api --request a1b2c3d4`.

**Finding a user's error.** A crash shows the person `Something went wrong. Please try again. (Reference: a1b2c3d4)`; search that id in `api.log`.

**Never written:** passwords, session cookies, Plaid tokens and keys, the profile photo, request bodies or query strings. Emails are masked (`a***@example.com`). Values are one line and cut at 300 characters.

**Settings (environment variables):** `LOG_DIR` (another folder), `LOG_LEVEL` (default `INFO`; `DEBUG` also logs the health check), `LOG_TO_CONSOLE=1` (also print to the terminal). Files rotate at 1 MB, keeping 5 old copies each. If the folder cannot be created the app still runs, without logs. **Keep `logs/` out of git** (it is in `.gitignore`); the logs are readable by anyone who can open the project folder, so they are not for sharing outside the team.

## Utility

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | `{ status: "ok" }`. Use it to check the server is running. |

## What changed in this update (Dashboard, Settings, Profile, Expenses for the new frontend)

- New: `dashboard_routes.py` (`/api/dashboard`, `/api/budget`), `spa.py` (serve the built React site), `GET /api/plaid/investments` (the React Investments page's own-holdings call; empty until holdings exist), pages `/accounts`, `_nav.html`, `_plaid_panel.html`.
- **Expenses changed:** `category` is now **required** and must be one of the nine; `description` is the main text (`title` still works as an alias); responses gained `note`, `source_label` and the `summary` boxes; bank transactions use the nine categories instead of the old Plaid-style names (existing rows keep their old category text).
- **Profile:** `photo` added; responses now carry `profile` (the React shape) next to `user`.
- **Settings:** `en-GB` language, `email_notifications`, `budget_alerts`, and `week_starts_on` in responses.
- HTML pages rewritten for the new behaviour (Dashboard, Expenses, Settings with tabs, Profile with photo, new Bank accounts page).
- `wip_frontend/`: the small update that makes the React pages use these endpoints (see below).

## Database changes (`schema.sql`, `db_connection.py`)

| Change | Details |
|---|---|
| New table `tracked_accounts` | `tracked_account_id`, `user_id`, `name`, `kind` (`credit_card`/`checking`/`savings`), `last4`, `balance_cents` (NULL = not entered), `source` (`manual`/`plaid`), `item_id` + `plaid_account_id` (Plaid accounts only), `created_at`. A trigger stops a user from having more than 5. |
| New tables `investment_accounts`, `investment_holdings` | What Plaid reports for the Investments page: accounts (`subtype`, `mask`, `balance_cents`, ...) and their holdings (`security_name`, `ticker`, `quantity`, `price`, `value_cents`, `cost_basis_cents`). Replaced on every refresh. |
| Removed `fund_quotes` | The daily fund prices are gone. An older database may still contain the empty/unused table; it can be dropped by hand. The older `investments` table is also no longer used. |
| `expenses` gains | `title`, `tracked_account_id` (which card; NULL = cash; deleted together with the account), `plaid_transaction_id` (unique; stops duplicates). |
| `plaid_items` gains | `sync_cursor`: Plaid's "what is new since last time" bookmark. |
| `users` gains | `photo`: the profile picture as a data URL (NULL = show the initial). |
| `user_settings` gains | `email_notifications`, `budget_alerts` (1 = on, 0 = off, default on; older rows become on). `language` may now also be `en-GB`. |
| `categories` | Seeded with the nine names. Older databases keep any other category rows they already have (nothing is deleted); the `Rent/Mortgage` and `Credit Cards` rows are simply not used for new expenses. |

**If the team keeps its own `database/schema.sql`:** copy the changes above into it (the `users.photo` column, the two `user_settings` columns, the nine `categories` rows). The backend also adds the columns to an older database by itself when it starts.

A fresh database gets all of it from `schema.sql`. An older `cache_money.db` gets the new columns and indexes from `init_db()` when the backend starts (existing data is kept; tested on a copy of the team's database). `schema.sql` itself is safe to run on an older database. Running only `database/db.py` creates the new tables but not the new columns on old tables: start the backend once to add them. The change shows up in git if `database/cache_money.db` is committed.

## Using this from the React frontend

The Dashboard, Expenses, Bank accounts and Settings pages kept their data in `localStorage` (`money-expenses`, `money-budget`, `money-bank-accounts`, `money-settings`), so nothing reached the backend and nothing was saved per person. The Profile page and login already call the backend.

**`wip_frontend/src/` has an optional, separate work-in-progress version (the team frontend is not modified).** To use it, copy the files over the ones of the same name in a COPY of the frontend (looks and layout are unchanged; only where the data comes from):

| File | What changed |
|---|---|
| `backend.js` (new) | Small functions for expenses, the budget plan, accounts and settings, calling `/api/...`. Nothing is kept in `localStorage` any more. |
| `pages/Expenses.jsx` | Loads, adds and deletes through the backend; **Top category** is blank with no expenses and lists every tied category. |
| `pages/Dashboard.jsx` | Loads expenses, accounts and the budget from the backend; **Save budget** saves through `PUT /api/budget`. Credit cards are left out of the asset totals. |
| `pages/Settings.jsx` | Loads and saves language, date format, week start and the two notification slides (put back if saving fails); the Connected bank tab lists the saved accounts. |
| `pages/BankAccounts.jsx` | Lists the saved accounts and reloads them after Plaid connects. |
| `pages/Profile.jsx` | Removed a leftover block that used a variable that does not exist (`setPhoto`) and kept the picture in `localStorage`; the picture is saved by **Save profile**. |
| `components/layouts/UserPanel.jsx` | The sidebar name and picture come from `GET /api/profile` and update when the profile is saved. |

`wip_frontend/frontend_update.diff` is the same change as a diff, if you prefer to review it that way.

| React needs | Call |
|---|---|
| Expenses list + boxes | `GET /api/expenses?limit=500` (`summary` has the boxes) |
| Add / delete an expense | `POST /api/expenses`, `DELETE /api/expenses/<id>` |
| Dashboard budget | `GET /api/budget`, `PUT /api/budget` |
| Dashboard numbers in one call (optional, instead of computing in React) | `GET /api/dashboard` |
| Accounts / cards | `GET /api/accounts` |
| Settings | `GET /api/settings`, `PUT /api/settings` |
| Profile + picture | `GET /api/profile`, `PUT /api/profile` (`{ profile }`) |
| Connect to Plaid | `POST /api/plaid/link-token`, `POST /api/plaid/exchange-token` |
| Investments | `GET /api/plaid/investments` (accounts + holdings pulled from Plaid), `POST /api/plaid/investments/refresh` |

**Not changed:** dates in the React pages still show with the browser's own format (the date-format setting is applied in the backend's `date_display` and the HTML pages); the Settings notification note still says "save automatically on this device" (it is now saved to the account); there is no screen in React for typing in a card by hand (the HTML pages and the API have it).

## Limits and decisions to know about

- **Plaid access tokens are stored as plain text** in `plaid_items.access_token`, although the schema says "store encrypted". That is acceptable for Sandbox only. Before real bank data is used, encrypt them in the two functions `store_access_token` / `read_access_token` in `plaid_sync.py` (the only places that touch the token), and keep the database file out of git.
- **No card numbers are stored**, by design (see Cards & accounts).
- **Only US dollars.** Transactions in other currencies are skipped.
- **Removing the last account of a bank** deletes the saved link to it in our database; it is not removed on Plaid's side (fine in Sandbox; call Plaid's item remove before production).
- **Investments need Plaid**: with no keys the page has nothing to show. It has only been tested against a fake Plaid; try it once in the Sandbox with your keys.
- The Investments page's Plaid Link loads Plaid's script from the internet.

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
Each test uses a temporary database, so the real `cache_money.db` is never touched, and **no test uses the network**: the price service and Plaid are replaced by fakes (the Plaid fake answers with the real Plaid library's own response classes). They cover sign up and login (JSON and forms), wrong passwords, remember me, expired sessions, every profile field and its rules, changing the email, password change and delete account, settings, date formats, budgets, the HTML pages, creating a new database, and upgrading an older one. For the Dashboard update: the budget template/save/cancel rules, left to spend, per-category bars, only-this-month spending, the 5 newest transactions, the 6-month chart, asset totals, the required category and top-category ties, the notification switches, the profile photo rules, serving the built React site, and upgrading an old database. Earlier: adding/limiting/removing cards, every expense rule and filter, cash expenses, linking a bank, the 5-account limit, syncing (added, changed, removed, duplicates, refunds, transfers, card payments, failures), the Plaid investments (401(k), IRA, Roth, brokerage accounts, holdings, refresh, errors, privacy), and the developer logs (files created, masked emails, no secrets, database errors, crash references, no URL serves the logs). `pytest` skips the Plaid tests if `plaid-python` is not installed.

## Adding a new endpoint (recipe)

1. Make `something_routes.py` with `bp = Blueprint("something", __name__, url_prefix="/api/something")`.
2. Under each `@bp.get(...)` / `@bp.post(...)` line put `@login_required` (from `auth`). The signed-in user is `g.user["user_id"]`.
3. Read the body with `json_body()` (from `auth`), check it with the functions in `validation.py`, use `with db() as conn:` and `?` placeholders, and always filter by `g.user["user_id"]`.
4. Answer with `jsonify(name=...)`; errors as `jsonify(error="...")` with a status code.
5. Add two lines to `create_app()` in `app.py`: the import and `app.register_blueprint(bp)`.
