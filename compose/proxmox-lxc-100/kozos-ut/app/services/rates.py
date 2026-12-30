"""Settings that have a start month: the latest row not after a month applies."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Rate, User

KEYS = ("shared_km", "wear", "petrol_use", "petrol_price",
        "electric_use", "electric_price")
FIRST = "0000-00"   # sorts before every real month


class NotAllowed(Exception):
    pass


class Missing(Exception):
    def __init__(self, keys: list[str]) -> None:
        super().__init__(", ".join(keys))
        self.keys = keys


def _rows(s: Session) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {key: {} for key in KEYS}
    for rate in s.scalars(select(Rate)):
        rows[rate.key][rate.from_month] = rate.value
    return rows


def missing(s: Session) -> list[str]:
    return [key for key, rows in _rows(s).items() if not rows]


def known(s: Session, month: str) -> dict[str, Decimal]:
    """What holds in a month, leaving out keys nobody has filled in."""
    return {key: Decimal(rows[max(m for m in rows if m <= month)])
            for key, rows in _rows(s).items() if rows}


def get(s: Session, month: str) -> dict[str, Decimal]:
    values = known(s, month)
    absent = [key for key in KEYS if key not in values]
    if absent:
        raise Missing(absent)
    return values


def next_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    return f"{year + mon // 12}-{mon % 12 + 1:02d}"


def may_set(user: User, key: str, has_value: bool) -> bool:
    if key not in KEYS:
        return False
    if user.car == "electric":
        return key.startswith("electric_")
    # The petrol user may fill in the other car's numbers once, so day one
    # does not wait for the colleague; after that they are the colleague's.
    return not key.startswith("electric_") or not has_value


def set_rate(s: Session, user: User, key: str, value: Decimal, month: str,
             only: bool = False) -> None:
    """From `month` on, or with only=True for that one month."""
    rows = _rows(s).get(key, {})
    if not may_set(user, key, bool(rows)):
        raise NotAllowed(key)

    def put(from_month: str, text: str) -> None:
        s.merge(Rate(key=key, from_month=from_month, value=text,
                     set_by=user.id, set_at=clock.now_utc()))

    if not rows:
        put(FIRST, str(value))   # the first value holds for every month
    else:
        after = next_month(month)
        if only and after not in rows:
            put(after, rows[max(m for m in rows if m <= month)])
        put(month, str(value))
    s.flush()
