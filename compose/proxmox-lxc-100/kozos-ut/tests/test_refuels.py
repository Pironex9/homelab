from decimal import Decimal as D

import pytest

from app.models import Refuel
from app.services import days, rates, refuels
from tests.helpers import user

TODAY = "2027-01-20"


@pytest.mark.parametrize("prev, typed, full", [
    (84655, "323", 85323), (85982, "565", 86565), (85398, "398", 86398),
    (85398, "005", 86005), (85398, "85 500", 85500), (None, "84000", 84000)])
def test_complete_odometer(prev, typed, full):
    assert refuels.complete_odometer(prev, typed) == full


@pytest.mark.parametrize("prev, typed", [
    (None, "398"), (85398, "98"), (85398, "85000"), (85398, "85398"), (85398, "abc"),
    (85398, ""), (85398, "-85500"), (85398, "85500000"), (85398, "८५५००")])
def test_complete_odometer_refuses(prev, typed):
    with pytest.raises(refuels.BadOdometer):
        refuels.complete_odometer(prev, typed)


def add(s, typed="985", ml=41044, form_id="f1", date=TODAY, full=True, skip=False, **kw):
    """After the December tanks: 662 km by default, 6.2 l/100 km."""
    return refuels.add(s, user(s, "petrol"), form_id, date, typed, ml, 7200,
                       full, skip, TODAY, **kw)


def test_same_form_twice_is_one_refuel(s):
    assert add(s).id == add(s).id
    assert len(refuels.rows(s)) == 4


def test_future_date_is_refused(s):
    with pytest.raises(days.FutureDate):
        add(s, date="2027-01-21")


@pytest.mark.parametrize("ml", [0, -1, 200_001])
def test_an_impossible_tank_is_refused(s, ml):
    with pytest.raises(ValueError):
        add(s, ml=ml)


def test_a_late_entry_must_fit_between_its_neighbours(s):
    late = dict(date="2026-12-20", ml=20000, full=False)
    assert add(s, "000", **late).odometer == 85000
    for typed in ("400", "84600", "85323"):
        with pytest.raises(refuels.BadOdometer):
            add(s, typed, form_id=typed, **late)


def test_more_than_25_percent_off_asks_first(s):
    """The interval before closed at 41.4 l / 668 km, so 7.75 on 6.2 is tested
    with a reference that is exactly 6.2."""
    s.query(Refuel).filter_by(odometer=85323).one().millilitres = 41416
    s.flush()                                              # 6.2 l/100 km
    assert add(s, "323", 77500, form_id="ok").odometer == 86323   # 7.75
    refuels.delete(s, refuels.rows(s)[-1].id)
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, "323", 77600, form_id="much")               # 7.76
    assert (asked.value.km, asked.value.use_per_100, asked.value.reference) == (
        1000, D("7.76"), D("6.2"))
    assert len(refuels.rows(s)) == 3
    with pytest.raises(refuels.LooksWrong):
        add(s, "323", 46400, form_id="little")             # 4.64
    add(s, "323", 77600, form_id="much", confirmed=True)
    assert len(refuels.rows(s)) == 4


def test_the_reference_skips_what_does_not_count(s):
    """A holiday tank must not become the measure of the next one."""
    s.query(Refuel).filter_by(odometer=85323).one().skip = 1
    s.query(Refuel).filter_by(odometer=85323).one().millilitres = 80000
    s.flush()
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, "323", 90000)
    assert asked.value.reference == D(40600) / 6550


def test_the_first_interval_is_measured_against_the_start_value(s):
    s.query(Refuel).filter(Refuel.odometer > 84000).delete()
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, "85000", 31000)
    assert asked.value.reference == D("6.2")
    assert rates.known(s, "2027-01")["petrol_use"] == D("6.2")


def test_a_fill_that_measures_nothing_never_asks(s):
    add(s, "400", 5000, form_id="partial", full=False)
    add(s, "323", 90000, form_id="holiday", skip=True)
    s.query(Refuel).delete()
    add(s, "90000", 90000, form_id="first")


def change(s, fill, **kw):
    args = dict(date=fill.date, typed_odometer=str(fill.odometer), millilitres=fill.millilitres,
                total_minor=fill.total_minor, is_full=True, skip=False, today=TODAY)
    args.update(kw)
    return refuels.update(s, fill.id, **args)


def test_update(s):
    middle = refuels.rows(s)[1]
    change(s, middle, typed_odometer="84660", total_minor=7100, skip=True)
    assert (middle.odometer, middle.total_minor, middle.skip) == (84660, 7100, 1)


def test_update_keeps_the_order(s):
    middle = refuels.rows(s)[1]
    for typed in ("83999", "84000", "85323", "655"):
        with pytest.raises(refuels.BadOdometer):
            change(s, middle, typed_odometer=typed)


def test_two_fills_on_one_day_stay_editable(s):
    first = add(s, "400", 5000, full=False)
    add(s, "985", 36044, form_id="f2")
    change(s, first, millilitres=5100, is_full=False)
    assert first.millilitres == 5100


def test_update_asks_too(s):
    last = refuels.rows(s)[-1]
    with pytest.raises(refuels.LooksWrong):
        change(s, last, millilitres=4140)
    assert last.millilitres == 41400
    change(s, last, millilitres=4140, confirmed=True)
    assert last.millilitres == 4140


def test_update_of_a_deleted_one_is_none(s):
    last = refuels.rows(s)[-1]
    refuels.delete(s, last.id)
    refuels.delete(s, last.id)
    assert change(s, last) is None
    assert len(refuels.rows(s)) == 2


def test_listing_pairs_each_full_tank_with_its_interval(s):
    add(s, "400", 5000, full=False)
    listed = refuels.listing(s)
    assert [(r.odometer, i.km if i else None) for r, i in listed] == [
        (85400, None), (85323, 668), (84655, 655), (84000, None)]
