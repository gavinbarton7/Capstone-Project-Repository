# Testing Website: Cache Money (combined copy)

This folder is a working **copy** of the capstone project with the parts wired
together. The original folders were not modified.

```
Testing Website/
├── Back_end/     Flask + SQLite API (the backend to run)
├── database/     schema.sql + db.py (the backend loads database/schema.sql)
├── frontend/     React + Vite site (talks to Back_end through /api)
├── backend/      the older backend, copied unchanged for reference (NOT used)
└── README_TESTING.md
```

`Back_end/db_connection.py` finds `../database/schema.sql` automatically because the
two folders sit side by side. The SQLite file `database/cache_money.db` is created the
first time the backend starts.

---

## What you need (once)

- **Python 3.10+**: check with `python --version` (or `py --version`)
- **Node.js 18+**: check with `node --version`
- **Plaid Sandbox keys** (only for Bank Accounts / Investments): from
  https://dashboard.plaid.com → Developers → Keys (use the *Sandbox* secret)

---

## Run it on Windows with Git Bash

**Terminal 1: backend** (from the `Testing Website` folder):

```bash
cd "Testing Website"
python -m venv .venv
source .venv/Scripts/activate
pip install -r Back_end/requirements.txt

# Plaid Sandbox keys (skip this to run without Plaid)
printf "PLAID_CLIENT_ID=your_client_id\nPLAID_SECRET=your_sandbox_secret\n" > Back_end/.env

python Back_end/app.py
```

You should see `API: http://127.0.0.1:8000/api/health`. If you skipped the keys
it also prints `Plaid: off` and everything except Plaid still works.

**Terminal 2: frontend**:

```bash
cd "Testing Website/frontend"
npm install
npm run dev
```

Open **http://localhost:5173** → Register → Log in.

---

## Run it on Windows with PowerShell

**Terminal 1: backend**:

```powershell
cd "Testing Website"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r Back_end\requirements.txt

# Plaid Sandbox keys (skip this to run without Plaid)
Set-Content -Path Back_end\.env -Value "PLAID_CLIENT_ID=your_client_id","PLAID_SECRET=your_sandbox_secret"

python Back_end\app.py
```

- If `Activate.ps1` is blocked ("running scripts is disabled"), run this once:
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then try again.
- Make the `.env` file with `Set-Content` (as above) or Notepad. Do **not** use
  `echo ... > .env` in Windows PowerShell 5.1: it saves the file as UTF-16 and the
  keys are not read.

**Terminal 2: frontend**:

```powershell
cd "Testing Website\frontend"
npm install
npm run dev
```

Open **http://localhost:5173**.

---

## Optional: one server, no `npm run dev`

```bash
cd "Testing Website/frontend" && npm run build && cd ..
python Back_end/app.py          # open http://127.0.0.1:8000
```

Flask serves the built React site when `frontend/dist` exists. Rebuild after changing
React code. Delete `frontend/dist` to go back to the backend's own HTML pages.

---

## Test checklist (what to click)

| Page | Try this |
|---|---|
| Register / Login | Create an account, log in. A wrong password shows "Incorrect email or password." |
| Expenses | **Add Expense**: the date defaults to *today on your computer*. Save it; it shows in the list and survives a page refresh. Add one with an older date and check the date shown. A future date is refused. Delete a manual expense. |
| Settings | Opens on **Notifications** (the General tab was removed). Toggle a switch and refresh; it stays (saved to your account). |
| Dashboard | **New budget**: enter amounts, then **Save budget**. Refresh; the plan stays, and spending from Expenses fills the bars. |
| Bank Accounts | **Connect to Plaid** → pick *First Platypus Bank* → username `user_good`, password `pass_good`. All of its checking, savings and credit card accounts appear (8 with the Sandbox bank; there is no account limit any more). A card shows *Amount owed* and is not added to the bank total. In the database they are in `tracked_accounts` **and** `bank_accounts`; their transactions appear on Expenses as *Automated*. **Refresh from bank** pulls new ones. **Disconnect Plaid** (right beside Connect to Plaid) → **Confirm disconnect** removes the linked accounts, their imported expenses and the Plaid investments; your own expenses stay. Connect again afterwards to check it relinks. |
| Investments | After connecting a bank, the 401(k)/IRA/brokerage accounts Plaid reports appear. **Refresh from Plaid** pulls them again. |
| Profile | Change name/phone/birthday/photo → **Save profile**. The left sidebar updates. |
| Log out | **Log out** at the bottom left of the sidebar, on every page (it stays in view while you scroll). Opening /dashboard then sends you to /login. On the backend's own pages, Log out is in the top menu. |

Plaid Sandbox can take a few seconds after linking before transactions are ready. If
Expenses is empty right after connecting, click **Refresh from bank**.

## Backend tests

```bash
cd "Testing Website/Back_end"
pip install pytest
python -m pytest          # 263 tests, uses a temporary database
```

If `frontend/dist` exists (after `npm run build`), the backend serves React instead
of its HTML pages and the page tests fail. Run `SERVE_FRONTEND=0 python -m pytest`
(Git Bash) or `$env:SERVE_FRONTEND="0"; python -m pytest` (PowerShell), or delete
`frontend/dist` first.

## Troubleshooting

- **"Cannot reach the server. Is the backend running?"**: start `python Back_end/app.py`
  first, and keep that terminal open.
- **Expenses / Dashboard show "Something went wrong"** after running an *old* copy
  of the project: delete `database/cache_money.db` (it was built from the old
  schema) and restart the backend. A new one is made automatically.
- **"Plaid is not set up on the backend"** on Bank Accounts: create `Back_end/.env`
  with both keys and restart the backend.
- **Developer logs**: `Back_end/logs/` (`python Back_end/view_logs.py api --level ERROR`).

---

## What was changed in this copy, and why

### Database / backend

| File | Change | Why |
|---|---|---|
| `database/schema.sql` | Replaced with the backend's `Back_end/schema.sql`, plus the team's `user_profiles` table kept at the end. | The backend loads `database/schema.sql` when the folders sit side by side. The team version had no `tracked_accounts`, `investment_accounts` or `investment_holdings` tables and a different `user_settings` layout, so Expenses, Dashboard, Accounts and Investments all returned 500 errors ("no such table: tracked_accounts"). |
| `database/cache_money.db` | **Removed.** | A committed database holds real accounts/sessions and was built from the old schema. A fresh one is created on first start. |
| `database/.gitignore` | **New.** | Keeps `cache_money.db` out of git. |
| `Back_end/settings_routes.py` | `format_date()` converts stored timestamps (`YYYY-MM-DD HH:MM:SS`, UTC from SQLite) to the local day before formatting. Plain dates are unchanged. | "Last updated" on Investments (and "member since"-style dates) showed **tomorrow's** date in the US evening. |
| `Back_end/investment_sync.py` | Passes the full `updated_at` timestamp to `format_date` (two lines). | So the fix above applies to the Investments page. |
| `Back_end/validation.py`, `Back_end/accounts_routes.py`, `Back_end/plaid_sync.py`, `database/schema.sql` + `Back_end/schema.sql` | **5-account limit removed**: no `MAX_TRACKED_ACCOUNTS`, no 409 when adding, every Plaid account is saved, and the schema now runs `DROP TRIGGER IF EXISTS trg_tracked_accounts_max_five` (so existing databases lose the trigger on the next start). `GET /api/accounts` no longer returns `limit` / `remaining`. | On request: the Sandbox bank has 8 bank/card accounts and only 5 were saved. |
| `Back_end/db_connection.py` (+ calls in `plaid_sync.py`, `accounts_routes.py`) | New `sync_bank_accounts_table()`: copies every Plaid account from `tracked_accounts` into `bank_accounts` (name, type checking/savings/credit, `****` + last 4, balance) and removes rows that are no longer tracked. Runs after linking, after a refresh, after renaming/removing an account, and at startup. | On request: `bank_accounts` stayed empty because the backend only used `tracked_accounts`. Disconnect empties both (cascade). |
| `Back_end/templates/_accounts_panel.html`, `_plaid_panel.html`, `API_ENDPOINTS.md`, `frontend/src/pages/BankAccounts.jsx` | Removed the "maximum of 5" / "not added (limit of 5)" messages and documented the change. | No limit any more. |
| `Back_end/test_money_features.py`, `Back_end/test_disconnect_plaid.py` | Limit tests now check there is **no** limit; 4 new tests for `bank_accounts` (linking, rename/remove/disconnect, manual cards not copied, copied at startup). | Cover the two changes. |
| `Back_end/plaid_routes.py` | New `POST /api/plaid/disconnect`: tells Plaid to cancel each access token, then deletes the person's `plaid_items` (the database cascades to their linked accounts, imported expenses and investments). | Backs the Disconnect Plaid button. Deleting accounts one by one could leave the bank link behind while Plaid investment accounts still used it. |
| `Back_end/templates/_plaid_panel.html` | **Disconnect Plaid** button right after "Connect bank with Plaid" on the backend's own HTML Accounts page (this panel is also on its Expenses page). It asks for confirmation and only shows when a bank is linked. | Keeps the Flask HTML pages (used when no React build is served) in step with the React Bank Accounts page. Its Settings page (`setting.html`) is unchanged: it never had a disconnect button. |
| `Back_end/test_disconnect_plaid.py` | **New.** 5 tests for the disconnect route. | Manual data is kept, other users are untouched, it works with nothing linked or when Plaid can't be reached, and it needs sign-in. |
| `Back_end/templates/setting.html` | **General tab removed** (language, date format, week start, account email, log out link); Notifications is the default tab. | Removed on request. Email is still changed on the Profile page, and Log out is in the top menu of every page. |
| `Back_end/test_backend.py` | Two assertions compare `created_at_display` with the *local* day (new helper `local_day`). | They asserted the old UTC behaviour and failed in the evening in US time zones. Two page tests now check that the settings page has no General tab and that email is changed on the Profile page. |

### Frontend

| File | Change | Why |
|---|---|---|
| `frontend/vite.config.js` | Proxy target `http://127.0.0.1:8000` instead of `localhost`. | On Windows, Node may resolve `localhost` to IPv6 `::1`, but Flask listens on IPv4 `127.0.0.1` only. |
| `frontend/src/api.js` | Added functions for expenses, accounts, budget, Plaid and investments. | One place for all backend calls. |
| `frontend/src/dates.js` | **New.** Local-date helpers. | `new Date().toISOString()` is UTC, so after ~6 PM in Chicago the expense form defaulted to tomorrow and the backend rejected it as a future date. |
| `frontend/src/pages/Expenses.jsx` | Loads, adds and deletes through `/api/expenses` (no more `localStorage`); local-date default + `max`; shows the date in the Settings format (`date_display`) and Manual/Automated; Delete only on manual rows. | Expenses were only in the browser and never reached the database. |
| `frontend/src/pages/Dashboard.jsx` | Loads expenses, accounts and the budget plan from the backend; **Save budget** calls `PUT /api/budget`; credit cards left out of bank assets. | Dashboard read `localStorage`, so it was always empty for the backend's data. |
| `frontend/src/pages/BankAccounts.jsx` | Lists saved accounts from `/api/accounts`, **credit cards included** (shown as *Amount owed*; the total bank balance counts checking + savings, with a "Credit card balance owed" line under it); after Plaid Link it reloads them (backend saves accounts, transactions and investments); **Refresh from bank** button; clear message when Plaid keys are missing. | Accounts were kept in `localStorage` only. |
| `frontend/src/pages/BankAccounts.jsx` (later change) | **Disconnect Plaid** button right beside Connect to Plaid, with a Confirm / Cancel step and a warning of what is removed. It only shows when a bank is linked, and a fresh link token is fetched afterwards so Connect works again at once. | Disconnecting now happens on the Bank Accounts page instead of Settings. |
| `frontend/src/styles/main.scss` | New `.disconnect-plaid-button` class (red outline, like Log out); sidebar Log out styles (pinned to the bottom of the sidebar, kept in view while scrolling, normal on small screens); "Credit card balance owed" line on Bank Accounts. | Styling for the new buttons. |
| `frontend/src/pages/Investments.jsx` | Uses `/api/plaid/investments`, shows errors instead of an empty page, adds **Refresh from Plaid** and "Last updated". | Pull investments from Plaid on demand. |
| `frontend/src/pages/Settings.jsx` | Loads/saves the notification switches through `/api/settings` (puts a value back if saving fails); Connected bank tab lists saved accounts and says to connect, refresh or disconnect on the Bank Accounts page. **General tab removed** (language, date format, week start); the page opens on Notifications. Its Log out button moved to the sidebar. | Settings were in `localStorage` only; General removed on request. |
| `frontend/src/pages/Profile.jsx` | Removed a leftover block calling an undefined `setPhoto` (and writing the photo to `localStorage`); birthday `max` uses the local date. | It was a lint error and threw in the console when choosing a photo. |
| `frontend/src/components/layouts/UserPanel.jsx` | Sidebar name/photo come from `/api/profile` and update when the profile is saved. **Log out** button at the bottom left of the sidebar (shown on every page). | It read `localStorage` keys nothing wrote any more. Log out on every page, on request (the only Log out button in the React site). |

Unchanged: `Login.jsx`, `Register.jsx`, `ProtectedRoute.jsx`, `TopNavbar.jsx`, the styles,
`database/db.py`, every other `Back_end` file, and the old `backend/` folder.

### How it was tested

- `python -m pytest` in `Back_end`: 263 passed.
- A copy of a real test database (with the old 5-limit trigger and 8 accounts) was upgraded by starting the backend: trigger removed, 8 rows in both account tables, no foreign-key problems.
- Browser: connect → disconnect → reconnect with all 8 Sandbox bank/card accounts gave 8 cards on the page and 8 rows in `tracked_accounts` and `bank_accounts` each time.
- `npm run lint` and `npm run build`: clean.
- A scripted Chromium browser session (time zone America/Chicago, run at 8:55 PM, when
  UTC was already the next day) went through register → login → expenses (today,
  past date, future date refused, delete) → settings date format → dashboard budget →
  Plaid connect → bank transactions in Expenses → investments → profile photo → logout,
  → Disconnect Plaid (cancel, confirm, reconnect) → Settings without General → sidebar Log out on
  every page → credit cards on Bank Accounts, checking the SQLite rows at each step: 55/55 checks passed, no console errors and no
  server errors. Plaid itself was simulated (a stand-in that answers like the Sandbox),
  because no Plaid keys were available there. **Run the Plaid steps once with your own
  Sandbox keys.**
