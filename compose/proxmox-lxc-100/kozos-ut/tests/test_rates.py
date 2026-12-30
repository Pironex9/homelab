import pytest

from app import migrate
from app.db import Database
from app.services import rates
from tests.helpers import D, add_rates, add_users, user


@pytest.fixture
def s(db_path, tmp_path):
    migrate.run(db_path, backup_dir=tmp_path / "backup")
    with Database(db_path).session() as session:
        add_users(session)
        yield session


def wear(s, month):
    return rates.get(s, month)["wear"]


def test_missing_keys_are_named(s):
    with pytest.raises(rates.Missing) as e:
        rates.get(s, "2027-01")
    assert set(e.value.keys) == set(rates.KEYS)
    add_rates(s, skip=("electric_price",))
    assert rates.missing(s) == ["electric_price"]


def test_first_value_applies_to_every_month(s):
    add_rates(s, skip=("wear",))
    rates.set_rate(s, user(s, "petrol"), "wear", D("6"), "2027-01")
    assert wear(s, "2026-12") == wear(s, "2027-05") == 6


def test_rate_from_february_leaves_january_alone(s):
    add_rates(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("8"), "2027-02")
    assert wear(s, "2027-01") == 6
    assert wear(s, "2027-02") == wear(s, "2027-07") == 8


def test_setting_the_same_month_twice_keeps_the_last(s):
    add_rates(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("8"), "2027-02")
    rates.set_rate(s, user(s, "petrol"), "wear", D("7.5"), "2027-02")
    assert wear(s, "2027-02") == D("7.5")


def test_correcting_only_january_leaves_february_alone(s):
    add_rates(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("8"), "2027-01", only=True)
    assert [wear(s, m) for m in ("2026-12", "2027-01", "2027-02")] == [6, 8, 6]


def test_correcting_december_crosses_the_year(s):
    add_rates(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("8"), "2026-12", only=True)
    assert [wear(s, m) for m in ("2026-11", "2026-12", "2027-01")] == [6, 8, 6]


def test_correcting_a_month_keeps_a_later_row(s):
    add_rates(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("9"), "2027-02")
    rates.set_rate(s, user(s, "petrol"), "wear", D("8"), "2027-01", only=True)
    assert [wear(s, m) for m in ("2027-01", "2027-02")] == [8, 9]


def test_who_may_set_what(s):
    petrol, electric = user(s, "petrol"), user(s, "electric")
    # nobody waits for the colleague on day one: an empty value is open
    rates.set_rate(s, petrol, "electric_use", D("19"), "2027-01")
    with pytest.raises(rates.NotAllowed):
        rates.set_rate(s, petrol, "electric_use", D("5"), "2027-02")
    rates.set_rate(s, electric, "electric_use", D("18"), "2027-02")
    for key in ("shared_km", "wear", "petrol_use", "petrol_price"):
        with pytest.raises(rates.NotAllowed):
            rates.set_rate(s, electric, key, D("1"), "2027-01")
        rates.set_rate(s, petrol, key, D("1"), "2027-01")


def test_unknown_key_is_refused(s):
    with pytest.raises(rates.NotAllowed):
        rates.set_rate(s, user(s, "petrol"), "profit", D("1"), "2027-01")
