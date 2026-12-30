import calendar
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import clock
from app.models import Day, Extra, Settlement, User
from app.money import parse_amount
from app.routers import view
from app.routers.home import CHOICES
from app.security import require_user
from app.services import days, months, rates
from app.strings.hu import S

router = APIRouter()


def _begun(ym: str) -> bool:
    return bool(re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", ym)) and ym <= clock.today()[:7]


def _month(ym: str) -> str:
    """A month that has begun; anything else does not exist here."""
    if not _begun(ym):
        raise HTTPException(status_code=404)
    return ym


def _date(date: str) -> str:
    try:
        days.check_date(date, clock.today())
    except (ValueError, days.FutureDate):
        raise HTTPException(status_code=404) from None
    return date


def _closed(ym: str) -> RedirectResponse:
    return RedirectResponse(f"/month/{ym}?closed=1", status_code=303)


def _state(s, ym):
    try:
        return months.state(s, ym, clock.today())
    except rates.Missing:
        return None


def _weeks(ym: str, recorded: dict[str, str]) -> list[list[str | None]]:
    """Dates by week. Saturday and Sunday only if one of them is recorded."""
    weeks = [[f"{ym}-{d:02d}" if d else None for d in week]
             for week in calendar.monthcalendar(int(ym[:4]), int(ym[5:]))]
    width = max([5, *(i + 1 for week in weeks for i, d in enumerate(week) if d in recorded)])
    return [week[:width] for week in weeks if any(week[:width])]


@router.get("/month/{ym}")
def month(request: Request, ym: str, closed: int = 0, user: User = Depends(require_user)):
    _month(ym)
    today = clock.today()
    with request.app.state.db.session() as s:
        recorded = {d.date: d.car for d in months.days(s, ym)}
        other = view.other(s, user)
        state = _state(s, ym)
        rows = []
        if state:
            for car, count, minor in (("petrol", state.petrol_days, state.petrol_day_minor),
                                      ("electric", state.electric_days, state.electric_day_minor)):
                rows.append((car, count, minor,
                             view.owed_to(user, count * minor * (1 if car == "petrol" else -1))))
            rows.sort(key=lambda r: r[0] != user.car)   # own car first, as everywhere
        items = [(e, e.amount_minor if e.owed_by != user.id else -e.amount_minor)
                 for e in months.extras(s, ym)]
        paid = s.get(Settlement, ym)
        names = {user.id: user.name, other.id: other.name}
    start = request.app.state.settings.start_date[:7]
    return view.page(
        request, "month.html", user, other=other, ym=ym, today=today, closed=closed,
        weeks=_weeks(ym, recorded), recorded=recorded, state=state, rows=rows, items=items,
        balance=view.owed_to(user, state.balance_minor) if state else None,
        paid=paid, names=names,
        creditor=state and months.is_creditor(user, state.balance_minor),
        before=_step(ym, -1) if ym > start else None,
        after=_step(ym, 1) if ym < today[:7] else None)


def _step(ym: str, by: int) -> str:
    year, index = divmod(int(ym[:4]) * 12 + int(ym[5:]) - 1 + by, 12)
    return f"{year}-{index + 1:02d}"


@router.get("/day/{date}")
def day(request: Request, date: str, user: User = Depends(require_user)):
    _date(date)
    ym = date[:7]
    with request.app.state.db.session() as s:
        if s.get(Settlement, ym):
            return _closed(ym)
        state = _state(s, ym)
        other = view.other(s, user)
        amounts = {car: view.day_amount(user, car, state.petrol_day_minor,
                                        state.electric_day_minor)
                   for car in days.CARS} if state else None
        return view.page(request, "day.html", user, date=date, ym=ym, day=s.get(Day, date),
                         other=other, names={user.id: user.name, other.id: other.name},
                         amounts=amounts)


@router.post("/day/{date}")
def record(request: Request, date: str, car: str = Form(""),
           user: User = Depends(require_user)):
    _date(date)
    if car not in CHOICES:
        raise HTTPException(status_code=422)
    try:
        with request.app.state.db.session() as s:
            days.set_day(s, user, date, CHOICES[car], clock.today())
    except days.PaidMonth:
        return _closed(date[:7])
    return RedirectResponse(f"/month/{date[:7]}", status_code=303)


@router.get("/price/{ym}")
def price(request: Request, ym: str, user: User = Depends(require_user)):
    _month(ym)
    with request.app.state.db.session() as s:
        try:
            cars = months.breakdown(s, ym)
        except rates.Missing:
            return RedirectResponse("/", status_code=303)   # it says what is missing
        other = view.other(s, user)
    return view.page(request, "price.html", user, ym=ym, other=other,
                     cars=[(car, cars[car]) for car in (user.car, other.car)])


def _item_form(request, s, user, f, status_code=200, error=None):
    other = view.other(s, user)
    ym, today = f["date"][:7], clock.today()
    return view.page(request, "extra.html", user, status_code, f=f, error=error, today=today,
                     ym=ym if _begun(ym) else today[:7], people=[(other.id, f"{other.name} tartozik"),
                                                  (user.id, "Te tartozol")])


@router.get("/extras")
def item_form(request: Request, month: str = "", user: User = Depends(require_user)):
    today = clock.today()
    month = _month(month or today[:7])
    last = f"{month}-{calendar.monthrange(int(month[:4]), int(month[5:]))[1]}"
    with request.app.state.db.session() as s:
        return _item_form(request, s, user, {"form_id": uuid4().hex, "date": min(today, last)})


@router.post("/extras")
def add_item(request: Request, form_id: str = Form(""), date: str = Form(""),
             amount: str = Form(""), owed_by: str = Form(""), note: str = Form(""),
             user: User = Depends(require_user)):
    typed = {"form_id": form_id, "date": date, "amount": amount, "owed_by": owed_by, "note": note}
    with request.app.state.db.session() as s:
        def again(message, status_code=422):
            return _item_form(request, s, user, typed, status_code, S[message])
        try:
            minor = parse_amount(amount)
        except ValueError:
            return again("bad_total")
        if owed_by not in {str(user.id), str(view.other(s, user).id)} - {"0"}:
            return again("no_debtor")
        if not note.strip():
            return again("no_note")
        try:
            days.add_extra(s, user, form_id or uuid4().hex, date, minor, int(owed_by), note,
                           clock.today())
        except days.PaidMonth:
            return _closed(date[:7])
        except days.AlreadySent:
            typed["form_id"] = uuid4().hex
            return again("item_sent", 409)
        except days.FutureDate:
            return again("future_date")
        except ValueError:
            return again("bad_date")
    return RedirectResponse(f"/month/{date[:7]}", status_code=303)


@router.post("/extras/{extra_id}/delete")
def delete_item(request: Request, extra_id: view.RowId, user: User = Depends(require_user)):
    with request.app.state.db.session() as s:
        extra = s.get(Extra, extra_id)
        if extra is None:
            raise HTTPException(status_code=404)
        ym = extra.date[:7]
        try:
            days.delete_extra(s, user, extra_id)
        except days.PaidMonth:
            return _closed(ym)
    return RedirectResponse(f"/month/{ym}", status_code=303)


def _settle_page(request, s, user, ym, balance_minor, status_code=200, changed=False):
    start = request.app.state.settings.start_date
    return view.page(request, "settle.html", user, status_code, ym=ym, changed=changed,
                     other=view.other(s, user), expected=balance_minor,
                     balance=view.owed_to(user, balance_minor),
                     empty=months.unrecorded_weekdays(s, ym, start))


@router.get("/month/{ym}/settle")
def settle_form(request: Request, ym: str, user: User = Depends(require_user)):
    _month(ym)
    with request.app.state.db.session() as s:
        state = _state(s, ym)
        if (state is None or state.paid or not state.ended
                or not months.is_creditor(user, state.balance_minor)):
            return RedirectResponse(f"/month/{ym}", status_code=303)
        return _settle_page(request, s, user, ym, state.balance_minor)


@router.post("/month/{ym}/settle")
def settle(request: Request, ym: str, expected_minor: int = Form(...), seen: str = Form(""),
           user: User = Depends(require_user)):
    _month(ym)
    with request.app.state.db.session() as s:
        empty = months.unrecorded_weekdays(s, ym, request.app.state.settings.start_date)
        try:
            months.settle(s, user, ym, expected_minor, clock.today(),
                          same_days=seen == ",".join(empty))
        except months.NotCreditor:
            raise HTTPException(status_code=403) from None
        except (months.NotEnded, rates.Missing):
            raise HTTPException(status_code=409) from None
        except months.Changed:
            return _settle_page(request, s, user, ym, _state(s, ym).balance_minor, 409, True)
    return RedirectResponse(f"/month/{ym}", status_code=303)


@router.post("/month/{ym}/unsettle")
def unsettle(request: Request, ym: str, user: User = Depends(require_user)):
    _month(ym)
    with request.app.state.db.session() as s:
        try:
            months.unsettle(s, user, ym)
        except months.NotCreditor:
            raise HTTPException(status_code=403) from None
    return RedirectResponse(f"/month/{ym}", status_code=303)
