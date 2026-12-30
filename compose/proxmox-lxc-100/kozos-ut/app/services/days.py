"""Which car on which day, and the odd items that fit no day."""
from __future__ import annotations

from datetime import date as Date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Day, Extra, Settlement, User

CARS = ("petrol", "electric", "none")


class PaidMonth(Exception):
    pass


class FutureDate(Exception):
    pass


def check_date(date: str, today: str) -> None:
    # fromisoformat also reads "20270118"; dates are compared as text here.
    if Date.fromisoformat(date).isoformat() != date:
        raise ValueError(date)
    if date > today:
        raise FutureDate(date)


def _open_date(s: Session, date: str, today: str) -> None:
    check_date(date, today)
    if s.get(Settlement, date[:7]):
        raise PaidMonth(date[:7])


def set_day(s: Session, user: User, date: str, car: str | None, today: str) -> None:
    """Upsert, never a toggle: two people tapping the same car must not clear
    the day. Clearing is an explicit None, sent by an already chosen button."""
    _open_date(s, date, today)
    row = s.get(Day, date)
    if car is None:
        if row is not None:
            s.delete(row)
    elif car not in CARS:
        raise ValueError(car)
    else:
        s.merge(Day(date=date, car=car, updated_by=user.id, updated_at=clock.now_utc()))
    s.flush()


def add_extra(s: Session, user: User, form_id: str, date: str, amount_minor: int,
              owed_by: int, note: str, today: str) -> Extra:
    sent = s.scalars(select(Extra).where(Extra.form_id == form_id)).one_or_none()
    if sent is not None:
        return sent   # the same form again: a double tap or a back button
    _open_date(s, date, today)
    note = note.strip()
    if not note or amount_minor <= 0 or s.get(User, owed_by) is None:
        raise ValueError("item")
    extra = Extra(form_id=form_id, date=date, amount_minor=amount_minor, owed_by=owed_by,
                  note=note[:200], created_by=user.id, created_at=clock.now_utc())
    s.add(extra)
    s.flush()
    return extra


def delete_extra(s: Session, user: User, extra_id: int) -> None:
    """Either person may: they see the same list and settle the same sum."""
    extra = s.get(Extra, extra_id)
    if extra is None or extra.deleted_at:
        return
    if s.get(Settlement, extra.date[:7]):
        raise PaidMonth(extra.date[:7])
    extra.deleted_at = clock.now_utc()
    s.flush()
