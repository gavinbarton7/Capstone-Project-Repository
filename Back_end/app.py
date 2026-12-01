"""Cache Money backend: starts the server and plugs the other files together.

HOW THE BACKEND IS SPLIT (one job per file)
    app.py              creates the app, registers the pieces, runs it
    db_connection.py    finds + creates the SQLite database; with db as connection
    validation.py       for names, email, password, phone, ZIP, birthday
    auth.py             sign up / log in / log out / "who am I?" + @login_required
    profile_routes.py   profile details, email change, password, delete account
    settings_routes.py  language, date format, week start (+ format_date helper)
    budget_routes.py    budget plans (the older list-of-items style, /api/budgets)
    dashboard_routes.py the Dashboard numbers + the monthly budget plan (/api/dashboard, /api/budget)
    accounts_routes.py  the cards & accounts a person tracks (max 5), Expenses + Profile pages
    expense_routes.py   expenses: from the bank (Plaid) and added by hand (cash)
    investment_routes.py  top 5 ETFs + top 5 mutual funds (prices come from market_data.py)
    market_data.py      which funds count as top, and the once-a-day price lookup
    plaid_routes.py     bank connection through Plaid (optional: needs plaid-python + keys)
    plaid_sync.py       saves what Plaid returns: accounts and transactions
    pages.py            the plain HTML pages in /templates (optional)
    spa.py              serves the BUILT React site from this server (optional)
    schema.sql          the database tables

THREE WAYS TO RUN IT (same code, nothing to switch by hand)
THIS IS SO I (ANTONIO) CAN RUN IT WITHOUT USING FRONT END TOO
OTHERS ARE FREE TO USE THIS WITH OR WITHOUT FRONT END
    With the React frontend:   python backend/app.py      (API on port 8000;
                               the Vite dev server forwards /api/... to it)
    Backend only:              python app.py     then open http://127.0.0.1:8000
                               (serves the HTML pages from /templates)
    One server, React built:   cd frontend && npm run build, then python backend/app.py
                               -> http://127.0.0.1:8000 shows the real React site
                               (needs frontend/dist; see spa.py. No npm run dev needed)
    To run with the pages turned off:  set SERVE_HTML_PAGES=0

SETTINGS (environment variables, all optional)
    PORT=8000              port to listen on (the frontend's vite.config.js expects 8000)
    FLASK_DEBUG=0          turn off auto-restart / debug mode (default is on)
    SERVE_HTML_PAGES=0|1   force the HTML pages off/on (default: on if /templates exists)
    SERVE_FRONTEND=0       do not serve a built React site even if frontend/dist exists
    FRONTEND_DIST=path     the built React folder, when it is somewhere else
    CACHE_MONEY_DB=path    use a different database file
    COOKIE_SECURE=1        mark the sign-in cookie HTTPS-only (use when deployed)
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The files in this folder import each other by plain name (from auth import ...)
# Putting the folder on the path makes that work however the app is started
# (python app.py, python backend/app.py, flask run, or tests)
sys.path.insert(0, str(HERE))

from flask import Flask, jsonify  

from accounts_routes import accounts_bp  # noqa: E402
from auth import auth_bp  # noqa: E402
from budget_routes import budgets_bp  # noqa: E402
from dashboard_routes import dashboard_bp  # noqa: E402
from db_connection import database_path, init_db  # noqa: E402
from expense_routes import expenses_bp  # noqa: E402
from investment_routes import holdings_bp, investments_bp  # noqa: E402
from profile_routes import profile_bp  # noqa: E402
from settings_routes import settings_bp  # noqa: E402
from spa import find_frontend_dist, register_frontend  # noqa: E402


def pages_enabled(frontend_dist=None):
    """Serve the HTML pages? An explicit SERVE_HTML_PAGES wins. Otherwise yes if /templates
    exists, unless a built React site is being served (then that site is the front end)."""
    setting = os.environ.get("SERVE_HTML_PAGES")
    if setting is not None:
        return setting == "1"
    if frontend_dist is not None:
        return False
    return (HERE / "templates").is_dir()


def create_app():
    app = Flask(__name__)

    # When someone edits a file in /templates or /static the change shows up on the
    # next refresh, with no restart and no caching
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

    init_db()   # creates the database file / missing tables / missing columns

    # ---- the JSON API (always on) ----
    app.register_blueprint(auth_bp)       # /api/auth/...
    app.register_blueprint(profile_bp)    # /api/profile...
    app.register_blueprint(settings_bp)   # /api/settings
    app.register_blueprint(budgets_bp)    # /api/budgets...
    app.register_blueprint(accounts_bp)   # /api/accounts...
    app.register_blueprint(expenses_bp)   # /api/expenses...
    app.register_blueprint(investments_bp)  # /api/investments/top-funds
    app.register_blueprint(holdings_bp)     # /api/plaid/investments (own holdings)
    app.register_blueprint(dashboard_bp)    # /api/dashboard, /api/budget

    # ---- Plaid (only if its file and packages are there) ----
    # Needs plaid_routes.py next to this file and `pip install plaid-python python-dotenv`.
    # Without them this is simply skipped: cards and cash expenses still work, only the
    # "Connect bank" button is unavailable.
    app.config["PLAID_ENABLED"] = False
    try:
        from plaid_routes import plaid_bp
        app.register_blueprint(plaid_bp, url_prefix="/api/plaid")   # /api/plaid/...
        app.config["PLAID_ENABLED"] = True
    except ImportError as reason:
        app.config["PLAID_NOTE"] = str(reason)

    # ---- the HTML pages (optional) ----
    frontend_dist = find_frontend_dist()
    app.config["PAGES_ENABLED"] = pages_enabled(frontend_dist)
    if app.config["PAGES_ENABLED"]:
        from pages import pages_bp
        app.register_blueprint(pages_bp)

    @app.get("/api/health")
    def health():
        """Quick check that the server is running."""
        return jsonify(status="ok", service="cache-money-api")

    # ---- the built React site (optional, see spa.py) ----
    # Registered last so it can never hide an /api route. Not used together with the HTML pages.
    app.config["FRONTEND_DIST"] = None
    if frontend_dist is not None and not app.config["PAGES_ENABLED"]:
        register_frontend(app, frontend_dist)
        app.config["FRONTEND_DIST"] = str(frontend_dist)

    # Errors are always JSON so the frontend can read the message
    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Not found."), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify(error="Method not allowed."), 405

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify(error="Something went wrong. Please try again."), 500

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app = create_app()
    # With the auto-restart on, Flask runs this file twice; only print the summary once
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        print(f"Database:   {database_path()}")
        print(f"API:        http://127.0.0.1:{port}/api/health")
        if app.config["FRONTEND_DIST"]:
            print(f"React site: http://127.0.0.1:{port}/   (built site from {app.config['FRONTEND_DIST']})")
        elif app.config["PAGES_ENABLED"]:
            print(f"HTML pages: http://127.0.0.1:{port}/   (sign up, log in, dashboard, ...)")
        else:
            print("HTML pages: off (API only)")
        if not app.config["PLAID_ENABLED"]:
            print(f"Plaid:      off ({app.config.get('PLAID_NOTE', 'plaid_routes.py not found')})")
    app.run(port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
