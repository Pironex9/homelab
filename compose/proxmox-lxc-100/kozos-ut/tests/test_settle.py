import re

import pytest

from app.models import Refuel, Settlement
from app.services import months, rates
from tests.helpers import D, add_days, day, seed, text, user

FIVE = dict(d18="petrol", d19="petrol", d20="petrol", d21="electric", d22="electric")
NOW = "2027-02-01"
JAN = "2027-01"


def settle(s, car="petrol", expected=466, month=JAN, today=NOW):
    return months.settle(s, user(s, car), month, expected, today)


def test_only_the_person_owed_can_settle(s):
    add_days(s, **FIVE)
    with pytest.raises(months.NotCreditor):
        settle(s, "electric")
    paid = settle(s)
    assert (paid.balance_minor, paid.petrol_days, paid.petrol_day_minor, paid.electric_days,
            paid.electric_day_minor, paid.extras_minor) == (466, 3, 336, 2, 271, 0)
    assert paid.paid_by == user(s, "petrol").id


def test_the_electric_user_settles_when_they_are_owed(s):
    add_days(s, d18="electric")
    with pytest.raises(months.NotCreditor):
        settle(s, "petrol", -271)
    assert settle(s, "electric", -271).balance_minor == -271


@pytest.mark.parametrize("car", ["petrol", "electric"])
def test_at_zero_either_may(s, car):
    add_days(s, d18="none")
    assert settle(s, car, 0).balance_minor == 0


def test_settle_refuses_a_changed_amount(s):
    add_days(s, **FIVE)
    add_days(s, d25="petrol")
    with pytest.raises(months.Changed):
        settle(s)
    assert s.get(Settlement, JAN) is None


def test_settling_twice_is_one_payment(s):
    add_days(s, **FIVE)
    first = settle(s)
    assert settle(s).paid_at == first.paid_at
    assert s.query(Settlement).count() == 1


def test_running_month_cannot_be_settled(s):
    add_days(s, **FIVE)
    with pytest.raises(months.NotEnded):
        settle(s, today="2027-01-31")


def upset(s):
    """Everything a price is made of changes."""
    s.query(Refuel).filter_by(odometer=85323).one().total_minor = 9999
    for key, value in (("wear", "9"), ("shared_km", "25")):
        rates.set_rate(s, user(s, "petrol"), key, D(value), JAN)
    s.flush()


def test_a_paid_month_never_moves(s):
    add_days(s, **FIVE)
    before, price = months.state(s, JAN, NOW), months.breakdown(s, JAN)
    settle(s)
    upset(s)
    after = months.state(s, JAN, NOW)
    assert (after.balance_minor, after.petrol_day_minor, after.electric_day_minor) == (
        before.balance_minor, before.petrol_day_minor, before.electric_day_minor)
    assert months.breakdown(s, JAN) == price


def test_unsettle_makes_it_live_again(s):
    add_days(s, **FIVE)
    settle(s)
    upset(s)
    with pytest.raises(months.NotCreditor):
        months.unsettle(s, user(s, "electric"), JAN)
    months.unsettle(s, user(s, "petrol"), JAN)
    months.unsettle(s, user(s, "petrol"), JAN)
    state = months.state(s, JAN, NOW)
    assert state.paid is False and state.balance_minor != 466


def test_unrecorded_weekdays_start_at_the_start_date(s):
    add_days(s, d18="petrol", d19="none")
    assert [d[8:] for d in months.unrecorded_weekdays(s, JAN, "2027-01-15")] == [
        "15", "20", "21", "22", "25", "26", "27", "28", "29"]
    assert months.unrecorded_weekdays(s, "2027-02", "2027-01-15")[0] == "2027-02-01"
    assert months.unrecorded_weekdays(s, "2026-12", "2027-01-15") == []


PAGE = "/month/2027-01/settle"


@pytest.fixture
def app(users, on):
    on(NOW)
    seed(users, **FIVE)
    return users


def pay(c, **kw):
    days = ",".join(f"2027-01-{d}" for d in (15, 25, 26, 27, 28, 29))
    return c.post(PAGE, data={"expected_minor": "466", "seen": days} | kw)


def paid(app):
    with app.state.db.session() as s:
        return s.get(Settlement, JAN)


def test_settle_page_lists_the_empty_weekdays(app, petrol):
    page = petrol.get(PAGE)
    assert "Béla 4,66 €-val tartozik." in text(page)
    assert "6 munkanap üres" in text(page)
    assert re.findall(r'href="/day/2027-01-(\d\d)"', page.text) == [
        "15", "25", "26", "27", "28", "29"]
    assert 'name="expected_minor" value="466"' in page.text


def test_nothing_empty_says_nothing(app, petrol):
    with app.state.db.session() as s:
        add_days(s, d15="none", **{f"d{d}": "none" for d in range(25, 30)})
    page = petrol.get(PAGE)
    assert page.status_code == 200 and "üres" not in text(page)


def test_pay_and_undo(app, petrol, electric):
    assert f'href="{PAGE}"' in petrol.get("/").text
    r = pay(petrol)
    assert (r.status_code, r.headers["location"]) == (303, "/month/2027-01")
    mine, theirs = petrol.get("/month/2027-01"), electric.get("/month/2027-01")
    assert "Béla 4,66 €-t fizetett." in text(mine) and "4,66 €-t fizettél." in text(theirs)
    assert "Anna jelölte kifizetettnek" in text(theirs)
    assert "/unsettle" in mine.text and "/unsettle" not in theirs.text
    assert "Nincs tartozás." in text(petrol.get("/")) and "Január:" not in text(petrol.get("/"))
    assert electric.post("/month/2027-01/unsettle").status_code == 403
    assert petrol.post("/month/2027-01/unsettle").status_code == 303
    assert paid(app) is None


def test_paid_breakdown_still_adds_up_to_the_paid_price(app, petrol):
    pay(petrol)
    with app.state.db.session() as s:
        upset(s)
    page = text(petrol.get("/price/2027-01"))
    assert "3,36 €" in page and "2,71 €" in page and "20 km oda" in page
    assert "4,15" not in page


def test_a_changed_amount_is_shown_again(app, petrol, electric):
    electric.post("/day/2027-01-25", data={"date": "2027-01-25", "car": "petrol"})
    r = pay(petrol)
    assert r.status_code == 409 and paid(app) is None
    assert "Közben változott" in text(r) and "8,02 €" in text(r)
    assert 'name="expected_minor" value="802"' in r.text


def test_the_debtor_has_no_button(app, electric):
    assert "/settle" not in electric.get("/").text
    page = electric.get("/month/2027-01")
    assert "/settle" not in page.text and "Anna jelöli" in text(page)
    assert electric.get(PAGE).headers["location"] == "/month/2027-01"
    assert pay(electric).status_code == 403
    assert paid(app) is None


def test_a_running_or_paid_month_has_no_settle_page(app, petrol, on):
    assert petrol.get("/month/2027-02/settle").headers["location"] == "/month/2027-02"
    assert petrol.post("/month/2027-02/settle", data={"expected_minor": "0"}).status_code == 409
    pay(petrol)
    assert petrol.get(PAGE).headers["location"] == "/month/2027-01"
    assert petrol.get("/month/2027-13/settle").status_code == 404
    assert petrol.post(PAGE, data={"expected_minor": "sok"}).status_code == 422


def test_a_day_in_a_paid_month_is_shown_but_closed(app, petrol):
    pay(petrol)
    page = petrol.get("/month/2027-01")
    assert 'aria-label="január 18., hétfő: A te autód"' in page.text
    assert "/day/" not in page.text
    assert day(app, "2027-01-18").car == "petrol"


def test_another_empty_day_is_shown_before_closing(app, petrol, electric):
    """The amount is the same, the list that was approved is not."""
    electric.post("/day/2027-01-15", data={"date": "2027-01-15", "car": "none"})
    r = pay(petrol)
    assert r.status_code == 409 and paid(app) is None
    assert "Közben változott" in text(r) and "5 munkanap üres" in text(r)
    assert pay(petrol, seen=",".join(f"2027-01-{d}" for d in range(25, 30))).status_code == 303


def test_a_double_tap_on_paid_is_fine(app, petrol):
    assert [pay(petrol).status_code, pay(petrol).status_code] == [303, 303]
