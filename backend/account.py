import re
import sqlite3
from datetime import date
from functools import wraps

from flask import Blueprint, g, jsonify

from backend.auth import EMAIL_PATTERN, _json_body, current_user, db

account_bp = Blueprint("account", __name__, url_prefix="/api")

# Longest value accepted for each free-text profile field.
PROFILE_TEXT_LIMITS = {
    "first_name": 100,
    "last_name": 100,
    "email": 254,
    "phone": 30,
    "street": 200,
    "city": 100,
    "state": 100,
    "zip": 20,
}
# The browser shrinks photos to 256x256 before sending, which is ~20-60 KB.
MAX_PHOTO_CHARS = 500_000
PHOTO_PATTERN = re.compile(r"^data:image/(png|jpeg|webp|gif);base64,[A-Za-z0-9+/]+=*$")

SETTING_CHOICES = {
    "language": ("English (US)", "English (UK)"),
    "date_format": ("MM/DD/YYYY", "DD/MM/YYYY", "YYYY-MM-DD"),
    "week_starts_on": ("Sunday", "Monday"),
}
SETTING_FLAGS = ("email_notifications", "budget_alerts")
DEFAULT_SETTINGS = {
    "language": "English (US)",
    "date_format": "MM/DD/YYYY",
    "week_starts_on": "Sunday",
    "email_notifications": True,
    "budget_alerts": True,
}


def login_required(view):
    """Reject the request with 401 unless someone is signed in."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify(error="Not signed in."), 401
        g.user = user
        return view(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def _load_profile(conn, user_id):
    row = conn.execute(
        """
        SELECT u.email, u.first_name, u.last_name, u.created_at,
               p.phone, p.birthday, p.street, p.city, p.state, p.zip, p.photo
          FROM users u
          LEFT JOIN user_profiles p ON p.user_id = u.user_id
         WHERE u.user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return {
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "email": row["email"],
        "phone": row["phone"] or "",
        "birthday": row["birthday"] or "",
        "street": row["street"] or "",
        "city": row["city"] or "",
        "state": row["state"] or "",
        "zip": row["zip"] or "",
        "photo": row["photo"],
        "member_since": row["created_at"],
    }


def _clean_profile(data):
    """Return (values, None) if the input is valid, else (None, error message)."""
    values = {}
    for field, limit in PROFILE_TEXT_LIMITS.items():
        value = data.get(field, "")
        if value is None:
            value = ""
        if not isinstance(value, str):
            return None, f"{field.replace('_', ' ').capitalize()} must be text."
        value = value.strip()
        if len(value) > limit:
            label = field.replace("_", " ").capitalize()
            return None, f"{label} must be {limit} characters or fewer."
        values[field] = value

    if not values["first_name"] or not values["last_name"]:
        return None, "First name and last name are required."
    values["email"] = values["email"].lower()
    if not EMAIL_PATTERN.match(values["email"]):
        return None, "Enter a valid email address."

    birthday = data.get("birthday") or ""
    if not isinstance(birthday, str):
        return None, "Enter a valid birthday."
    birthday = birthday.strip()
    if birthday:
        try:
            parsed = date.fromisoformat(birthday)
        except ValueError:
            return None, "Enter a valid birthday."
        if parsed > date.today() or parsed.year < 1900:
            return None, "Enter a valid birthday."
        values["birthday"] = parsed.isoformat()
    else:
        values["birthday"] = None

    photo = data.get("photo")
    if photo is not None:
        if (
            not isinstance(photo, str)
            or len(photo) > MAX_PHOTO_CHARS
            or not PHOTO_PATTERN.match(photo)
        ):
            return None, "The photo could not be saved. Try a smaller image."
    values["photo"] = photo

    return values, None


@account_bp.get("/profile")
@login_required
def get_profile():
    with db() as conn:
        return jsonify(profile=_load_profile(conn, g.user["user_id"]))


@account_bp.put("/profile")
@login_required
def update_profile():
    values, error = _clean_profile(_json_body())
    if error:
        return jsonify(error=error), 400

    user_id = g.user["user_id"]
    try:
        with db() as conn:
            conn.execute(
                "UPDATE users SET first_name = ?, last_name = ?, email = ?"
                " WHERE user_id = ?",
                (values["first_name"], values["last_name"], values["email"], user_id),
            )
            conn.execute(
                """
                INSERT INTO user_profiles
                       (user_id, phone, birthday, street, city, state, zip, photo)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (user_id) DO UPDATE SET
                       phone = excluded.phone,
                       birthday = excluded.birthday,
                       street = excluded.street,
                       city = excluded.city,
                       state = excluded.state,
                       zip = excluded.zip,
                       photo = excluded.photo,
                       updated_at = datetime('now')
                """,
                (
                    user_id, values["phone"], values["birthday"], values["street"],
                    values["city"], values["state"], values["zip"], values["photo"],
                ),
            )
            profile = _load_profile(conn, user_id)
    except sqlite3.IntegrityError:
        return jsonify(error="An account with that email already exists."), 409

    return jsonify(profile=profile)


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def _load_settings(conn, user_id):
    row = conn.execute(
        "SELECT * FROM user_settings WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return dict(DEFAULT_SETTINGS)
    settings = {name: row[name] for name in SETTING_CHOICES}
    settings.update({name: bool(row[name]) for name in SETTING_FLAGS})
    return settings


@account_bp.get("/settings")
@login_required
def get_settings():
    with db() as conn:
        return jsonify(settings=_load_settings(conn, g.user["user_id"]))


@account_bp.put("/settings")
@login_required
def update_settings():
    data = _json_body()
    known = set(SETTING_CHOICES) | set(SETTING_FLAGS)
    unknown = set(data) - known
    if unknown:
        return jsonify(error=f"Unknown setting: {sorted(unknown)[0]}."), 400

    for name, choices in SETTING_CHOICES.items():
        if name in data and data[name] not in choices:
            return jsonify(error=f"Invalid value for {name}."), 400
    for name in SETTING_FLAGS:
        if name in data and not isinstance(data[name], bool):
            return jsonify(error=f"{name} must be true or false."), 400

    user_id = g.user["user_id"]
    with db() as conn:
        # Merge the changes into the current settings (or the defaults).
        settings = {**_load_settings(conn, user_id), **data}
        conn.execute(
            """
            INSERT INTO user_settings
                   (user_id, language, date_format, week_starts_on,
                    email_notifications, budget_alerts)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id) DO UPDATE SET
                   language = excluded.language,
                   date_format = excluded.date_format,
                   week_starts_on = excluded.week_starts_on,
                   email_notifications = excluded.email_notifications,
                   budget_alerts = excluded.budget_alerts,
                   updated_at = datetime('now')
            """,
            (
                user_id, settings["language"], settings["date_format"],
                settings["week_starts_on"], int(settings["email_notifications"]),
                int(settings["budget_alerts"]),
            ),
        )
        settings = _load_settings(conn, user_id)

    return jsonify(settings=settings)
