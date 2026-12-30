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
from app.services.days import AlreadySent, check_date
from app.services.pricing import Fill, Interval
from app.strings.hu import S, number2

MAX_MILLILITRES = 200_000
TOLERANCE = Decimal("0.25")
UNIT_PRICE = (Decimal("0.5"), Decimal(5))   # EUR per litre; outside it a number is mistyped


class Refused(ValueError):
    """Its text is meant for the page."""


class BadOdometer(Refused):
    pass


class LooksWrong(Exception):
    """Carries the first strange interval, and a token naming all of them: an
    answer only counts for the intervals it was asked about."""

    def __init__(self, strange: list[tuple[Interval, Decimal]]):
        first, self.reference = strange[0]
        self.km, self.use_per_100 = first.km, first.use_per_100
        self.closed_on = first.closed_on
        self.token = "|".join(f"{i.odometer}-{i.km}-{i.millilitres}" for i, _ in strange)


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
    closed = {i.odometer: i for i in pricing.intervals(as_fill(r) for r in found)}
    return [(r, closed.get(r.odometer)) for r in reversed(found)]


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


def _check(new: Fill, others: list[Refuel]) -> None:
    if not 0 < new.millilitres <= MAX_MILLILITRES or new.total_minor <= 0:
        raise ValueError("refuel")
    unit_price = Decimal(10 * new.total_minor) / new.millilitres
    if not UNIT_PRICE[0] <= unit_price <= UNIT_PRICE[1]:
        raise Refused(S["odd_price"].format(price=number2(unit_price)))
    for r in others:
        if r.date < new.date and r.odometer >= new.odometer or r.odometer == new.odometer:
            raise BadOdometer(S["odo_low"].format(km=fmt_km(r.odometer)))
        if r.date > new.date and r.odometer <= new.odometer:
            raise BadOdometer(S["odo_high"].format(km=fmt_km(r.odometer)))


def _strange(s: Session, before: list[Fill], after: list[Fill]) -> list[tuple[Interval, Decimal]]:
    """Intervals this change makes or alters whose consumption is far from the
    counted one before them. A late entry can spoil the interval after it too."""
    def key(i: Interval):
        return i.odometer, i.km, i.millilitres, i.skipped
    known = {key(i) for i in pricing.intervals(before)}
    found, last = [], None
    for i in pricing.intervals(after):
        if i.skipped:
            continue
        reference = last or rates.known(s, i.closed_on[:7]).get("petrol_use")
        if key(i) not in known and reference and (
                abs(i.use_per_100 - reference) > reference * TOLERANCE):
            found.append((i, reference))
        else:
            last = i.use_per_100
    return found


def _ask(s: Session, new: Fill, before: list[Refuel], others: list[Refuel],
         confirmed: str, missed: bool) -> bool:
    """Raises LooksWrong unless it was answered. With missed, the strange
    intervals stop counting; returns whether that includes the new fill's own."""
    strange = _strange(s, [as_fill(r) for r in before], [as_fill(r) for r in others] + [new])
    if not strange:
        return False
    question = LooksWrong(strange)
    if confirmed != question.token:
        raise question
    if not missed:
        return False
    closing = {i.odometer for i, _ in strange}
    for r in others:
        if r.odometer in closing:
            r.skip = 1
    return new.odometer in closing


def add(s: Session, user: User, form_id: str, date: str, typed_odometer: str,
        millilitres: int, total_minor: int, is_full: bool, skip: bool, today: str,
        confirmed: str = "", missed: bool = False) -> Refuel:
    sent = s.scalars(select(Refuel).where(Refuel.form_id == form_id)).one_or_none()
    if sent is not None:   # a double tap, or a back button and a correction
        if (sent.deleted_at or not str(sent.odometer).endswith(typed_odometer.replace(" ", ""))
                or (sent.date, sent.millilitres, sent.total_minor, sent.is_full, sent.skip) != (
                    date, millilitres, total_minor, is_full, skip or missed)):
            raise AlreadySent(form_id)
        return sent
    check_date(date, today)
    others = rows(s)
    odometer = complete_odometer(
        max((r.odometer for r in others if r.date <= date), default=None), typed_odometer)
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(new, others)
    skip = _ask(s, new, others, others, confirmed, missed) or skip
    refuel = Refuel(form_id=form_id, date=date, odometer=odometer, millilitres=millilitres,
                    total_minor=total_minor, is_full=int(is_full), skip=int(skip),
                    created_at=clock.now_utc())
    s.add(refuel)
    s.flush()
    return refuel


def update(s: Session, refuel_id: int, date: str, typed_odometer: str, millilitres: int,
           total_minor: int, is_full: bool, skip: bool, today: str,
           confirmed: str = "", missed: bool = False) -> Refuel | None:
    """The whole odometer reading here: there is one to correct already."""
    refuel = get(s, refuel_id)
    if refuel is None:
        return None
    check_date(date, today)
    odometer = complete_odometer(None, typed_odometer)
    before = rows(s)
    others = [r for r in before if r.id != refuel_id]
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(new, others)
    skip = _ask(s, new, before, others, confirmed, missed) or skip
    refuel.date, refuel.odometer, refuel.millilitres = date, odometer, millilitres
    refuel.total_minor, refuel.is_full, refuel.skip = total_minor, int(is_full), int(skip)
    s.flush()
    return refuel


def delete(s: Session, refuel_id: int) -> None:
    refuel = get(s, refuel_id)
    if refuel is not None:
        refuel.deleted_at = clock.now_utc()
        s.flush()
