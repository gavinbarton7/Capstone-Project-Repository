-- =============================================================================
-- TESTING WEBSITE NOTE: this file is the backend's schema (Back_end/schema.sql),
-- because Back_end/db_connection.py loads database/schema.sql when the two folders
-- sit side by side. The team's earlier schema lacked tracked_accounts,
-- investment_accounts and investment_holdings, and had a different user_settings
-- layout, so Expenses / Dashboard / Accounts / Investments returned 500 errors.
-- The team's user_profiles table is kept at the end (the backend does not use it;
-- profile fields live on users).
-- =============================================================================

-- Cache Money: database schema (SQLite)
--
-- Conventions
--   * Money is stored as INTEGER cents (never floating point).
--   * Timestamps are ISO-8601 UTC text, e.g. '2026-11-12 18:30:00'.
--   * Foreign keys only work when the connection runs `PRAGMA foreign_keys = ON`
--     (database/db.py does this for you).
--   * Deleting a user removes everything they own (ON DELETE CASCADE).

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- users  (DATA-USER, UC-AUTH-01/02)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT    NOT NULL,              -- salted hash, never plain text
    first_name    TEXT    NOT NULL,
    last_name     TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    -- Profile page fields, all optional (NULL = not filled in yet).
    -- Older database files get these columns from database/db.py.
    phone          TEXT,                         -- digits only, e.g. '5551234567'
    birthday       TEXT,                         -- 'YYYY-MM-DD'
    street_address TEXT,
    city           TEXT,
    state          TEXT,
    zip_code       TEXT,                         -- text so 02134 keeps its leading 0
    photo          TEXT                          -- profile picture as a data URL (JPG/PNG); NULL = show the initial
) STRICT;

-- ---------------------------------------------------------------------------
-- user_settings  (Settings page: one row per user, made the first time they
-- change a setting; no row = the defaults below)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_settings (
    user_id     INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    language    TEXT    NOT NULL DEFAULT 'en-US',        -- 'en-US', 'en-GB', 'es', 'fr'
    date_format TEXT    NOT NULL DEFAULT 'MM/DD/YYYY',   -- or 'DD/MM/YYYY', 'YYYY-MM-DD'
    week_start  TEXT    NOT NULL DEFAULT 'sunday',       -- 'sunday' ... 'saturday'
    email_notifications INTEGER DEFAULT 1,               -- 1 = on, 0 = off (saved only, sends nothing yet)
    budget_alerts       INTEGER DEFAULT 1                -- 1 = on, 0 = off (saved only, sends nothing yet)
    -- NEW SETTING? add its column here AND in ADDED_COLUMNS (db_connection.py), then see settings_routes.py
) STRICT;

-- ---------------------------------------------------------------------------
-- sessions  (stretch goal: remember me, US-03)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sessions (
    session_id INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash TEXT    NOT NULL UNIQUE,          -- hash of the session token
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT    NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- ---------------------------------------------------------------------------
-- plaid_items  (INT-005, Plaid Sandbox link)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS plaid_items (
    item_id          INTEGER PRIMARY KEY,
    user_id          INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    plaid_item_id    TEXT    NOT NULL UNIQUE,    -- id assigned by Plaid
    access_token     TEXT    NOT NULL,           -- store encrypted, never plain text
    institution_name TEXT    NOT NULL,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    sync_cursor      TEXT                        -- Plaid /transactions/sync bookmark (NULL = never synced)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_plaid_items_user ON plaid_items(user_id);

-- ---------------------------------------------------------------------------
-- bank_accounts  (DATA-ACCT, UC-BANK-01)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bank_accounts (
    account_id       INTEGER PRIMARY KEY,
    item_id          INTEGER NOT NULL REFERENCES plaid_items(item_id) ON DELETE CASCADE,
    plaid_account_id TEXT    NOT NULL UNIQUE,    -- id assigned by Plaid
    name             TEXT    NOT NULL,
    type             TEXT    NOT NULL CHECK (type IN ('checking', 'savings', 'credit')),
    account_number   TEXT    NOT NULL,           -- fake data only
    balance_cents    INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_bank_accounts_item ON bank_accounts(item_id);

-- ---------------------------------------------------------------------------
-- tracked_accounts  (the cards & accounts shown on the Expenses and Profile pages)
--
-- There is no limit on how many a user can track. Each one is EITHER typed in by hand (source 'manual') OR comes
-- from a Plaid link (source 'plaid', then item_id + plaid_account_id are set).
-- bank_accounts cannot hold hand-entered cards (it requires Plaid ids), which is
-- why this is a separate table. Every Plaid account here is also copied into
-- bank_accounts by the backend (db_connection.sync_bank_accounts_table).
--
-- NEVER store a full card number, expiry date or CVV here. last4 is only the last
-- four digits so the person can tell two cards apart.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tracked_accounts (
    tracked_account_id INTEGER PRIMARY KEY,
    user_id            INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name               TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    kind               TEXT    NOT NULL CHECK (kind IN ('credit_card', 'checking', 'savings')),
    last4              TEXT    CHECK (last4 IS NULL OR last4 GLOB '[0-9][0-9][0-9][0-9]'),
    balance_cents      INTEGER,                  -- NULL = not entered. For a credit card: the amount owed
    source             TEXT    NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'plaid')),
    item_id            INTEGER REFERENCES plaid_items(item_id) ON DELETE CASCADE,
    plaid_account_id   TEXT    UNIQUE,           -- NULL for hand-entered accounts
    created_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (source = 'manual' OR (item_id IS NOT NULL AND plaid_account_id IS NOT NULL))
) STRICT;
CREATE INDEX IF NOT EXISTS idx_tracked_accounts_user ON tracked_accounts(user_id);

-- No limit on how many cards/accounts a user can track (Testing Website change).
-- The old "max 5 per user" trigger is dropped from databases that already have it.
DROP TRIGGER IF EXISTS trg_tracked_accounts_max_five;

-- ---------------------------------------------------------------------------
-- transfers  (UC-BUD-02, FR-BUD-002)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transfers (
    transfer_id     INTEGER PRIMARY KEY,
    from_account_id INTEGER NOT NULL REFERENCES bank_accounts(account_id) ON DELETE CASCADE,
    to_account_id   INTEGER NOT NULL REFERENCES bank_accounts(account_id) ON DELETE CASCADE,
    amount_cents    INTEGER NOT NULL CHECK (amount_cents > 0),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (from_account_id <> to_account_id)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_transfers_from ON transfers(from_account_id);
CREATE INDEX IF NOT EXISTS idx_transfers_to   ON transfers(to_account_id);

-- A transfer may not exceed the source account's balance. A CHECK constraint
-- cannot look at another table, so this is enforced with a trigger.
-- NOTE: this only validates. The API must still debit/credit the two
-- bank_accounts rows in the same transaction as the INSERT.
CREATE TRIGGER IF NOT EXISTS trg_transfers_sufficient_balance
BEFORE INSERT ON transfers
FOR EACH ROW
WHEN NEW.amount_cents > (SELECT balance_cents
                           FROM bank_accounts
                          WHERE account_id = NEW.from_account_id)
BEGIN
    SELECT RAISE(ABORT, 'transfer amount exceeds source account balance');
END;

-- ---------------------------------------------------------------------------
-- investments  (DATA-INV, UC-INV-01)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS investments (
    investment_id INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    item_id       INTEGER REFERENCES plaid_items(item_id) ON DELETE SET NULL,  -- NULL = entered manually
    type          TEXT    NOT NULL CHECK (type IN ('stock', 'bond', 'mutual fund')),
    ticker        TEXT    NOT NULL,
    value_cents   INTEGER NOT NULL CHECK (value_cents >= 0),
    updated_at    TEXT    NOT NULL DEFAULT (datetime('now'))
) STRICT;

CREATE INDEX IF NOT EXISTS idx_investments_user ON investments(user_id);
CREATE INDEX IF NOT EXISTS idx_investments_item ON investments(item_id);

-- ---------------------------------------------------------------------------
-- categories  (shared by expenses and budgets)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL UNIQUE COLLATE NOCASE
) STRICT;

INSERT OR IGNORE INTO categories (name) VALUES
    ('Groceries'),
    ('Dining'),
    ('Rent / Mortgage'),
    ('Utilities'),
    ('Car'),
    ('Credit Card'),
    ('Shopping'),
    ('Entertainment'),
    ('Other');

-- ---------------------------------------------------------------------------
-- budgets  (UC-BUD-01, UC-BUD-03)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS budgets (
    budget_id  INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name       TEXT    NOT NULL,
    month      TEXT    NOT NULL                  -- 'YYYY-MM'
               CHECK (month GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]'
                      AND substr(month, 6, 2) BETWEEN '01' AND '12'),
    status     TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'saved')),
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
) STRICT;

CREATE INDEX IF NOT EXISTS idx_budgets_user_month ON budgets(user_id, month);

-- ---------------------------------------------------------------------------
-- budget_allocations  (FR-BUD-001/003, one row per category per budget)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS budget_allocations (
    allocation_id INTEGER PRIMARY KEY,
    budget_id     INTEGER NOT NULL REFERENCES budgets(budget_id) ON DELETE CASCADE,
    category_id   INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    UNIQUE (budget_id, category_id)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_budget_allocations_category ON budget_allocations(category_id);

-- ---------------------------------------------------------------------------
-- expenses  (DATA-EXP, UC-BUD-04/05)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS expenses (
    expense_id   INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    category_id  INTEGER NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    description  TEXT,
    expense_date TEXT    NOT NULL                -- 'YYYY-MM-DD'
                 CHECK (expense_date IS date(expense_date)),
    source       TEXT    NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'plaid')),
    title        TEXT,                           -- short name, e.g. "Coffee". NULL on older rows
    tracked_account_id   INTEGER REFERENCES tracked_accounts(tracked_account_id) ON DELETE CASCADE,
                                                 -- NULL = cash / not tied to a card or account
    plaid_transaction_id TEXT                    -- Plaid's id, used to avoid duplicates (indexes: db_connection.py)
) STRICT;

CREATE INDEX IF NOT EXISTS idx_expenses_user_date ON expenses(user_id, expense_date);
CREATE INDEX IF NOT EXISTS idx_expenses_category  ON expenses(category_id);

-- ---------------------------------------------------------------------------
-- investment_accounts + investment_holdings  (Investments page, filled from Plaid)
-- What Plaid's investments product reports for a linked bank/brokerage: the accounts
-- (brokerage, 401(k), IRA, Roth, ...) and what each one holds. The page only shows
-- this; it is replaced every time it is refreshed from Plaid (investment_sync.py).
-- (The older `investments` table above is not used by the Investments page.)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS investment_accounts (
    investment_account_id INTEGER PRIMARY KEY,
    user_id          INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    item_id          INTEGER NOT NULL REFERENCES plaid_items(item_id) ON DELETE CASCADE,
    plaid_account_id TEXT    NOT NULL UNIQUE,
    name             TEXT    NOT NULL,
    official_name    TEXT,
    subtype          TEXT    NOT NULL DEFAULT '',   -- Plaid's: 'brokerage', '401k', 'ira', 'roth', ...
    mask             TEXT,                          -- last digits Plaid shows, or NULL
    balance_cents    INTEGER,                       -- current value of the account; NULL = bank did not say
    currency         TEXT    NOT NULL DEFAULT 'USD',
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now'))
) STRICT;

CREATE INDEX IF NOT EXISTS idx_investment_accounts_user ON investment_accounts(user_id);
CREATE INDEX IF NOT EXISTS idx_investment_accounts_item ON investment_accounts(item_id);

CREATE TABLE IF NOT EXISTS investment_holdings (
    holding_id            INTEGER PRIMARY KEY,
    investment_account_id INTEGER NOT NULL REFERENCES investment_accounts(investment_account_id) ON DELETE CASCADE,
    security_name         TEXT    NOT NULL,
    ticker                TEXT,                     -- NULL for things without one (cash, some funds)
    security_type         TEXT    NOT NULL DEFAULT 'other',   -- 'equity', 'etf', 'mutual fund', 'fixed income', 'cash', ...
    quantity              REAL,                     -- shares / units (can be fractional)
    price                 REAL,                     -- dollars per unit (may have fractions of a cent)
    value_cents           INTEGER,
    cost_basis_cents      INTEGER                   -- what was paid in total; NULL = not known
) STRICT;

CREATE INDEX IF NOT EXISTS idx_investment_holdings_account ON investment_holdings(investment_account_id);

-- ---------------------------------------------------------------------------
-- user_profiles (kept from the team's earlier database/schema.sql; not used by
-- Back_end, which stores profile fields on `users`)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id    INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    phone      TEXT    NOT NULL DEFAULT '',
    birthday   TEXT                              -- 'YYYY-MM-DD' or NULL
               CHECK (birthday IS NULL OR birthday IS date(birthday)),
    street     TEXT    NOT NULL DEFAULT '',
    city       TEXT    NOT NULL DEFAULT '',
    state      TEXT    NOT NULL DEFAULT '',
    zip        TEXT    NOT NULL DEFAULT '',
    photo      TEXT,                             -- small image as a data: URL, or NULL
    updated_at TEXT    NOT NULL DEFAULT (datetime('now'))
) STRICT;
