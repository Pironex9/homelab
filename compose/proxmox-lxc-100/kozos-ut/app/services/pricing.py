"""What a shared day costs. Pure arithmetic, no database.

l/100 km x EUR/l is numerically cent/km. Energy is carried as an exact Fraction
in cent/km all the way: a Decimal division would turn 363.5 into 363.4999 and
lose the cent. The one rounding is the day price.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import floor


@dataclass(frozen=True)
class Fill:
    date: str
    odometer: int
    millilitres: int
    total_minor: int
    is_full: bool
    skip: bool


@dataclass(frozen=True)
class Interval:
    """From one full tank to the next, which closes it."""
    closed_on: str
    odometer: int
    km: int
    millilitres: int
    total_minor: int
    skipped: bool

    @property
    def use_per_100(self) -> Decimal:
        return Decimal(self.millilitres) / (10 * self.km)


@dataclass(frozen=True)
class Energy:
    cents_per_km: Fraction
    use_per_100: Decimal
    unit_price: Decimal            # EUR per litre or kWh
    measured_month: str | None     # None: the starting values, not measured


def intervals(fills: Iterable[Fill]) -> list[Interval]:
    """Full tank to full tank. The first full tank only opens the chain: how
    much went into it says nothing about the distance before it."""
    closed: list[Interval] = []
    start: Fill | None = None
    since: list[Fill] = []
    for fill in sorted(fills, key=lambda f: f.odometer):
        if start is None:
            start = fill if fill.is_full else None
            continue
        since.append(fill)
        if fill.is_full:
            closed.append(Interval(
                closed_on=fill.date, odometer=fill.odometer, km=fill.odometer - start.odometer,
                millilitres=sum(f.millilitres for f in since),
                total_minor=sum(f.total_minor for f in since),
                skipped=any(f.skip for f in since)))
            start, since = fill, []
    return closed


def petrol_energy(month: str, closed: list[Interval],
                  start_use: Decimal, start_price: Decimal) -> Energy:
    """The latest month before `month` with a counted interval sets the price,
    so it is known on the first day and its own refuels never move it."""
    counted = [i for i in closed if not i.skipped and i.closed_on[:7] < month]
    if not counted:
        return Energy(Fraction(start_use * start_price), start_use, start_price, None)
    source = max(i.closed_on[:7] for i in counted)
    chosen = [i for i in counted if i.closed_on[:7] == source]
    km = sum(i.km for i in chosen)
    millilitres = sum(i.millilitres for i in chosen)
    total = sum(i.total_minor for i in chosen)
    return Energy(Fraction(total, km), Decimal(millilitres) / (10 * km),
                  Decimal(10 * total) / millilitres, source)


def electric_energy(use: Decimal, price: Decimal) -> Energy:
    return Energy(Fraction(use * price), use, price, None)


def to_cents(value: Fraction) -> int:
    """Half a cent rounds up."""
    return floor(value + Fraction(1, 2))


def day_price(shared_km: Decimal, energy: Fraction, wear: Decimal) -> int:
    """A round trip is twice the shared leg and the passenger pays half of it,
    so the one-way distance is the multiplier."""
    return to_cents(Fraction(shared_km) * (Fraction(energy) + Fraction(wear)))
