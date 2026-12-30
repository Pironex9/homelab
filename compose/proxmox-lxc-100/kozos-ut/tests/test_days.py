import pytest

from app.models import Day, Extra
from app.services import days
from tests.helpers import add_days, pay_january, user

TODAY = "2027-01-20"


def test_same_choice_twice_keeps_the_day(s):
    """Two taps, or both people tapping: an upsert, never a toggle."""
    for car in ("petrol", "electric"):
        days.set_day(s, user(s, car), "2027-01-18", "petrol", TODAY)
    assert s.get(Day, "2027-01-18").car == "petrol"


def test_another_choice_replaces_it_and_the_last_writer_is_recorded(s):
    days.set_day(s, user(s, "petrol"), "2027-01-18", "petrol", TODAY)
    days.set_day(s, user(s, "electric"), "2027-01-18", "none", TODAY)
    day = s.get(Day, "2027-01-18")
    assert (day.car, day.updated_by) == ("none", user(s, "electric").id)


def test_none_clears_the_day(s):
    days.set_day(s, user(s, "petrol"), "2027-01-18", "petrol", TODAY)
    days.set_day(s, user(s, "petrol"), "2027-01-18", None, TODAY)
    assert s.get(Day, "2027-01-18") is None
    days.set_day(s, user(s, "petrol"), "2027-01-18", None, TODAY)   # already empty


def test_future_day_is_refused(s):
    days.set_day(s, user(s, "petrol"), TODAY, "petrol", TODAY)
    with pytest.raises(days.FutureDate):
        days.set_day(s, user(s, "petrol"), "2027-01-21", "petrol", TODAY)


@pytest.mark.parametrize("date", ["20270118", "0027-01-18", "1999-12-31", "2027-W03-1", "2027-1-18", "2027-02-30", "", "tegnap"])
def test_only_a_plain_iso_date_is_a_date(s, date):
    """fromisoformat also reads 20270118, which would sort and group wrong."""
    with pytest.raises(ValueError):
        days.set_day(s, user(s, "petrol"), date, "petrol", TODAY)
    assert s.query(Day).count() == 0


def _item(s, form_id="f1", date="2027-01-18", **kw):
    args = dict(amount_minor=200, owed_by=user(s, "electric").id, note="parkolás")
    args.update(kw)
    return days.add_extra(s, user(s, "petrol"), form_id, date, today=TODAY, **args)


def test_same_item_form_twice_is_one_item(s):
    assert _item(s).id == _item(s).id
    assert s.query(Extra).count() == 1


@pytest.mark.parametrize("change", [
    {"amount_minor": 300}, {"note": "autópálya"}, {"date": "2027-01-19"}, {"owed_by": 1}])
def test_the_same_form_with_other_data_is_not_a_success(s, change):
    """Back button, a correction, save: it must not vanish silently."""
    _item(s, owed_by=2)
    with pytest.raises(days.AlreadySent):
        _item(s, **{"owed_by": 2} | change)
    assert s.query(Extra).one().amount_minor == 200


def test_a_deleted_item_sent_again_is_not_a_success(s):
    days.delete_extra(s, user(s, "petrol"), _item(s).id)
    with pytest.raises(days.AlreadySent):
        _item(s)


def test_an_item_needs_a_note_and_a_real_debtor(s):
    with pytest.raises(ValueError):
        _item(s, note="  ")
    with pytest.raises(ValueError):
        _item(s, owed_by=99)
    with pytest.raises(days.FutureDate):
        _item(s, date="2027-01-21")


def test_paid_month_refuses_days_and_items(s):
    item = _item(s)
    add_days(s, d18="petrol")
    pay_january(s)
    for call in (lambda: add_days(s, d18="none"),
                 lambda: add_days(s, d19="petrol"),
                 lambda: _item(s, form_id="f2"),
                 lambda: days.delete_extra(s, user(s, "petrol"), item.id)):
        with pytest.raises(days.PaidMonth):
            call()
    assert s.get(Day, "2027-01-18").car == "petrol"
