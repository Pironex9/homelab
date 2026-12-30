from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import clock
from app.models import User
from app.money import parse_amount, parse_decimal
from app.routers import view
from app.security import require_petrol
from app.services import refuels
from app.services.days import FutureDate
from app.strings.hu import S, litres

router = APIRouter(prefix="/refuels")


class Typed:
    """The form exactly as it was typed, so a refused one comes back filled in."""

    def __init__(self, form_id: str = Form(""), date: str = Form(""), litres: str = Form(""),
                 total: str = Form(""), odometer: str = Form(""), tank: str = Form("full"),
                 skip: str = Form(""), asked: str = Form(""), confirm: str = Form("")):
        self.form_id, self.date, self.litres, self.total = form_id, date, litres, total
        self.odometer, self.tank, self.skip = odometer, tank, skip
        self.asked, self.confirm = asked, confirm
        # A yes belongs to the numbers it was asked about. Change one, and the
        # question comes again.
        self.numbers = "|".join((date, litres, odometer, tank))

    def fields(self) -> dict:
        try:
            millilitres = int(parse_decimal(self.litres) * 1000)
            if millilitres > refuels.MAX_MILLILITRES:
                raise ValueError
        except ValueError:
            raise refuels.Refused(S["bad_litres"]) from None
        try:
            total_minor = parse_amount(self.total)
        except ValueError:
            raise refuels.Refused(S["bad_total"]) from None
        answered = self.asked == self.numbers
        return dict(date=self.date, typed_odometer=self.odometer, millilitres=millilitres,
                    total_minor=total_minor, is_full=self.tank != "part",
                    skip=bool(self.skip) or (answered and self.confirm == "skip"),
                    today=clock.today(), confirmed=answered and self.confirm == "yes")


def _blank() -> dict:
    return {"form_id": uuid4().hex, "date": clock.today(), "tank": "full"}


def _filled(r) -> dict:
    return {"date": r.date, "litres": litres(r.millilitres),
            "total": f"{r.total_minor // 100},{r.total_minor % 100:02d}",
            "odometer": r.odometer, "tank": "full" if r.is_full else "part", "skip": r.skip}


def _render(request, s, user, f, refuel=None, status_code=200, **ctx):
    listed = refuels.listing(s)
    return view.page(request, "refuel_form.html" if refuel else "refuels.html", user,
                     status_code, f=f, refuel=refuel, listed=listed, today=clock.today(),
                     readings=[[r.date, r.odometer] for r, _ in listed], **ctx)


def _save(request, user, typed, refuel_id=None):
    with request.app.state.db.session() as s:
        refuel = refuels.get(s, refuel_id) if refuel_id else None
        if refuel_id and refuel is None:
            raise HTTPException(status_code=404)

        def again(**ctx):
            return _render(request, s, user, typed, refuel, 422, **ctx)
        try:
            fields = typed.fields()
            if refuel:
                refuels.update(s, refuel.id, **fields)
            else:
                refuels.add(s, user, typed.form_id or uuid4().hex, **fields)
        except refuels.LooksWrong as question:
            return again(question=question)
        except FutureDate:
            return again(error=S["future_date"])
        except refuels.Refused as e:
            return again(error=str(e))
        except ValueError:
            return again(error=S["bad_date"])
    return RedirectResponse("/refuels", status_code=303)


@router.get("")
def index(request: Request, user: User = Depends(require_petrol)):
    with request.app.state.db.session() as s:
        return _render(request, s, user, _blank())


@router.post("")
def add(request: Request, typed: Typed = Depends(), user: User = Depends(require_petrol)):
    return _save(request, user, typed)


@router.get("/{refuel_id}")
def edit(request: Request, refuel_id: int, user: User = Depends(require_petrol)):
    with request.app.state.db.session() as s:
        refuel = refuels.get(s, refuel_id)
        if refuel is None:
            raise HTTPException(status_code=404)
        return _render(request, s, user, _filled(refuel), refuel)


@router.post("/{refuel_id}")
def update(request: Request, refuel_id: int, typed: Typed = Depends(),
           user: User = Depends(require_petrol)):
    return _save(request, user, typed, refuel_id)


@router.post("/{refuel_id}/delete")
def delete(request: Request, refuel_id: int, user: User = Depends(require_petrol)):
    with request.app.state.db.session() as s:
        refuels.delete(s, refuel_id)
    return RedirectResponse("/refuels", status_code=303)
