"""Rules for the values users type in, shared by auth.py and profile_routes.py

Every validate_* function returns a pair:  (clean_value, error_message)
  - on success  -> (value ready to save, None)
  - on a problem -> (None, "text the user will see")
Optional fields (phone, birthday, address...) treat a blank value as "clear it"
and return (None, None)

To change a rule (for example allow 11-digit phone numbers), change it here once
"""

import base64
import binascii
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# ---- limits you may want to change --------
MIN_PASSWORD_LENGTH = 8
PHONE_DIGITS = 10   # US number basically
ZIP_DIGITS = 5
MAX_TRACKED_ACCOUNTS = 5     # cards/accounts one user can track (the database trigger enforces it too)
MAX_EXPENSE_DOLLARS = 1_000_000
MAX_BALANCE_DOLLARS = 100_000_000

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
# Street / city / state: letters (accents are fine), numbers, spaces and  . , # ' / -
TEXT_PATTERN = re.compile(r"^[\w\s.,#'\u2019/\-]+$")


def pick(data, *names, default=None):
    """Value of the first key in `names` found in `data` (a dict).

    Lets the front end use either style of name, e.g. pick(data, "first_name", "firstName").
    """
    for name in names:
        if name in data:
            return data[name]
    return default


# ---- required fields ------
def validate_name(value, label):
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        return None, f"{label} is required."
    if len(value) > 50:
        return None, f"{label} is too long."
    return value, None


def validate_email(value):
    value = value.strip().lower() if isinstance(value, str) else ""   # saved lowercase
    if not EMAIL_PATTERN.match(value):
        return None, "Please enter a valid email address."
    return value, None


def validate_password(value):
    value = value if isinstance(value, str) else ""
    if len(value) < MIN_PASSWORD_LENGTH:
        return None, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    return value, None


# ---- optional profile fields --------
def validate_text(value, label, max_len):
    """Street address / city / state: letters and numbers (plus basic punctuation)."""
    value = str(value).strip() if value is not None else ""
    if not value:
        return None, None
    if len(value) > max_len:
        return None, f"{label} is too long."
    if not TEXT_PATTERN.match(value):
        return None, f"{label} can only use letters, numbers and basic punctuation."
    return value, None


def validate_phone(value):
    """Numbers only. Spaces, dashes, dots and brackets the user typed are dropped,
    so '(555) 123-4567' is saved as '5555551234'."""
    raw = str(value).strip() if value is not None else ""
    if not raw:
        return None, None
    digits = re.sub(r"[\s().+\-]", "", raw)
    if not re.fullmatch(r"[0-9]+", digits) or len(digits) != PHONE_DIGITS:
        return None, f"Phone number must be {PHONE_DIGITS} digits."
    return digits, None


def validate_zip(value):
    """Numbers only. Kept as text so a ZIP like 02134 keeps its leading 0."""
    raw = str(value).strip() if value is not None else ""
    if not raw:
        return None, None
    if not re.fullmatch(rf"[0-9]{{{ZIP_DIGITS}}}", raw):
        return None, f"ZIP code must be {ZIP_DIGITS} digits."
    return raw, None


def validate_birthday(value):
    """Expects YYYY-MM-DD (what a date picker sends). Must be a real date, not in the future."""
    raw = str(value).strip() if value is not None else ""
    if not raw:
        return None, None
    try:
        day = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None, "Birthday must be a valid date (YYYY-MM-DD)."
    if day > date.today() or day.year < 1900:
        return None, "Birthday is not a valid date."
    return day.isoformat(), None


# ---- money, titles and dates (expenses, cards and accounts) -------------------
def validate_money(value, label="Amount", *, allow_zero=False, optional=False,
                   max_dollars=MAX_EXPENSE_DOLLARS):
    """Dollars typed by a person -> whole cents (an int).

    Accepts 12, 12.5, "12.50", "$1,200.50". At most 2 decimal places, never negative,
    never NaN. Blank is fine only when optional=True (returns (None, None)).
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return (None, None) if optional else (None, f"{label} is required.")
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None, f"{label} must be a number."
    text = str(value).strip().replace(",", "")
    if text.startswith("$"):
        text = text[1:]
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None, f"{label} must be a number."
    if not amount.is_finite():
        return None, f"{label} must be a number."
    if amount < 0 or (amount == 0 and not allow_zero):
        return None, f"{label} must be more than 0." if not allow_zero else f"{label} cannot be negative."
    if amount > max_dollars:
        return None, f"{label} is too large."
    if amount != amount.quantize(Decimal("0.01")):
        return None, f"{label} can have at most 2 decimal places."
    return int(amount * 100), None


def validate_title(value, label="Title", max_len=100):
    """Required short text. Any characters are fine (Coffee & bagel), it is only length-checked."""
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        return None, f"{label} is required."
    if len(value) > max_len:
        return None, f"{label} is too long (max {max_len} characters)."
    if any(ord(ch) < 32 for ch in value):
        return None, f"{label} has characters that are not allowed."
    return value, None


def validate_description(value, max_len=500):
    """Optional longer note. Blank -> (None, None). New lines are allowed."""
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "Description must be text."
    value = value.strip()
    if not value:
        return None, None
    if len(value) > max_len:
        return None, f"Description is too long (max {max_len} characters)."
    return value, None


def validate_iso_date(value, label="Date", *, allow_future=False):
    """YYYY-MM-DD. Returns (iso_text, None). Blank/None -> (None, None) so the caller can default it."""
    raw = str(value).strip() if value is not None else ""
    if not raw:
        return None, None
    try:
        day = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None, f"{label} must be a valid date (YYYY-MM-DD)."
    if day.year < 1900 or (not allow_future and day > date.today()):
        return None, f"{label} is not a valid date."
    return day.isoformat(), None


def validate_last4(value):
    """Optional. Exactly the LAST FOUR digits of a card/account, never the whole number.

    A longer number is rejected on purpose: this app must not store full card numbers.
    """
    raw = str(value).strip() if value is not None else ""
    if not raw:
        return None, None
    if re.fullmatch(r"[0-9]{4}", raw):
        return raw, None
    if re.fullmatch(r"[0-9 \-]{5,}", raw):
        return None, "Enter only the last 4 digits. Never enter your full card number."
    return None, "Last 4 digits must be exactly 4 numbers."


# ---- expense categories (the nine on the Expenses page and in budget plans) ------
# The order here is the order of the Dashboard budget editor and the Expenses dropdown.
# To add or rename one: change this list (and the same list in the React pages),
# nothing else needs to change. "Rent / Mortgage" is written with spaces on purpose,
# exactly as the React pages show it.
EXPENSE_CATEGORIES = [
    "Groceries",
    "Dining",
    "Rent / Mortgage",
    "Utilities",
    "Car",
    "Credit Card",
    "Shopping",
    "Entertainment",
    "Other",
]
# Other spellings that are accepted and turned into the names above
_CATEGORY_ALIASES = {
    "rent/mortgage": "Rent / Mortgage", "rent": "Rent / Mortgage", "mortgage": "Rent / Mortgage",
    "credit cards": "Credit Card", "creditcard": "Credit Card",
}
_CATEGORY_LOOKUP = {name.lower(): name for name in EXPENSE_CATEGORIES}
_CATEGORY_LOOKUP.update(_CATEGORY_ALIASES)


def validate_category(value):
    """One of the nine EXPENSE_CATEGORIES (any capitalization). Required.
    Returns (the exact name, None) or (None, "message")."""
    text = " ".join(value.split()).lower() if isinstance(value, str) else ""
    if not text:
        return None, "Category is required."
    name = _CATEGORY_LOOKUP.get(text)
    if name is None:
        return None, "Category must be one of: " + ", ".join(EXPENSE_CATEGORIES) + "."
    return name, None


# ---- profile photo -------------------------------------------------------------
MAX_PHOTO_CHARS = 500_000        # size of the data URL text (about 370 KB of picture)
_PHOTO_PATTERN = re.compile(r"^data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+)$")
_PHOTO_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")     # PNG and JPEG file starts


def validate_photo(value):
    """The profile picture as a data URL, e.g. 'data:image/png;base64,iVBOR...'
    (what the browser makes from a picked file). Only JPG and PNG.
    Blank / None -> (None, None), which removes the picture (the initial shows again)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None
    if not isinstance(value, str):
        return None, "Photo must be a JPG or PNG picture."
    value = value.strip()
    if len(value) > MAX_PHOTO_CHARS:
        return None, "That picture is too large. Please choose a smaller one."
    match = _PHOTO_PATTERN.match(value)
    if not match:
        return None, "Photo must be a JPG or PNG picture."
    try:
        raw = base64.b64decode(match.group(2), validate=True)
    except (binascii.Error, ValueError):
        return None, "Photo must be a JPG or PNG picture."
    if not raw.startswith(_PHOTO_SIGNATURES):     # the bytes must really be a PNG/JPEG
        return None, "Photo must be a JPG or PNG picture."
    return value, None


ACCOUNT_KINDS = {                 # value saved -> label shown
    "credit_card": "Credit card",
    "checking": "Checking account",
    "savings": "Savings account",
}
_KIND_ALIASES = {
    "credit": "credit_card", "credit card": "credit_card", "creditcard": "credit_card",
    "card": "credit_card", "checking account": "checking", "savings account": "savings",
}


def validate_account_kind(value):
    text = value.strip().lower().replace("-", "_") if isinstance(value, str) else ""
    text = _KIND_ALIASES.get(text, text.replace(" ", "_"))
    if text not in ACCOUNT_KINDS:
        return None, "Type must be credit_card, checking or savings."
    return text, None
