"""Shared test setup: the developer logs of every test go to a temporary folder, so running
the tests never fills the real logs/ folder with test noise."""

import pytest


@pytest.fixture(autouse=True)
def logs_in_a_temporary_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    # A built React site (frontend/dist) next to this folder must not change what the tests see.
    # The tests about serving the React site set what they need themselves.
    monkeypatch.setenv("SERVE_FRONTEND", "0")
