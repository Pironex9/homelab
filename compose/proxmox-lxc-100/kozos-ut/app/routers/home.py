from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app import clock
from app.models import Day, User
from app.routers import view
from app.security import require_user
from app.services import days, months, rates

router = APIRouter()

CHOICES = {"petrol": "petrol", "electric": "electric", "none": "none", "clear": None}


@router.get("/")
def index(request: Request, stale: int = 0, user: User = Depends(require_user)):
    today = clock.today()
    with request.app.state.db.session() as s:
        other = view.other(s, user)
        names = {user.id: user.name, other.id: other.name}
        day = s.get(Day, today)
        recent = list(s.scalars(select(Day).where(Day.date < today)
                                .order_by(Day.date.desc()).limit(3)))
        ctx = {"amounts": None, "balance": None, "older": [], "missing": rates.missing(s),
               "recent": [(d, None) for d in recent]}
        if not ctx["missing"]:
            states = {m: months.state(s, m, today)
                      for m in {today[:7], *(d.date[:7] for d in recent)}}

            def amount(d_month, car):
                st = states[d_month]
                return view.day_amount(user, car, st.petrol_day_minor, st.electric_day_minor)
            open_ = months.open_months(s, today)
            ctx |= {
                "amounts": {c: amount(today[:7], c) for c in days.CARS},
                "balance": view.owed_to(user, sum(m.balance_minor for m in open_)),
                "older": [(m.month, view.owed_to(user, m.balance_minor))
                          for m in open_ if m.ended and m.balance_minor],
                "recent": [(d, amount(d.date[:7], d.car)) for d in recent],
            }
    return view.page(request, "home.html", user, other=other, names=names, today=today,
                     day=day, stale=stale, **ctx)


@router.post("/today")
def record(request: Request, date: str = Form(""), car: str = Form(""),
           user: User = Depends(require_user)):
    today = clock.today()
    if car not in CHOICES:
        raise HTTPException(status_code=422)
    if date != today:
        # The page was open since another day: this tap was meant for a card
        # that no longer exists. Write nothing, show today.
        return RedirectResponse("/?stale=1", status_code=303)
    with request.app.state.db.session() as s:
        days.set_day(s, user, today, CHOICES[car], today)
    return RedirectResponse("/", status_code=303)
