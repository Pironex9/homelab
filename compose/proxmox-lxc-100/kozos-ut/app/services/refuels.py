"""Fill-ups of the petrol car. Only its owner ever sees these."""
from __future__ import annotations

import re
from dataclasses import replace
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
    """A question about one interval. The token names it, so an answer counts
    for that interval only; `answered` are the answers already used up, and
    `other` the reading of the tank when it is not the one being entered."""

    def __init__(self, interval: Interval, reference: Decimal, token: str,
                 answered: dict[str, str], other: str | None):
        self.km, self.use_per_100 = interval.km, interval.use_per_100
        self.closed_on, self.reference = interval.closed_on, reference
        self.token, self.answered, self.other = token, answered, other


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


def _missed(s: Session, before: list[Fill], others: list[Refuel], new: Fill,
            answers: dict[str, str]) -> set[int]:
    """Goes through the intervals this change makes or alters; a late entry can
    spoil the interval after it too. One whose consumption is far from the
    counted one before it needs an answer: "yes", it is right, or "skip", a
    fill-up is missing. Returns the readings whose interval must not count."""
    known = {replace(i, total_minor=0) for i in pricing.intervals(before)}
    left, used, missed, last = dict(answers), {}, set(), None
    for i in pricing.intervals([as_fill(r) for r in others] + [new]):
        if i.skipped:
            continue
        reference = last or rates.known(s, i.closed_on[:7]).get("petrol_use")
        if replace(i, total_minor=0) not in known and reference and (
                abs(i.use_per_100 - reference) > reference * TOLERANCE):
            token = f"{i.odometer}-{i.km}-{i.millilitres}-{i.closed_on}"
            answer = left.pop(token, None)
            if answer not in ("yes", "skip"):
                raise LooksWrong(i, reference, token, used,
                                 None if i.odometer == new.odometer else fmt_km(i.odometer))
            used[token] = answer
            if answer == "skip":
                missed.add(i.odometer)
                continue
        last = i.use_per_100
    if left:   # answers to a question the present numbers no longer raise
        raise Refused(S["numbers_changed"])
    return missed


def _apply(missed: set[int], others: list[Refuel], new: Fill) -> bool:
    for r in others:
        if r.odometer in missed:
            r.skip = 1
    return new.odometer in missed


def _same_reading(odometer: int, typed: str) -> bool:
    digits = typed.replace(" ", "")
    if not re.fullmatch(r"[0-9]{3,7}", digits):
        return False
    return int(digits) == (odometer % 1000 if len(digits) == 3 else odometer)


def _saved(s: Session, refuel: Refuel, date: str, typed_odometer: str, millilitres: int,
           total_minor: int, is_full: bool, skip: bool, answers: dict[str, str]) -> bool:
    """Whether all this is stored already, decisions included: a double tap,
    and not a back button with another answer."""
    stored = {str(r.odometer): r.skip for r in rows(s)}
    wanted = {token.split("-")[0]: answer == "skip" for token, answer in answers.items()}
    wanted.setdefault(str(refuel.odometer), skip)
    return (_same_reading(refuel.odometer, typed_odometer)
            and (refuel.date, refuel.millilitres, refuel.total_minor, refuel.is_full) == (
                date, millilitres, total_minor, is_full)
            and all(stored.get(odometer) == skipped for odometer, skipped in wanted.items()))


def add(s: Session, user: User, form_id: str, date: str, typed_odometer: str,
        millilitres: int, total_minor: int, is_full: bool, skip: bool, today: str,
        answers: dict[str, str] | None = None) -> Refuel:
    sent = s.scalars(select(Refuel).where(Refuel.form_id == form_id)).one_or_none()
    if sent is not None:   # a double tap, or a back button and a correction
        if not _saved(s, sent, date, typed_odometer, millilitres, total_minor, is_full,
                      skip, answers or {}):
            raise AlreadySent(form_id)
        return sent
    check_date(date, today)
    others = rows(s)
    odometer = complete_odometer(
        max((r.odometer for r in others if r.date <= date), default=None), typed_odometer)
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(new, others)
    missed = _missed(s, [as_fill(r) for r in others], others, new, answers or {})
    skip = _apply(missed, others, new) or skip
    refuel = Refuel(form_id=form_id, date=date, odometer=odometer, millilitres=millilitres,
                    total_minor=total_minor, is_full=int(is_full), skip=int(skip),
                    created_at=clock.now_utc())
    s.add(refuel)
    s.flush()
    return refuel


def update(s: Session, refuel_id: int, date: str, typed_odometer: str, millilitres: int,
           total_minor: int, is_full: bool, skip: bool, today: str,
           answers: dict[str, str] | None = None) -> Refuel | None:
    """The whole odometer reading here: there is one to correct already."""
    refuel = get(s, refuel_id)
    if refuel is None:
        return None
    check_date(date, today)
    odometer = complete_odometer(None, typed_odometer)
    if _saved(s, refuel, date, typed_odometer, millilitres, total_minor, is_full,
              skip, answers or {}):
        return refuel
    before = fills(s)
    others = [r for r in rows(s) if r.id != refuel_id]
    new = Fill(date, odometer, millilitres, total_minor, is_full, skip)
    _check(new, others)
    missed = _missed(s, before, others, new, answers or {})
    skip = _apply(missed, others, new) or skip
    refuel.date, refuel.odometer, refuel.millilitres = date, odometer, millilitres
    refuel.total_minor, refuel.is_full, refuel.skip = total_minor, int(is_full), int(skip)
    s.flush()
    return refuel


def delete(s: Session, refuel_id: int) -> None:
    refuel = get(s, refuel_id)
    if refuel is not None:
        refuel.deleted_at = clock.now_utc()
        s.flush()
