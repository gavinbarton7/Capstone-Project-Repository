# Testing Website

A test copy of the Capstone project: Back_end + database + frontend, already fixed so they work
together. It is separate from the real repo, so nothing here changes the team's code.
(The older `backend/` folder is left out on purpose: `Back_end` replaces it, and running both
fights over port 8000.)

## Run it (Windows, VS Code / Git Bash)

One-time setup, from the `Testing Website` folder:

    cd Back_end
    python -m venv venv
    venv\Scripts\activate          (Git Bash: source venv/Scripts/activate)
    pip install -r requirements.txt
    cd ../frontend
    npm install

### Option 1: one server (simplest)
    cd frontend
    npm run build
    cd ../Back_end
    python app.py
Open http://127.0.0.1:8000  (after changing React code, run `npm run build` again).

### Option 2: two terminals (React dev mode, auto-refresh)
    Terminal 1:  cd Back_end   then  python app.py
    Terminal 2:  cd frontend   then  npm run dev      (open the address it prints, e.g. http://localhost:5173)

The database file (`database/cache_money.db`) is created automatically on first start.
Delete it any time for a clean start.

## Plaid (optional, needed for "Connect to Plaid" and Investments)
1. In `Back_end`, copy `.env.example` to `.env` and put your Plaid Sandbox keys in it.
2. Restart `python app.py`.
3. Bank accounts page -> Connect to Plaid -> pick a bank -> user_good / pass_good.
   Investments are pulled automatically after linking and appear on the Investments page.
Without keys everything else still works; only the Plaid button shows an error.

## Start over / unhook Plaid
- In the app: Settings -> Connected bank -> **Disconnect Plaid** (asks you to confirm). This removes the
  linked banks and everything pulled from Plaid; things you typed in yourself are kept.
- Completely empty (all users, all data): stop the server and delete `database/cache_money.db`.

## Developer logs
`Back_end/logs/` (auth.log, database.log, api.log). Read with `python view_logs.py api --level ERROR`.
When a page shows "Something went wrong (Reference: abc12345)", search that id:
`python view_logs.py api --request abc12345`.

## Tests
    cd Back_end
    python -m pytest -q        (259 tests)
