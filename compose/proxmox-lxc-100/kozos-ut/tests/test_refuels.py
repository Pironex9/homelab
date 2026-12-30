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
    return refuels.add(s, user(s, "petrol"), form_id, date, typed, ml, ml * 175 // 1000,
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
    late = dict(date="2026-12-20", ml=5000, full=False)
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
    add(s, "323", 77600, form_id="much", answers={asked.value.token: "yes"})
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
    with pytest.raises(refuels.LooksWrong) as asked:
        change(s, last, millilitres=20000)
    assert last.millilitres == 41400
    change(s, last, millilitres=20000, answers={asked.value.token: "yes"})
    assert last.millilitres == 20000
    change(s, last, millilitres=20000, total_minor=3600)   # asked and answered already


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


def test_a_late_entry_that_spoils_the_next_interval_asks(s):
    """23 km before a 41.4 litre tank: the new interval is fine, the next is
    180 l/100 km and would set January's price."""
    late = dict(typed="300", ml=40000, date="2026-12-26")
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, **late)
    assert (asked.value.km, asked.value.closed_on, asked.value.reference) == (
        23, "2026-12-27", D(40000) / 6450)
    assert len(refuels.rows(s)) == 3


def test_missed_marks_the_interval_that_was_asked_about(s):
    late = dict(typed="300", ml=40000, date="2026-12-26")
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, **late)
    add(s, **late, answers={asked.value.token: "skip"})
    assert [(r.odometer, r.skip) for r in refuels.rows(s)] == [
        (84000, 0), (84655, 0), (85300, 0), (85323, 1)]


def test_an_edit_that_spoils_the_next_interval_asks(s):
    with pytest.raises(refuels.LooksWrong) as asked:
        change(s, refuels.rows(s)[1], typed_odometer="85000", millilitres=62000,
               total_minor=10850)
    assert asked.value.closed_on == "2026-12-27"


def test_a_yes_belongs_to_the_interval_it_was_asked_about(s):
    """985 meant 85 985; another fill at 86 000 came in, so now it is 86 985."""
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, "985", 20500)
    add(s, "86000", 5000, form_id="other", full=False)
    for answer in ("yes", "skip"):
        with pytest.raises(refuels.LooksWrong):
            add(s, "985", 20500, answers={asked.value.token: answer})
    assert [r.odometer for r in refuels.rows(s)][-1] == 86000


@pytest.mark.parametrize("total", [7199000, 414, 100])
def test_an_impossible_price_per_litre_is_refused(s, total):
    with pytest.raises(refuels.Refused):
        refuels.add(s, user(s, "petrol"), "f1", TODAY, "985", 41044, total, True, False, TODAY)


@pytest.mark.parametrize("change", [{"ml": 41144}, {"typed": "990"}, {"skip": True},
                                    {"date": "2027-01-19"}])
def test_the_same_form_with_other_data_is_not_a_success(s, change):
    add(s)
    with pytest.raises(days.AlreadySent):
        add(s, **change)
    assert len(refuels.rows(s)) == 4


def test_a_deleted_refuel_sent_again_is_not_a_success(s):
    refuels.delete(s, add(s).id)
    with pytest.raises(days.AlreadySent):
        add(s)


def ask(s, answers, **kw):
    with pytest.raises(refuels.LooksWrong) as asked:
        add(s, answers=answers, **kw)
    return asked.value


def test_two_strange_intervals_are_two_questions(s):
    """20 l to 85 300, then 41.4 l over the last 23 km: 3.1 and 180."""
    late = dict(typed="300", ml=20000, date="2026-12-26")
    first = ask(s, {}, **late)
    assert (first.closed_on, first.km) == ("2026-12-26", 645)
    second = ask(s, {first.token: "yes"}, **late)
    assert (second.closed_on, second.km) == ("2026-12-27", 23)
    assert second.answered == {first.token: "yes"}
    add(s, **late, answers={first.token: "yes", second.token: "skip"})
    assert [(r.odometer, r.skip) for r in refuels.rows(s)][2:] == [(85300, 0), (85323, 1)]


def test_an_accepted_interval_is_the_measure_of_the_next(s):
    """4.0 accepted; the next one, 7.3, is far from that though not from 6.2."""
    late = dict(typed="84755", ml=4000, date="2026-12-20")
    first = ask(s, {}, **late)
    second = ask(s, {first.token: "yes"}, **late)
    assert second.reference == D(4000) / 1000
    add(s, **late, answers={first.token: "skip"})   # skipped: 6.2 stays the measure
    assert [r.skip for r in refuels.rows(s)] == [0, 0, 1, 0]


def test_an_answer_to_a_question_that_is_gone_saves_nothing(s):
    """The other tab changed what "985" means, and the new numbers look fine."""
    question = ask(s, {}, typed="985", ml=60000)
    add(s, "86000", 42000, form_id="other", date="2027-01-19")
    for answer in ("yes", "skip"):
        with pytest.raises(refuels.Refused):
            add(s, "985", 60000, answers={question.token: answer})
    assert refuels.rows(s)[-1].odometer == 86000


def test_a_double_tap_on_missed_is_one_refuel(s):
    late = dict(typed="300", ml=40000, date="2026-12-26")
    answers = {ask(s, {}, **late).token: "skip"}
    assert add(s, **late, answers=answers).id == add(s, **late, answers=answers).id


def test_the_same_reading_written_in_another_way(s):
    s.query(Refuel).delete()
    first = add(s, "085985")
    assert add(s, "085985").id == add(s, "85 985").id == add(s, "985").id == first.id
    for other in ("5985", "185985", "986", "x"):
        with pytest.raises(days.AlreadySent):
            add(s, other)


@pytest.mark.parametrize("first, then", [("yes", "skip"), ("skip", "yes")])
def test_back_and_the_other_answer_is_not_a_success(s, first, then):
    late = dict(typed="300", ml=40000, date="2026-12-26")
    token = ask(s, {}, **late).token
    add(s, **late, answers={token: first})
    with pytest.raises(days.AlreadySent):
        add(s, **late, answers={token: then})
    assert refuels.rows(s)[-1].skip == (first == "skip")


def test_an_interval_moved_to_another_month_is_another_question(s):
    late = dict(typed="300", ml=40000, date="2026-12-26")
    token = ask(s, {}, **late).token
    change(s, refuels.rows(s)[-1], date="2027-01-03")
    assert ask(s, {token: "skip"}, **late).closed_on == "2027-01-03"


def test_a_double_tap_on_an_edit_is_one_edit(s):
    last = refuels.rows(s)[-1]
    typed = dict(millilitres=20000, total_minor=3500)
    with pytest.raises(refuels.LooksWrong) as asked:
        change(s, last, **typed)
    for _ in range(2):
        assert change(s, last, **typed, answers={asked.value.token: "yes"}).id == last.id
    with pytest.raises(refuels.Refused):
        change(s, last, **typed, answers={asked.value.token: "skip"})
    assert last.skip == 0
