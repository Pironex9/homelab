from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import clock
from app.models import User
from app.money import parse_decimal
from app.routers import view
from app.security import require_user
from app.services import months, rates

router = APIRouter()

# key: label, unit, the most that can be right (a forgotten comma is not), hint
FIELDS = {
    "shared_km": ("Közös út, egy irányba", "km", 300, None),
    "wear": ("Kopás", "cent/km", 50, "Gumi, olaj, szerviz. Mindkét autóra ugyanannyi."),
    "petrol_use": ("Kezdő fogyasztás", "l/100 km", 25,
                   "Csak addig számít, amíg nincs két teli tank."),
    "petrol_price": ("Kezdő benzinár", "€/l", 5,
                     "Csak addig számít, amíg nincs két teli tank."),
    "electric_use": ("Fogyasztás", "kWh/100 km", 60, None),
    "electric_price": ("Töltés ára", "€/kWh", 3, None),
}
ZERO_OK = {"wear", "electric_price"}   # no wear charged, or free charging


def _render(request, s, user, status_code=200, error=None, saved=None):
    month = clock.today()[:7]
    after = rates.next_month(month)
    now, then = rates.known(s, month), rates.known(s, after)
    rows = {key: {"key": key, "label": label, "unit": unit, "hint": hint,
                  "value": now.get(key),
                  "next": then.get(key) if then.get(key) != now.get(key) else None,
                  "editable": rates.may_set(user, key, key in now),
                  "error": error[1] if error and error[0] == key else None,
                  "typed": error[2] if error and error[0] == key else None,
                  "typed_from": error[3] if error and error[0] == key else None}
            for key, (label, unit, _, hint) in FIELDS.items()}
    other = view.other(s, user)
    owner = {user.car: user.name, other.car: other.name}
    groups = [("Közös", [rows["shared_km"], rows["wear"]]),
              (f"{owner['petrol']} autója, benzines", [rows["petrol_use"], rows["petrol_price"]]),
              (f"{owner['electric']} autója, villany",
               [rows["electric_use"], rows["electric_price"]])]
    return view.page(request, "settings.html", user, status_code, groups=groups, saved=saved,
                     month=month, after=after,
                     ended=[m for m in months.unpaid(s) if m < month])


@router.get("/settings")
def form(request: Request, saved: str | None = None, user: User = Depends(require_user)):
    with request.app.state.db.session() as s:
        return _render(request, s, user, saved=saved)


@router.post("/settings")
def save(request: Request, key: str = Form(""), value: str = Form(""),
         when: str = Form("", alias="from"), user: User = Depends(require_user)):
    this = clock.today()[:7]
    with request.app.state.db.session() as s:
        has_value = key in rates.known(s, this)
        if not rates.may_set(user, key, has_value):
            raise HTTPException(status_code=403)

        def refuse(message, status_code=422):
            return _render(request, s, user, status_code, error=(key, message, value, when))
        try:
            number = parse_decimal(value, allow_zero=key in ZERO_OK)
        except ValueError:
            return refuse("Számot írj be, például 6,2.")
        if number > FIELDS[key][2]:
            return refuse(f"Ez túl sok. {FIELDS[key][1]} az egység, nem maradt ki egy vessző?")
        # Real months, not "next": a page left open over the month's end still
        # means what it said.
        month, only = this, False
        if has_value and when.startswith("only:"):
            month, only = when.removeprefix("only:"), True
            if month >= this or month not in months.unpaid(s):
                return refuse("Ez a hónap már nem módosítható.", 409)
        elif has_value:
            month = when
            if month not in (this, rates.next_month(this)):
                return refuse("Válaszd ki, mikortól érvényes.")
        rates.set_rate(s, user, key, number, month, only)
    return RedirectResponse(f"/settings?saved={key}", status_code=303)
