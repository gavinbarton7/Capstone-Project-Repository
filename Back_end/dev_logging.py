"""Developer logs: three files that only the people running the backend can read.

    logs/auth.log      sign up, log in (ok / failed and WHY), log out, rejected sessions,
                       password changes, account deletion
    logs/database.log  every database error (with the line of code that caused it),
                       slow queries, and what start-up created or upgraded
    logs/api.log       every request that reaches the API (method, path, status, time,
                       who), every unhandled error with its full traceback, and every call
                       the backend makes to Plaid (name, ok/failed, Plaid's error code)

WHO CAN SEE THEM
    Only someone with access to the computer / server running the backend, by opening the
    files (or with `python view_logs.py`). There is NO web address that shows them, and the
    messages people see in the app stay generic ("Something went wrong..."): details,
    tracebacks and Plaid error text go to these files only. Keep the logs/ folder out of
    git (see .gitignore): it holds email addresses (shortened) and IP addresses.

WHAT IS NEVER WRITTEN
    Passwords, session cookies/tokens, Plaid access tokens or secrets, profile pictures,
    request bodies and URL query strings. Emails are shortened (a***@example.com).
    Anything passed under a name listed in SECRET_NAMES is replaced with [hidden].

HOW TO USE IT in any backend file
    from dev_logging import log_event
    log_event("auth", "login_failed", email=email, reason="wrong_password")        # INFO
    log_event("database", "db_slow", level="WARNING", seconds=1.2)
    log_event("api", "plaid_error", level="ERROR", code="ITEM_LOGIN_REQUIRED")
  The first word is the file (auth / database / api), the second a short event name,
  the rest are key=value details. Logging never raises: a logging problem can never
  break a request.

SETTINGS (environment variables, all optional)
    LOG_DIR     folder for the files (default: logs/ next to app.py)
    LOG_LEVEL   INFO (default), DEBUG, WARNING or ERROR: the lowest level written
  Each file is cut at 1 MB and the 5 newest older ones are kept (auth.log.1, ...), so
  logs can never fill the disk.
"""

import logging
import os
import re
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANNELS = ("auth", "database", "api")          # one log file each
MAX_BYTES = 1_000_000
BACKUPS = 5
MAX_VALUE_CHARS = 300                           # longer values are cut (and one line each)

# A detail with one of these names (or containing one of these words) is never written
SECRET_NAMES = ("password", "token", "secret", "cookie", "authorization", "photo", "api_key")

_FORMAT = "%(asctime)s | %(levelname)-7s | %(message)s"
_configured_dir = None


def log_directory():
    """Where the files are written (LOG_DIR, or logs/ next to app.py)."""
    return Path(os.environ.get("LOG_DIR") or HERE / "logs")


def setup_logging():
    """Create the folder and attach one rotating file to each channel.

    Safe to call again (the tests create many apps): old handlers are replaced, so
    nothing is written twice and a changed LOG_DIR is picked up.
    Returns the folder, or None if it could not be created (logging is then off and
    the app still works)."""
    global _configured_dir
    folder = log_directory()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        print(f"Developer logs are OFF: cannot create {folder} ({error})", file=sys.stderr)
        _configured_dir = None
        return None

    level = getattr(logging, os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)
    for channel in CHANNELS:
        logger = logging.getLogger(f"cachemoney.{channel}")
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        logger.setLevel(level)
        logger.propagate = False            # never goes to the console / other loggers
        try:
            handler = RotatingFileHandler(
                folder / f"{channel}.log", maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8"
            )
        except OSError as error:
            print(f"Developer log {channel}.log is OFF: {error}", file=sys.stderr)
            continue
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
        if os.environ.get("LOG_TO_CONSOLE") == "1":      # optional: also show in the terminal
            console = logging.StreamHandler(sys.stderr)
            console.setFormatter(logging.Formatter(f"[{channel}] " + _FORMAT))
            logger.addHandler(console)
    _configured_dir = folder
    return folder


# =============================================================================
# Cleaning values before they are written
# =============================================================================
def mask_email(email):
    """'anna@example.com' -> 'a***@example.com' (enough to tell people apart, not to contact)."""
    if not isinstance(email, str) or "@" not in email:
        return "[invalid]" if email else "[empty]"
    name, _, domain = email.strip().partition("@")
    return f"{name[:1]}***@{domain[:60]}"


def _clean(value):
    text = str(value)
    text = re.sub(r"[\r\n\t]+", " ", text)           # one line: input cannot fake a log line
    return text[:MAX_VALUE_CHARS] + ("..." if len(text) > MAX_VALUE_CHARS else "")


def _is_secret(name):
    name = name.lower()
    return any(word in name for word in SECRET_NAMES)


def format_details(details):
    """{'a': 1, 'email': 'x'} -> 'a=1 email=x' (secrets hidden, values on one line)."""
    parts = []
    for name, value in details.items():
        if _is_secret(name):
            value = "[hidden]"
        elif name == "email":
            value = mask_email(value)
        parts.append(f"{name}={_clean(value)}")
    return " ".join(parts)


def request_details():
    """Who/what the current web request is (empty outside a request). Never the body or query."""
    try:
        from flask import g, has_request_context, request
        if not has_request_context():
            return {}
        user = getattr(g, "user", None)
        return {
            "request_id": getattr(g, "request_id", None) or "-",
            "ip": request.remote_addr or "-",
            "user_id": user["user_id"] if user is not None else "-",
            "path": request.path,
        }
    except Exception:       # logging must never break anything
        return {}


# =============================================================================
# The one function the rest of the backend uses
# =============================================================================
def log_event(channel, event, level="INFO", error=None, **details):
    """Write one line to logs/<channel>.log.

    channel   "auth", "database" or "api"
    event     short name, e.g. "login_failed"
    level     "DEBUG" / "INFO" / "WARNING" / "ERROR"
    error     an exception: its type and message are added, and for ERROR the traceback
    details   anything else as key=value. Names containing password/token/secret/cookie/
              photo are hidden, `email` is shortened.
    """
    try:
        logger = logging.getLogger(f"cachemoney.{channel}")
        if not logger.handlers:         # setup_logging() was not called or failed: stay silent
            return
        fields = {**request_details(), **details}
        # request details first so every line can be searched by request_id / user_id
        message = f"{event} {format_details(fields)}"
        if error is not None:
            message += f" error_type={type(error).__name__} error={_clean(error)}"
        numeric = getattr(logging, str(level).upper(), logging.INFO)
        if error is not None and numeric >= logging.ERROR and error.__traceback__ is not None:
            message += "\n" + "".join(traceback.format_exception(type(error), error, error.__traceback__)).rstrip()
        logger.log(numeric, message)
    except Exception:
        pass
