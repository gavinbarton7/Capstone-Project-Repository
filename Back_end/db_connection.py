"""Database access shared by every backend file

Everything that talks to SQLite goes through this one file, so there is only
one place that knows WHERE the database is and HOW it gets created

Where is the database?  (nothing to configure, it is picked by folder layout)
  1. Team repo:   repo/backend/  (these files)  sits next to  repo/database/
                  -> uses repo/database/cache_money.db and repo/database/schema.sql
  2. Stand-alone: one folder holding these files + schema.sql (+ cache_money.db)
                  -> uses cache_money.db in that same folder
  You can always override the file with the CACHE_MONEY_DB environment variable
  (the tests do this so they never touch the real database)

How is it created?
  init_db() runs schema.sql (every table is CREATE TABLE IF NOT EXISTS, so it is
  safe to run on every start and never touches existing data) and then adds
  any profile columns an older database file is missing

Always pass values with `?` placeholders. Never build SQL with string formatting
"""

import os
import sqlite3
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

from dev_logging import log_event

HERE = Path(__file__).resolve().parent          # the folder these files are in
REPO_DATABASE_DIR = HERE.parent / "database"    # exists only in the team repo layout

# Profile columns that were added to `users` after the first release
USER_PROFILE_COLUMNS = ["phone", "birthday", "street_address", "city", "state", "zip_code", "photo"]

# Columns added to existing tables after the first release: table -> [(column, definition)].
# CREATE TABLE IF NOT EXISTS leaves an existing table alone, so a database file made
# before these existed gets them added by _add_missing_columns(). (Fresh databases
# already have them because schema.sql lists them.) New columns must allow NULL.
ADDED_COLUMNS = {
    "users": [(column, "TEXT") for column in USER_PROFILE_COLUMNS],
    "plaid_items": [("sync_cursor", "TEXT")],
    "user_settings": [
        ("email_notifications", "INTEGER DEFAULT 1"),
        ("budget_alerts", "INTEGER DEFAULT 1"),
    ],
    "expenses": [
        ("title", "TEXT"),
        ("tracked_account_id",
         "INTEGER REFERENCES tracked_accounts(tracked_account_id) ON DELETE CASCADE"),
        ("plaid_transaction_id", "TEXT"),
    ],
}

# Indexes on those new columns. They are created here and not in schema.sql, because
# when schema.sql runs on an OLD database the columns do not exist yet.
EXTRA_INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_expenses_plaid_tx ON expenses(plaid_transaction_id)",
    "CREATE INDEX IF NOT EXISTS idx_expenses_account ON expenses(tracked_account_id)",
]


def find_schema():
    """Path of schema.sql: the repo's database/ copy first, else the one next to this file."""
    for candidate in (REPO_DATABASE_DIR / "schema.sql", HERE / "schema.sql"):
        if candidate.exists():
            return candidate
    raise RuntimeError("schema.sql not found (looked in database/ and next to db_connection.py).")


def database_path():
    """The SQLite file in use (see the top of this file)."""
    override = os.environ.get("CACHE_MONEY_DB")
    if override:
        return Path(override)
    if (REPO_DATABASE_DIR / "schema.sql").exists():
        return REPO_DATABASE_DIR / "cache_money.db"
    return HERE / "cache_money.db"


def get_connection():
    """Open a connection. Rows act like dicts (row["email"]); foreign keys are enforced
    (SQLite has them OFF by default, and ON DELETE CASCADE needs them ON)"""
    conn = sqlite3.connect(database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db():
    """Use it like this:

        with db() as conn:
            conn.execute("UPDATE users SET city = ? WHERE user_id = ?", (city, user_id))

    The changes are saved when the block ends normally, undone if an error is
    raised inside it, and the connection is always closed
    """
    conn = get_connection()
    started = time.monotonic()
    try:
        with conn:
            yield conn
    except sqlite3.Error as error:
        _log_database_error(error)
        raise                      # the caller still decides what to tell the person
    finally:
        conn.close()
        seconds = time.monotonic() - started
        if seconds > SLOW_SECONDS:
            log_event("database", "db_slow", level="WARNING", seconds=round(seconds, 2), where=_caller())


SLOW_SECONDS = 0.5     # a database block slower than this is written to logs/database.log


def _caller(error=None):
    """The file:line of OUR code that was using the database (not this file)."""
    frames = traceback.extract_tb(error.__traceback__) if error is not None else traceback.extract_stack()
    for frame in reversed(frames):
        if not frame.filename.endswith(("db_connection.py", "contextlib.py")):
            return f"{Path(frame.filename).name}:{frame.lineno}"
    return "unknown"


def _log_database_error(error):
    """Write a failed database call to logs/database.log.
    A constraint failure (e.g. a duplicate email) is usually handled by the caller, so
    it is only a WARNING; anything else (locked database, missing table, ...) is an ERROR."""
    expected = isinstance(error, sqlite3.IntegrityError)
    log_event(
        "database", "db_error", level="WARNING" if expected else "ERROR", error=error,
        where=_caller(error), kind="constraint" if expected else "database",
    )


def _add_missing_columns(conn):
    """Add any column from ADDED_COLUMNS that the database does not have yet, then the
    extra indexes. Table/column names come from the fixed dict above, never from users."""
    for table, columns in ADDED_COLUMNS.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for column, definition in columns:
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
                log_event("database", "db_column_added", table=table, column=column)
    for statement in EXTRA_INDEXES:
        conn.execute(statement)


def sync_bank_accounts_table(conn):
    """Keep the bank_accounts table in step with the Plaid accounts in tracked_accounts.

    The website works from tracked_accounts (it also holds typed-in cards, which
    bank_accounts cannot). bank_accounts is the team's table for accounts that come from
    Plaid, so every Plaid account is copied there too: added or updated (name, type,
    last 4 digits, balance), and removed when it is no longer tracked. Disconnecting a
    bank removes its rows through ON DELETE CASCADE. Safe to run any time.
    (Testing Website change.)
    """
    conn.execute(
        "INSERT INTO bank_accounts (item_id, plaid_account_id, name, type, account_number, balance_cents)"
        " SELECT item_id, plaid_account_id, name,"
        "        CASE kind WHEN 'credit_card' THEN 'credit' ELSE kind END,"
        "        COALESCE('****' || last4, '****'),"
        "        MAX(COALESCE(balance_cents, 0), 0)"          # the table does not allow negatives
        " FROM tracked_accounts WHERE source = 'plaid' AND plaid_account_id IS NOT NULL"
        " ON CONFLICT(plaid_account_id) DO UPDATE SET"
        "   item_id = excluded.item_id, name = excluded.name, type = excluded.type,"
        "   account_number = excluded.account_number, balance_cents = excluded.balance_cents"
    )
    conn.execute(
        "DELETE FROM bank_accounts WHERE plaid_account_id NOT IN"
        " (SELECT plaid_account_id FROM tracked_accounts WHERE plaid_account_id IS NOT NULL)"
    )


def init_db():
    """Create the database file and any missing tables/columns. Safe to run every start"""
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        conn.executescript(find_schema().read_text(encoding="utf-8"))
        _add_missing_columns(conn)
        sync_bank_accounts_table(conn)      # copies Plaid accounts linked before this change
        conn.commit()
        log_event("database", "db_ready", path=path, schema=find_schema())
    except (sqlite3.Error, OSError) as error:
        log_event("database", "db_init_failed", level="ERROR", error=error, path=path)
        raise
    finally:
        conn.close()
