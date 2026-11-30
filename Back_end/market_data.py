"""Top funds for the Investments page: which ones, and their latest prices.

HOW IT WORKS
  1. WHICH funds are "top" is a fixed list below (TOP_FUNDS): the 5 largest ETFs and
     the 5 largest mutual funds by assets under management. Those rankings change
     slowly, so they are reviewed by hand (LIST_REVIEWED) instead of fetched (for now)
  2. PRICES are looked up at most ONCE A DAY, the first time someone opens the
     Investments page that day, and saved in the `fund_quotes` table. Everyone else
     that day reads the saved copy.
  3. If the price service cannot be reached (offline, blocked, changed), the page
     still works: it shows the last saved prices, or the built-in SNAPSHOT below,
     and says which one it is showing. A failed lookup is not retried for 30 minutes.

THE PRICE SERVICE
  Yahoo Finance's public "chart" endpoint. It needs no API key and covers ETFs and
  mutual funds, but it is UNOFFICIAL: it can change or block requests, and it is meant
  for personal / school projects. To use a different source, replace fetch_quote()
  (it only has to return {"price", "change_percent", "quote_date"} or None).

Nothing in this file touches Flask. The route is in investment_routes.py.
"""

import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

# ---- the list (edit here) ------------------------------------------------------
TOP_FUNDS = {
    "etfs": [                       # largest US-listed ETFs by assets
        ("VOO", "Vanguard S&P 500 ETF"),
        ("IVV", "iShares Core S&P 500 ETF"),
        ("SPY", "State Street SPDR S&P 500 ETF Trust"),
        ("VTI", "Vanguard Total Stock Market ETF"),
        ("QQQ", "Invesco QQQ Trust"),
    ],
    "mutual_funds": [               # largest no-load mutual funds by assets
        ("VTSAX", "Vanguard Total Stock Market Index Fund Admiral Shares"),
        ("VFIAX", "Vanguard 500 Index Fund Admiral Shares"),
        ("FXAIX", "Fidelity 500 Index Fund"),
        ("VTIAX", "Vanguard Total International Stock Index Fund Admiral Shares"),
        ("VBTLX", "Vanguard Total Bond Market Index Fund Admiral Shares"),
    ],
}
RANKED_BY = "assets under management, largest first"
LIST_REVIEWED = "2026-11-28"        # when a person last checked the rankings above

# ---- built-in snapshot (used until the first live refresh, or when it fails) --------
# ticker -> (price in dollars, change since the previous close in percent)
# Mutual fund values were read from stockanalysis.com on 2026-11-28 (the latest close
# available that day). The ETFs have no snapshot price on purpose: no single trustworthy
# source was available for all five, so they show "-" until a live refresh succeeds
SNAPSHOT_TAKEN = "2026-11-28"
SNAPSHOT = {
    "VTSAX": (182.78, 0.38),
    "VFIAX": (709.96, 0.41),
    "FXAIX": (267.30, 0.41),
    "VTIAX": (44.77, 0.02),
    "VBTLX": (9.29, -0.32),
}

# ---- price service settings ------------------------------------------------------
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=5d&interval=1d"
REQUEST_TIMEOUT = 4            # seconds for one fund
OVERALL_TIMEOUT = 8            # seconds for the whole refresh, so a page never hangs
RETRY_AFTER_FAILURE = 30 * 60  # seconds to wait before trying again after a failed refresh

_refresh_lock = threading.Lock()
_last_failure = 0.0            # time.time() of the last failed refresh


def all_tickers():
    return [ticker for funds in TOP_FUNDS.values() for ticker, _name in funds]


# =============================================================================
# Talking to the price service
# =============================================================================
def parse_yahoo_chart(payload):
    """Yahoo chart JSON -> {"price", "change_percent", "quote_date"}, or None if unusable.

    Uses the series of daily closes: the last one is the latest price (during market
    hours it is the live price) and the one before it is the previous close.
    """
    try:
        result = payload["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        return None
    meta = result.get("meta") or {}
    stamps = result.get("timestamp") or []
    quotes = (result.get("indicators") or {}).get("quote") or [{}]
    closes = (quotes[0] or {}).get("close") or []

    # closes can contain null for days without a price: drop those, keep dates aligned
    points = [(t, c) for t, c in zip(stamps, closes) if isinstance(c, (int, float)) and c > 0]
    if points:
        stamp, price = points[-1]
        previous = points[-2][1] if len(points) >= 2 else meta.get("chartPreviousClose")
    else:
        price, stamp, previous = meta.get("regularMarketPrice"), meta.get("regularMarketTime"), meta.get("chartPreviousClose")

    if not isinstance(price, (int, float)) or price <= 0:
        return None
    change = None
    if isinstance(previous, (int, float)) and previous > 0:
        change = round((price / previous - 1) * 100, 2)

    quote_date = None
    if isinstance(stamp, (int, float)):
        offset = meta.get("gmtoffset") if isinstance(meta.get("gmtoffset"), (int, float)) else 0
        quote_date = datetime.fromtimestamp(stamp + offset, tz=timezone.utc).date().isoformat()
    return {"price": round(price, 2), "change_percent": change, "quote_date": quote_date}


def fetch_quote(ticker, timeout=REQUEST_TIMEOUT):
    """Ask the price service about ONE fund. Raises on network trouble; None if unusable."""
    request = urllib.request.Request(
        YAHOO_URL.format(ticker=ticker), headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_yahoo_chart(json.load(response))


def fetch_quotes(tickers):
    """Fetch several funds at once. Returns {ticker: quote} for the ones that worked.
    Never raises, and gives up after OVERALL_TIMEOUT seconds in total."""
    executor = ThreadPoolExecutor(max_workers=5)
    futures = {executor.submit(fetch_quote, ticker): ticker for ticker in tickers}
    done, _pending = wait(futures, timeout=OVERALL_TIMEOUT)
    executor.shutdown(wait=False, cancel_futures=True)
    quotes = {}
    for future in done:
        try:
            quote = future.result()
        except Exception:        # network error, bad JSON, HTTP 4xx/5xx ... skip this fund
            continue
        if quote:
            quotes[futures[future]] = quote
    return quotes


# =============================================================================
# Saved prices + the once-a-day refresh
# =============================================================================
def _utc_today():
    return datetime.now(timezone.utc).date().isoformat()


def refresh_if_needed(conn, today=None, fetcher=None):
    """Look prices up (and save them) if a fund has none from today yet.
    Returns True if a lookup was attempted. Safe to call on every page view."""
    global _last_failure
    today = today or _utc_today()
    fetcher = fetcher or fetch_quotes

    fresh = {
        row["ticker"]
        for row in conn.execute(
            "SELECT ticker FROM fund_quotes WHERE substr(refreshed_at, 1, 10) = ?", (today,)
        )
    }
    needed = [t for t in all_tickers() if t not in fresh]
    if not needed:
        return False
    if time.time() - _last_failure < RETRY_AFTER_FAILURE:
        return False
    if not _refresh_lock.acquire(blocking=False):      # another request is already doing it
        return False
    try:
        quotes = fetcher(needed)
        for ticker, quote in quotes.items():
            conn.execute(
                "INSERT INTO fund_quotes (ticker, price_cents, change_percent, quote_date, refreshed_at)"
                " VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT(ticker) DO UPDATE SET price_cents = excluded.price_cents,"
                " change_percent = excluded.change_percent, quote_date = excluded.quote_date,"
                " refreshed_at = excluded.refreshed_at",
                (ticker, round(quote["price"] * 100), quote["change_percent"], quote["quote_date"],
                 f"{today} {datetime.now(timezone.utc):%H:%M:%S}"),
            )
        if len(quotes) < len(needed):
            _last_failure = time.time()
        return True
    finally:
        _refresh_lock.release()


def reset_failure_timer():
    """For tests: forget that a refresh failed."""
    global _last_failure
    _last_failure = 0.0


def get_top_funds(conn, today=None, fetcher=None):
    """The data for the Investments page (see investment_routes.py for the JSON shape).

    Refreshes prices first if today's are missing, then reads whatever is saved.
    """
    today = today or _utc_today()
    refresh_if_needed(conn, today, fetcher)

    saved = {row["ticker"]: row for row in conn.execute("SELECT * FROM fund_quotes")}
    sources, newest = set(), None

    def build(rank, ticker, name):
        nonlocal newest
        row = saved.get(ticker)
        if row is not None:
            refreshed = row["refreshed_at"][:10]
            source = "live" if refreshed == today else "cached"
            newest = max(newest or refreshed, refreshed)
            price, change, quote_date = row["price_cents"] / 100, row["change_percent"], row["quote_date"]
        elif ticker in SNAPSHOT:
            source, (price, change), quote_date = "snapshot", SNAPSHOT[ticker], None
        else:
            source, price, change, quote_date = "unavailable", None, None, None
        sources.add(source)
        return {"rank": rank, "ticker": ticker, "name": name, "price": price,
                "change_percent": change, "quote_date": quote_date, "source": source}

    lists = {
        key: [build(i, ticker, name) for i, (ticker, name) in enumerate(funds, start=1)]
        for key, funds in TOP_FUNDS.items()
    }

    if sources == {"live"}:
        overall, message = "live", "Prices refreshed today."
    elif sources == {"cached"}:
        overall, message = "cached", f"Showing prices from {newest}. Today's could not be loaded yet."
    elif sources <= {"snapshot", "unavailable"}:
        overall = "snapshot" if "snapshot" in sources else "unavailable"
        message = (f"Showing the built-in snapshot from {SNAPSHOT_TAKEN}. "
                   "Live prices could not be loaded.")
    else:
        overall, message = "mixed", "Some prices are from earlier days. Live lookup could not finish."
    return {
        **lists,
        "ranked_by": RANKED_BY,
        "list_reviewed": LIST_REVIEWED,
        "source": overall,
        "message": message,
        "updated": newest,
    }
