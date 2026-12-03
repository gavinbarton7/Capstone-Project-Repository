"""Settings: language, date format, week start. Saved per user in `user_settings`

Endpoints (need a signed-in user, otherwise 401)
    GET /api/settings    -> {settings: {...}, options: {...}}
    PUT /api/settings    (also PATCH) change one or more; send only what changed
                         {language, date_format, week_start,
                          email_notifications, budget_alerts}

What each setting does today
    language    saved only. Spanish and French can be chosen but nothing changes yet
    date_format works now: every date the backend formats for display follows it
                (see format_date). Dates are always STORED as YYYY-MM-DD
    week_start  saved only. Nothing changes yet
    email_notifications, budget_alerts
                the two switches on the Notifications tab. true / false, saved only:
                they do not send anything yet (the page just shows them on or off)

Values are forgiving about how they are written, so the React form's own wording
works too: "English (US)" or "en-US", "dateFormat" or "date_format",
"weekStartsOn" or "week_start", "Monday" or "monday"

To offer a new choice, add it to LANGUAGES / DATE_FORMATS / WEEK_STARTS below
The dropdowns on the settings page are built from these lists automatically

TO ADD A WHOLE NEW SETTING (a dropdown or an on/off switch): follow the commented
"NEW SETTING TEMPLATE" in the middle of this file. It is 4 small steps.
"""

from datetime import datetime, timezone

from flask import Blueprint, g, jsonify

from auth import current_user, json_body, login_required
from db_connection import db
from validation import pick

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")

LANGUAGES = {                      # value saved -> label shown
    "en-US": "English (US)",
    "en-GB": "English (UK)",
    "es": "Spanish",               # can be chosen, does nothing yet
    "fr": "French",                # can be chosen, does nothing yet
}
DATE_FORMATS = {                   # value saved -> Python strftime pattern
    "MM/DD/YYYY": "%m/%d/%Y",
    "DD/MM/YYYY": "%d/%m/%Y",
    "YYYY-MM-DD": "%Y-%m-%d",
}
WEEK_STARTS = [                    # saved only, does nothing yet
    "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
]
# On/off switches (saved as 1/0 in the database, sent and received as true/false)
FLAGS = ["email_notifications", "budget_alerts"]
DEFAULTS = {
    "language": "en-US", "date_format": "MM/DD/YYYY", "week_start": "sunday",
    "email_notifications": True, "budget_alerts": True,
}
# Every column of `user_settings` besides user_id, in one fixed list (used to build the SQL)
SETTING_COLUMNS = ["language", "date_format", "week_start", *FLAGS]

# Dropdown choices for the front end, as {value, label} pairs
OPTIONS = {
    "languages": [{"value": k, "label": v} for k, v in LANGUAGES.items()],
    "date_formats": [{"value": k, "label": k} for k in DATE_FORMATS],
    "week_starts": [{"value": d, "label": d.capitalize()} for d in WEEK_STARTS],
}


def _lookup(pairs):
    """lowercase text -> the value we store, from [(stored_value, label), ...]."""
    table = {}
    for value, label in pairs:
        table[value.lower()] = value
        table[label.lower()] = value
    return table


# ---------------------------------------------------------------------------------
# NEW SETTING TEMPLATE (copy these 4 steps; nothing here is active until you uncomment)
#
#  1) Database: add the column in schema.sql (inside user_settings) AND in ADDED_COLUMNS
#     in db_connection.py so older database files get it too, e.g.
#         ("theme", "TEXT DEFAULT 'light'")            # a dropdown
#         ("sound_effects", "INTEGER DEFAULT 1")       # an on/off switch
#  2) Default:   add it to DEFAULTS above, e.g.   "theme": "light"
#  3) Allowed values:
#       dropdown ->  THEMES = {"light": "Light", "dark": "Dark"}
#                    and add to SETTING_FIELDS below:
#                    "theme": (("theme",), _lookup(THEMES.items()), "Unsupported theme."),
#       switch   ->  just add its name to FLAGS above (nothing else, true/false is checked for you)
#  4) Column list: add the name to SETTING_COLUMNS above (a new switch is added there
#     automatically through FLAGS).
#  Then GET/PUT /api/settings carry it. Add it to the Settings page's form to show it.
# ---------------------------------------------------------------------------------

# setting name -> (names it may be sent under, accepted values, error message)
SETTING_FIELDS = {
    "language": (("language",), _lookup(LANGUAGES.items()), "Unsupported language."),
    "date_format": (
        ("date_format", "dateFormat"),
        _lookup((k, k) for k in DATE_FORMATS),
        "Unsupported date format.",
    ),
    "week_start": (
        ("week_start", "weekStartsOn"),
        _lookup((d, d.capitalize()) for d in WEEK_STARTS),
        "Unsupported day for the start of the week.",
    ),
}


def _camel(name):
    """email_notifications -> emailNotifications (the React name)."""
    first, *rest = name.split("_")
    return first + "".join(word.capitalize() for word in rest)


# ===========================
# Helpers other files use
# ===========================
def get_settings(conn, user_id):
    """The user's settings dict (see DEFAULTS); the defaults if never changed.
    `conn` is an open connection from `with db() as conn:`."""
    row = conn.execute(
        f"SELECT {', '.join(SETTING_COLUMNS)} FROM user_settings WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    settings = dict(DEFAULTS)
    if row:
        for column in SETTING_COLUMNS:
            if row[column] is None:
                continue                                  # keep the default
            settings[column] = bool(row[column]) if column in FLAGS else row[column]
    return settings


def current_settings():
    """Settings of whoever is signed in (cached for this request).
    Signed out -> the defaults. Used by the HTML pages and by format_date()"""
    if "_settings" not in g:
        user = getattr(g, "user", None) or current_user()
        if user is None:
            g._settings = dict(DEFAULTS)
        else:
            with db() as conn:
                g._settings = get_settings(conn, user["user_id"])
    return g._settings


def format_date(value, date_format=None):
    """Show a stored date ('2026-11-20' or '2026-11-20 18:25:31') in the user's chosen
    format. Returns "" for an empty value

    Dates are ALWAYS stored as YYYY-MM-DD; only the display changes
      In a template:   {{ some_date | fmt_date }}
      In Python:       format_date(row["expense_date"], settings["date_format"])
    Any new endpoint that sends dates meant for display should use this so it
    follows the user's setting
    """
    if not value:
        return ""
    date_format = date_format or current_settings()["date_format"]
    text = str(value)
    try:
        if len(text) > 10:
            # A timestamp ('2026-11-20 18:25:31') comes from SQLite's datetime('now'),
            # which is UTC. Show it on the computer's local day, otherwise in the US
            # evening it would already show tomorrow's date. (Testing Website fix)
            day = (datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
                   .replace(tzinfo=timezone.utc).astimezone())
        else:
            day = datetime.strptime(text[:10], "%Y-%m-%d")
    except ValueError:
        try:
            day = datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            return text
    return day.strftime(DATE_FORMATS.get(date_format, DATE_FORMATS[DEFAULTS["date_format"]]))


def settings_options_for_templates():
    """The dropdown choices (same as OPTIONS). The HTML pages use {{ settings.options }}"""
    return OPTIONS


def _settings_json(settings):
    return {
        **settings,
        "language_label": LANGUAGES.get(settings["language"], settings["language"]),
        "week_start_label": settings["week_start"].capitalize(),
        # The same values under the names the React pages use
        "week_starts_on": settings["week_start"].capitalize(),
    }


# ============
# Endpoints
# ============
@settings_bp.get("")
@login_required
def read_settings():
    with db() as conn:
        settings = get_settings(conn, g.user["user_id"])
    return jsonify(settings=_settings_json(settings), options=OPTIONS)


@settings_bp.route("", methods=["PUT", "PATCH"])
@login_required
def update_settings():
    data = json_body()
    changes = {}
    for setting, (names, accepted, message) in SETTING_FIELDS.items():
        if any(name in data for name in names):
            value = pick(data, *names, default=None)
            stored = accepted.get(value.strip().lower()) if isinstance(value, str) else None
            if stored is None:
                return jsonify(error=message), 400
            changes[setting] = stored
    for flag in FLAGS:                       # on/off switches must be true or false
        camel = _camel(flag)
        if flag in data or camel in data:
            value = pick(data, flag, camel)
            if not isinstance(value, bool):
                return jsonify(error=f"{flag} must be true or false."), 400
            changes[flag] = value
    if not changes:
        return jsonify(error="Nothing to update."), 400

    with db() as conn:
        new = {**get_settings(conn, g.user["user_id"]), **changes}
        # "Upsert": create the user's row the first time, update it afterwards.
        # Column names come from the fixed SETTING_COLUMNS list, never from the user.
        columns = ", ".join(SETTING_COLUMNS)
        marks = ", ".join("?" for _ in SETTING_COLUMNS)
        updates = ", ".join(f"{c} = excluded.{c}" for c in SETTING_COLUMNS)
        conn.execute(
            f"INSERT INTO user_settings (user_id, {columns}) VALUES (?, {marks})"
            f" ON CONFLICT(user_id) DO UPDATE SET {updates}",
            (g.user["user_id"], *(int(new[c]) if c in FLAGS else new[c] for c in SETTING_COLUMNS)),
        )
    g.pop("_settings", None)   # forget the cached copy so the rest of this request sees the change
    return jsonify(settings=_settings_json(new), options=OPTIONS)
