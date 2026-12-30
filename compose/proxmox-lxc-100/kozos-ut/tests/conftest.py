import importlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

PASSWORD = "jelszo-tesztre"
TOKEN = "test-api-token"


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.sqlite"


@pytest.fixture
def s(db_path, tmp_path):
    """One open session on a migrated database with both users, all six
    settings and the December fill-ups. For service tests."""
    from app import migrate
    from app.db import Database
    from tests import helpers
    migrate.run(db_path, backup_dir=tmp_path / "backup")
    with Database(db_path).session() as session:
        helpers.add_users(session)
        helpers.add_rates(session)
        helpers.add_fills(session)
        yield session


@pytest.fixture
def on(monkeypatch):
    """on("2027-01-20") makes that the local date for the rest of the test."""
    from app import clock

    def _set(day):
        monkeypatch.setattr(clock, "today", lambda: day)
    return _set


@pytest.fixture
def _app(tmp_path, monkeypatch):
    """The real app, reloaded on a throwaway database.

    app.main reads the environment at import, so the reload has to come after
    monkeypatch.
    """
    from app import security
    from app.models import User

    monkeypatch.setenv("KOZOS_UT_DATA", str(tmp_path))
    monkeypatch.setenv("KOZOS_UT_SECRET_KEY", "test-secret-key")
    monkeypatch.setenv("KOZOS_UT_API_TOKEN", TOKEN)
    monkeypatch.setenv("KOZOS_UT_HTTPS_ONLY", "0")   # TestClient speaks http
    monkeypatch.setenv("KOZOS_UT_START_DATE", "2027-01-15")
    import app.main
    importlib.reload(app.main)

    # Test-only routes: the guards need somewhere to guard.
    @app.main.app.get("/_guarded")
    def _guarded(user: User = Depends(security.require_user)):
        return {"name": user.name}

    @app.main.app.get("/_petrol")
    def _petrol(user: User = Depends(security.require_petrol)):
        return {"name": user.name}

    return app.main.app


def _seed(app, username, name, car):
    from app import security
    from app.models import User
    with app.state.db.session() as s:
        s.add(User(name=name, username=username, car=car,
                   password_hash=security.hash_password(PASSWORD)))


def _login(app, username):
    c = TestClient(app, follow_redirects=False)   # own cookie jar
    c.post("/login", data={"username": username, "password": PASSWORD})
    return c


@pytest.fixture
def client(_app):
    """Logged out. Runs lifespan (migrations, engine, templates)."""
    with TestClient(_app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def users(_app):
    """Two users, one app, one database; lifespan stays up for the test."""
    with TestClient(_app):
        _seed(_app, "anna", "Anna", "petrol")
        _seed(_app, "bela", "Béla", "electric")
        yield _app


@pytest.fixture
def petrol(users):
    return _login(users, "anna")


@pytest.fixture
def electric(users):
    return _login(users, "bela")
