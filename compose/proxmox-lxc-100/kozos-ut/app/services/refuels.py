"""Fill-ups of the petrol car. Only its owner ever sees these."""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Refuel, User
from app.money import fmt_km
from app.services import pricing, rates
from app.services.days import check_date
from app.services.pricing import Fill, Interval
from app.strings.hu import S

MAX_MILLILITRES = 200_000
TOLERANCE = Decimal("0.25")


class Refused(ValueError):
    """Its text is meant for the page."""


class BadOdometer(Refused):
    pass


class LooksWrong(Exception):
    def __init__(self, km: int, use_per_100: Decimal, reference: Decimal):
        self.km, self.use_per_100, self.reference = km, use_per_100, reference


def rows(s: Session) -> list[Refuel]:
    """Live fill-ups, oldest first."""
    return list(s.scalars(select(Refuel).where(Refuel.deleted_at.is_(None))
                          .order_by(Refuel.odometer)))


def get(s: Session, refuel_id: int) -> Refuel | None:
    refuel = s.get(Refuel, refuel_id)
    return None if refuel is None or refuel.deleted_at else refuel


def as_fill(r: Refuel) -> Fill:
    return Fill(r.date, r.odometer, r.millilitres, r.total_minor,
                bool(r.is_full), bool(r.skip))


def fills(s: Session) -> list[Fill]:
    return [as_fill(r) for r in rows(s)]


def listing(s: Session) -> list[tuple[Refuel, Interval | None]]:
    """Newest first, each full tank with the interval it closed."""
    found = rows(s)
    full = [r.id for r in found if r.is_full]
    closed = dict(zip(full[1:], pricing.intervals(as_fill(r) for r in found)))
    return [(r, closed.get(r.id)) for r in reversed(found)]


def complete_odometer(previous: int | None, typed: str) -> int:
    """Three digits mean the smallest reading above the previous one that ends
    in them; four or more are the whole reading."""
    digits = typed.replace(" ", "")
    if not re.fullmatch(r"[0-9]{3,7}", digits):
        raise BadOdometer(S["odo_digits"])
    value = int(digits)
    if len(digits) == 3:
        if previous is None:
            raise BadOdometer(S["odo_first"])
        value += previous // 1000 * 1000
        if value <= previous:
            value += 1000
    if previous is not None and value <= previous:
        raise BadOdometer(S["odo_low"].format(km=fmt_km(previous)))
    return value


def _check(s: Session, new: Fill, others: list[Refuel], confirmed: bool) -> None:
    if not 0 < new.millilitres <= MAX_MILLILITRES or new.total_minor <= 0:
        raise ValueError("refuel")
    for r in others:
        if r.date < new.date and r.odometer >= new.odometer or r.odometer == new.odometer:
            raise BadOdometer(S["odo_low"].format(km=fmt_km(r.odometer)))
        if r.date > new.date and r.odometer <= new.odometer:
            raise BadOdometer(S["odo_high"].format(km=fmt_km(r.odometer)))
    if confirmed or not new.is_full:
        return
    closed = pricing.intervals(
        [as_fill(r) for r in others if r.odometer < new.odometer] + [new])
    if not closed or closed[-1].skipped:
        return
    counted = [i.use_per_100 for i in closed[:-1] if not i.skipped]
    reference = counted[-1] if counted else rates.known(s, new.date[:7]).get("petrol_use")
    use = closed[-1].use_per_100
    if reference and abs(use - reference) > reference * TOLERANCE:
        raise LooksWrong(closed[-1].km, use, reference)


def add(s: Session, user: User, form_id: str, date: str, typed_odometer: str,
        millilitres: int, total_minor: int, is_full: bool, skip: bool, today: str,
        confirmed: bool = False) -> Refuel:
    sent = s.scalars(select(Refuel).where(Refuel.form_id == form_id)).one_or_none()
    if sent is not None:
        return sent   # the same form again: a double tap or a back button
    check_date(date, today)
    others = rows(s)
    odometer = complete_odometer(
        max((r.odometer for r in others if r.date <= date), default=None), typed_odometer)
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(s, new, others, confirmed)
    refuel = Refuel(form_id=form_id, date=date, odometer=odometer, millilitres=millilitres,
                    total_minor=total_minor, is_full=int(is_full), skip=int(skip),
                    created_at=clock.now_utc())
    s.add(refuel)
    s.flush()
    return refuel


def update(s: Session, refuel_id: int, date: str, typed_odometer: str, millilitres: int,
           total_minor: int, is_full: bool, skip: bool, today: str,
           confirmed: bool = False) -> Refuel | None:
    """The whole odometer reading here: there is one to correct already."""
    refuel = get(s, refuel_id)
    if refuel is None:
        return None
    check_date(date, today)
    odometer = complete_odometer(None, typed_odometer)
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(s, new, [r for r in rows(s) if r.id != refuel_id], confirmed)
    refuel.date, refuel.odometer, refuel.millilitres = date, odometer, millilitres
    refuel.total_minor, refuel.is_full, refuel.skip = total_minor, int(is_full), int(skip)
    s.flush()
    return refuel


def delete(s: Session, refuel_id: int) -> None:
    refuel = get(s, refuel_id)
    if refuel is not None:
        refuel.deleted_at = clock.now_utc()
        s.flush()
