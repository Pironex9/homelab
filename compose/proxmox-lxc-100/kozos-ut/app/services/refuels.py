"""Fill-ups of the petrol car. Only its owner ever sees these."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Refuel
from app.services.pricing import Fill


def rows(s: Session) -> list[Refuel]:
    """Live fill-ups, oldest first."""
    return list(s.scalars(select(Refuel).where(Refuel.deleted_at.is_(None))
                          .order_by(Refuel.odometer)))


def as_fill(r: Refuel) -> Fill:
    return Fill(r.date, r.odometer, r.millilitres, r.total_minor,
                bool(r.is_full), bool(r.skip))


def fills(s: Session) -> list[Fill]:
    return [as_fill(r) for r in rows(s)]
