import pytest
from app import config


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("KOZOS_UT_SECRET_KEY", "key")
    monkeypatch.setenv("KOZOS_UT_API_TOKEN", "token")
    monkeypatch.setenv("KOZOS_UT_DATA", str(tmp_path))
    monkeypatch.delenv("KOZOS_UT_START_DATE", raising=False)
    return monkeypatch


@pytest.mark.parametrize("name", ["KOZOS_UT_SECRET_KEY", "KOZOS_UT_API_TOKEN"])
def test_a_blank_secret_or_token_stops_the_start(env, name):
    """docker compose always sets the variable, so absent is not the failure
    mode that happens in practice: empty is."""
    env.setenv(name, "")
    with pytest.raises(RuntimeError, match=name):
        config.load()


def test_loads_with_the_defaults(env, tmp_path):
    s = config.load()
    assert s.db_path == tmp_path / "db.sqlite"
    assert s.backup_dir == tmp_path / "backup"
    assert s.api_token == "token"
    assert s.https_only is True
    assert s.start_date == "2027-01-15"


def test_a_malformed_start_date_stops_the_start(env):
    env.setenv("KOZOS_UT_START_DATE", "2027.01.15")
    with pytest.raises(ValueError):
        config.load()
