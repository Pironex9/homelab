import pytest

from app.models import Refuel
from app.services import days, months, rates
from tests.helpers import D, add_days, pay_january, user

TODAY = "2027-01-31"


def january(s, today=TODAY):
    return months.state(s, "2027-01", today)


def item(s, amount, debtor, form_id):
    return days.add_extra(s, user(s, "petrol"), form_id, "2027-01-20", amount,
                          user(s, debtor).id, "egyirányú nap", TODAY)


def test_balance(s):
    add_days(s, d18="petrol", d19="petrol", d20="petrol",
             d21="electric", d22="electric", d25="none")
    m = january(s)
    assert (m.petrol_days, m.petrol_day_minor) == (3, 336)
    assert (m.electric_days, m.electric_day_minor) == (2, 271)
    assert m.balance_minor == 466
    assert (m.paid, m.ended) == (False, False)


def test_extras_are_signed(s):
    add_days(s, d18="petrol", d19="petrol", d20="petrol", d21="electric", d22="electric")
    item(s, 200, "electric", "f1")
    assert january(s).balance_minor == 666
    wrong = item(s, 500, "petrol", "f2")
    assert january(s).balance_minor == 166
    days.delete_extra(s, user(s, "electric"), wrong.id)
    assert january(s).balance_minor == 666


def test_balance_can_turn_negative(s):
    add_days(s, d18="petrol", d19="electric", d20="electric")
    assert january(s).balance_minor == -206


def test_a_month_ends_with_its_last_day(s):
    assert january(s, "2027-01-31").ended is False
    assert january(s, "2027-02-01").ended is True


def test_correcting_a_refuel_moves_an_unpaid_month(s):
    add_days(s, d18="petrol")
    s.query(Refuel).filter_by(odometer=85323).one().total_minor = 9199
    s.flush()
    assert january(s).balance_minor == 366   # 16292 / 1323 + 6, times 20


def test_a_deleted_refuel_does_not_count(s):
    add_days(s, d18="petrol")
    s.query(Refuel).filter_by(odometer=85323).one().deleted_at = "2027-01-02T00:00:00Z"
    s.flush()
    assert january(s).balance_minor == 337   # 7093 / 655 + 6, times 20


def test_paid_month_comes_from_the_record(s):
    add_days(s, d18="petrol")
    pay_january(s)
    rates.set_rate(s, user(s, "petrol"), "wear", D("9"), "2027-01")
    m = january(s)
    assert (m.paid, m.balance_minor, m.petrol_days) == (True, 466, 3)


def test_open_balance_adds_unpaid_months(s):
    add_days(s, d18="petrol", d19="petrol")
    days.set_day(s, user(s, "petrol"), "2027-02-01", "petrol", "2027-02-01")
    assert [m.month for m in months.open_months(s, "2027-02-01")] == ["2027-01", "2027-02"]
    assert months.open_balance(s, "2027-02-01") == 3 * 336
    pay_january(s)
    assert [m.month for m in months.open_months(s, "2027-02-01")] == ["2027-02"]
    assert months.open_balance(s, "2027-02-01") == 336


def test_a_missing_setting_gives_no_amount(s):
    from app.models import Rate
    s.query(Rate).filter_by(key="shared_km").delete()
    add_days(s, d18="petrol")
    with pytest.raises(rates.Missing):
        january(s)
    with pytest.raises(rates.Missing):
        months.open_balance(s, TODAY)
