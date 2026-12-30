"""What a month comes to. Balances are signed: positive means the electric
user owes the petrol user."""
from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Day, Extra, Settlement, User
from app.services import pricing, rates, refuels


class NotCreditor(Exception):
    pass


class NotEnded(Exception):
    pass


class Changed(Exception):
    """Not the amount, or not the empty days, that were on the page."""


@dataclass(frozen=True)
class MonthState:
    month: str
    paid: bool
    ended: bool
    petrol_days: int
    petrol_day_minor: int
    electric_days: int
    electric_day_minor: int
    extras_minor: int
    balance_minor: int
    paid_at: str | None = None


@dataclass(frozen=True)
class Prices:
    shared_km: Decimal
    wear: Decimal
    petrol: pricing.Energy
    electric: pricing.Energy

    def day_minor(self, car: str) -> int:
        return pricing.day_price(self.shared_km, getattr(self, car).cents_per_km, self.wear)


def prices(s: Session, month: str) -> Prices:
    r = rates.get(s, month)
    closed = pricing.intervals(refuels.fills(s))
    return Prices(
        r["shared_km"], r["wear"],
        pricing.petrol_energy(month, closed, r["petrol_use"], r["petrol_price"]),
        pricing.electric_energy(r["electric_use"], r["electric_price"]))


def breakdown(s: Session, month: str) -> dict[str, dict]:
    """Every number behind a day price, as plain strings and integers: a paid
    month stores this as JSON and is read back from it."""
    paid = s.get(Settlement, month)
    if paid is not None:
        return json.loads(paid.prices_json)
    p = prices(s, month)

    def one(car: str) -> dict:
        energy: pricing.Energy = getattr(p, car)
        half = p.day_minor(car)
        # The page has to add up to the price that is charged, so the rounding
        # cent lands on whichever part is larger.
        wear_minor = pricing.to_cents(Fraction(2 * p.shared_km * p.wear))
        energy_minor = pricing.to_cents(2 * Fraction(p.shared_km) * energy.cents_per_km)
        if energy_minor >= wear_minor:
            energy_minor = 2 * half - wear_minor
        else:
            wear_minor = 2 * half - energy_minor
        return {"shared_km": str(p.shared_km),
                "use_per_100": str(energy.use_per_100.quantize(Decimal("0.01"))),
                "unit_price": str(energy.unit_price.quantize(Decimal("0.001"))),
                "energy_minor": energy_minor, "wear": str(p.wear), "wear_minor": wear_minor,
                "total_minor": 2 * half, "half_minor": half,
                "measured_month": energy.measured_month}
    return {"petrol": one("petrol"), "electric": one("electric")}


def days(s: Session, month: str) -> list[Day]:
    return list(s.scalars(select(Day).where(Day.date.startswith(month)).order_by(Day.date)))


def extras(s: Session, month: str) -> list[Extra]:
    return list(s.scalars(select(Extra).where(
        Extra.date.startswith(month), Extra.deleted_at.is_(None))
        .order_by(Extra.date, Extra.id)))


def state(s: Session, month: str, today: str) -> MonthState:
    ended = month < today[:7]
    paid = s.get(Settlement, month)
    if paid is not None:   # as it was paid, whatever changed since
        return MonthState(month, True, ended, paid.petrol_days, paid.petrol_day_minor,
                          paid.electric_days, paid.electric_day_minor,
                          paid.extras_minor, paid.balance_minor, paid.paid_at)
    p = prices(s, month)
    cars = [d.car for d in days(s, month)]
    petrol_days, electric_days = cars.count("petrol"), cars.count("electric")
    petrol_minor, electric_minor = p.day_minor("petrol"), p.day_minor("electric")
    electric_user = s.scalars(select(User.id).where(User.car == "electric")).one_or_none()
    extra = sum(e.amount_minor if e.owed_by == electric_user else -e.amount_minor
                for e in extras(s, month))
    return MonthState(month, False, ended, petrol_days, petrol_minor,
                      electric_days, electric_minor, extra,
                      petrol_days * petrol_minor - electric_days * electric_minor + extra)


def unpaid(s: Session) -> list[str]:
    """Unpaid months with anything in them, oldest first."""
    found = {d[:7] for d in s.scalars(select(Day.date))}
    found |= {d[:7] for d in s.scalars(select(Extra.date).where(Extra.deleted_at.is_(None)))}
    found -= set(s.scalars(select(Settlement.month)))
    return sorted(found)


def open_months(s: Session, today: str) -> list[MonthState]:
    return [state(s, month, today) for month in unpaid(s)]


def open_balance(s: Session, today: str) -> int:
    return sum(m.balance_minor for m in open_months(s, today))


def unrecorded_weekdays(s: Session, month: str, start_date: str) -> list[str]:
    recorded = {d.date for d in days(s, month)}
    year, number = int(month[:4]), int(month[5:])
    return [date for week in calendar.monthcalendar(year, number) for day in week[:5] if day
            and (date := f"{month}-{day:02d}") >= start_date and date not in recorded]


def is_creditor(user: User, balance_minor: int) -> bool:
    """Whoever gets the money says it arrived. With nothing owed, either may."""
    return balance_minor == 0 or (balance_minor > 0) == (user.car == "petrol")


def settle(s: Session, user: User, month: str, expected_minor: int, today: str,
           same_days: bool = True) -> Settlement:
    paid = s.get(Settlement, month)
    if paid is not None:
        return paid   # a double tap
    m = state(s, month, today)
    if not m.ended:
        raise NotEnded(month)
    if not is_creditor(user, m.balance_minor):
        raise NotCreditor(month)
    if m.balance_minor != expected_minor or not same_days:
        raise Changed(month)
    paid = Settlement(
        month=month, balance_minor=m.balance_minor,
        petrol_days=m.petrol_days, petrol_day_minor=m.petrol_day_minor,
        electric_days=m.electric_days, electric_day_minor=m.electric_day_minor,
        extras_minor=m.extras_minor, prices_json=json.dumps(breakdown(s, month)),
        paid_by=user.id, paid_at=clock.now_utc())
    s.add(paid)
    s.flush()
    return paid


def unsettle(s: Session, user: User, month: str) -> None:
    paid = s.get(Settlement, month)
    if paid is None:
        return
    if paid.paid_by != user.id:
        raise NotCreditor(month)
    s.delete(paid)
    s.flush()
