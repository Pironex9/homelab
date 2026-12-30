import pytest

from app import cli, config
from app.db import Database
from app.models import User


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("KOZOS_UT_DATA", str(tmp_path))
    monkeypatch.setenv("KOZOS_UT_SECRET_KEY", "x")
    monkeypatch.setenv("KOZOS_UT_API_TOKEN", "x")
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "hosszu-jelszo-1")
    return Database(config.load().db_path)


def _user(db, username):
    with db.session() as s:
        return s.query(User).filter_by(username=username).one()


def test_create_user_with_a_car(env):
    cli.create_user("anna", "Anna", "petrol")
    assert _user(env, "anna").car == "petrol"


def test_duplicate_username_exits(env):
    cli.create_user("anna", "Anna", "petrol")
    with pytest.raises(SystemExit, match="already exists"):
        cli.create_user("anna", "Anna", "electric")


def test_second_user_with_the_same_car_is_refused(env):
    cli.create_user("anna", "Anna", "petrol")
    with pytest.raises(SystemExit, match="petrol car already"):
        cli.create_user("bela", "Béla", "petrol")


def test_bad_car_exits(env):
    with pytest.raises(SystemExit):
        cli.create_user("x", "X", "diesel")


def test_short_password_exits(env, monkeypatch):
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": "hetbetu")
    with pytest.raises(SystemExit):
        cli.create_user("anna", "Anna", "petrol")


def test_reset_password_clears_lock(env):
    cli.create_user("anna", "Anna", "petrol")
    with env.session() as s:
        u = s.query(User).filter_by(username="anna").one()
        u.failed_logins = 5
        u.locked_until = "2999-01-01T00:00:00+00:00"
    cli.reset_password("anna")
    user = _user(env, "anna")
    assert user.failed_logins == 0 and user.locked_until is None
