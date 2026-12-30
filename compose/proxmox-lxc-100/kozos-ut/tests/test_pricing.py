from dataclasses import replace
from fractions import Fraction

from app.services.pricing import (Fill, day_price, electric_energy, intervals,
                                  petrol_energy)
from tests.helpers import DEC, D

START = (D("6.2"), D("1.75"))
HOLIDAY = Fill("2026-12-30", 86223, 63000, 11025, True, False)   # 900 km


def january(fills):
    return petrol_energy("2027-01", intervals(fills), *START)


def price(energy, wear="6"):
    return day_price(D(20), energy.cents_per_km, D(wear))


def test_worked_example():
    e = january(DEC)
    assert e.cents_per_km == Fraction(14292, 1323)
    assert round(e.use_per_100, 1) == D("6.2")
    assert e.measured_month == "2026-12"
    assert price(e) == 336


def test_the_order_of_the_records_does_not_matter():
    assert price(january(DEC[::-1])) == 336


def test_partial_fill_joins_the_interval():
    got = intervals([Fill("2026-12-01", 10000, 30000, 5000, True, False),
                     Fill("2026-12-08", 10300, 20000, 3500, False, False),
                     Fill("2026-12-15", 10600, 17200, 3010, True, False)])
    assert len(got) == 1
    assert (got[0].km, got[0].millilitres, got[0].total_minor) == (600, 37200, 6510)
    assert got[0].use_per_100 == D("6.2")
    assert got[0].closed_on == "2026-12-15"


def test_skipped_interval_is_left_out():
    assert price(january(DEC + [HOLIDAY])) == 348
    assert price(january(DEC + [replace(HOLIDAY, skip=True)])) == 336


def test_skip_on_a_partial_fill_drops_the_whole_interval():
    partial = Fill("2026-12-29", 85900, 30000, 5250, False, True)
    assert price(january(DEC + [partial, HOLIDAY])) == 336


def test_skip_on_the_first_full_fill_counts_for_nothing():
    assert price(january([replace(DEC[0], skip=True), *DEC[1:]])) == 336


def test_a_partial_fill_before_the_first_full_one_is_ignored():
    early = Fill("2026-11-20", 83500, 10000, 1700, False, False)
    assert price(january([early, *DEC])) == 336


def test_month_without_a_closed_interval_uses_the_latest_earlier_one():
    e = petrol_energy("2027-03", intervals(DEC), *START)
    assert e.measured_month == "2026-12"
    assert price(e) == 336


def test_a_month_never_uses_its_own_refuels():
    e = petrol_energy("2026-12", intervals(DEC), *START)
    assert e.measured_month is None


def test_no_refuels_uses_the_start_values():
    e = january([])
    assert e.measured_month is None
    assert (e.use_per_100, e.unit_price) == START
    assert price(e) == 337


def test_electric():
    assert day_price(D(20), electric_energy(D("19.4"), D("0.39")).cents_per_km, D(6)) == 271


def test_wear_moves_the_price():
    assert price(january(DEC), wear="8") == 376


def test_an_exact_half_cent_is_not_lost_in_a_division():
    """5556 / 528 has no finite decimal form; times 22 km plus wear it is 363.5."""
    fills = [Fill("2026-12-01", 10000, 30000, 5000, True, False),
             Fill("2026-12-20", 10528, 33000, 5556, True, False)]
    assert day_price(D(22), january(fills).cents_per_km, D(6)) == 364


def test_day_price_rounds_half_up():
    assert day_price(D(1), D("0.5"), D(0)) == 1
    assert day_price(D(1), D("2.5"), D(0)) == 3
