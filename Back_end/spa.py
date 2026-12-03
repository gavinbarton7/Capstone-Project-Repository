"""Serve the BUILT React frontend from this same Flask server ("one server" mode).

Why: normally the React app runs on its own port (npm run dev, port 5173) and Vite
forwards /api/... to this backend (port 8000). That is the best way to work. But after

    cd frontend && npm run build        (this makes frontend/dist)

the backend can serve the finished site itself, so ONE command runs everything:

    python Back_end/app.py               ->   http://127.0.0.1:8000

Where it looks for the build (first match wins)
    1. the FRONTEND_DIST environment variable (a folder path)
    2. ../frontend/dist       (the team repo layout: repo/backend + repo/frontend)
    3. ./frontend_dist        (stand-alone folder)
If none exists nothing here is used. SERVE_FRONTEND=0 switches it off even when a build exists.

Every address that is not /api/... gets the React page (index.html) so React Router's
own links (/dashboard, /expenses, ...) also work when the page is reloaded.
"""

import os
from pathlib import Path

from flask import jsonify, send_from_directory

HERE = Path(__file__).resolve().parent


def find_frontend_dist():
    """The folder holding the built React site (with an index.html in it), or None."""
    if os.environ.get("SERVE_FRONTEND") == "0":
        return None
    candidates = []
    if os.environ.get("FRONTEND_DIST"):
        candidates.append(Path(os.environ["FRONTEND_DIST"]))
    candidates += [HERE.parent / "frontend" / "dist", HERE / "frontend_dist"]
    for folder in candidates:
        if (folder / "index.html").is_file():
            return folder.resolve()
    return None


def register_frontend(app, dist):
    """Add the catch-all route that serves the React build from `dist`."""

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def frontend(path):
        if path == "api" or path.startswith("api/"):       # unknown API address: JSON 404
            return jsonify(error="Not found."), 404
        target = (dist / path).resolve()
        # Only files INSIDE the build folder are ever sent (blocks ../ tricks)
        if path and dist in target.parents and target.is_file():
            return send_from_directory(dist, path)
        return send_from_directory(dist, "index.html")
