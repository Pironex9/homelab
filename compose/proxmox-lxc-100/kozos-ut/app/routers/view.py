"""What every page needs: who is looking, who the other one is, whose debt."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Annotated

from fastapi import Path, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User

RowId = Annotated[int, Path(ge=1, lt=2 ** 63)]   # beyond it SQLite raises


def other(s: Session, user: User):
    """The other person, or a stand-in until their account exists."""
    found = s.scalars(select(User).where(User.id != user.id)).first()
    if found is not None:
        return found
    car = "electric" if user.car == "petrol" else "petrol"
    return SimpleNamespace(id=0, name="Kolléga", car=car)


def owed_to(user: User, balance_minor: int) -> int:
    """A signed balance from the viewer's side: positive means they get money."""
    return balance_minor if user.car == "petrol" else -balance_minor


def day_amount(user: User, car: str, petrol_minor: int, electric_minor: int) -> int:
    """What one day adds to what the viewer is owed."""
    if car == "none":
        return 0
    minor = petrol_minor if car == "petrol" else electric_minor
    return minor if car == user.car else -minor


def page(request: Request, template: str, user: User, status_code: int = 200, **ctx):
    return request.app.state.templates.TemplateResponse(
        request, template, {"me": user, **ctx}, status_code=status_code)
