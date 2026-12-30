"""Shared test data. 20 km is invented; the real distance is not in this repo."""
import html
import re
from decimal import Decimal as D

from app import clock
from app.models import Rate, Refuel, Settlement, User
from app.services.pricing import Fill

# Three full tanks: the January 2027 price is 14292 / 1323 cent/km.
DEC = [
    Fill("2026-11-30", 84000, 40000, 7000, True, False),
    Fill("2026-12-14", 84655, 40600, 7093, True, False),
    Fill("2026-12-27", 85323, 41400, 7199, True, False),
]
RATES = {"shared_km": "20", "wear": "6", "petrol_use": "6.2", "petrol_price": "1.75",
         "electric_use": "19.4", "electric_price": "0.39"}


def user(s, car):
    return s.query(User).filter_by(car=car).one()


def add_users(s):
    s.add_all([User(name="Anna", username="anna", car="petrol", password_hash="x"),
               User(name="Béla", username="bela", car="electric", password_hash="x")])
    s.flush()


def add_rates(s, skip=()):
    u = user(s, "petrol")
    s.add_all([Rate(key=k, from_month="0000-00", value=v, set_by=u.id,
                    set_at=clock.now_utc()) for k, v in RATES.items() if k not in skip])
    s.flush()


def add_fills(s, fills=DEC):
    s.add_all([Refuel(form_id=f"seed-{f.odometer}", date=f.date, odometer=f.odometer,
                      millilitres=f.millilitres, total_minor=f.total_minor,
                      is_full=int(f.is_full), skip=int(f.skip), created_at=clock.now_utc())
               for f in fills])
    s.flush()


def add_days(s, **days):
    """add_days(s, d18="petrol") records 2027-01-18 as the petrol user."""
    from app.services.days import set_day
    for key, car in days.items():
        set_day(s, user(s, "petrol"), f"2027-01-{int(key[1:]):02d}", car, "2027-12-31")


def pay_january(s, balance=466):
    s.add(Settlement(month="2027-01", balance_minor=balance, petrol_days=3,
                     petrol_day_minor=336, electric_days=2, electric_day_minor=271,
                     extras_minor=0, prices_json="{}", paid_by=user(s, "petrol").id,
                     paid_at=clock.now_utc()))
    s.flush()


def text(response):
    """What the page says, without the markup."""
    body = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", "", response.text)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", body)))


def seed(app, skip=(), fills=DEC, **days_):
    """Settings, December fill-ups and January days for a route test."""
    with app.state.db.session() as s:
        add_rates(s, skip)
        add_fills(s, fills)
        add_days(s, **days_)


def day(app, date):
    from app.models import Day
    with app.state.db.session() as s:
        return s.get(Day, date)
