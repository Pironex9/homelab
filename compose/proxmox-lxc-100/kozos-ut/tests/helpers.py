"""Shared test data. 20 km is invented; the real distance is not in this repo."""
from decimal import Decimal as D

from app import clock
from app.models import Rate, Refuel, User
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
