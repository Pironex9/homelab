"""Strings raised from Python, and dates in words. Page copy lives in the
templates."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

S = {
    "login_failed": "Hibás felhasználónév vagy jelszó.",
    "login_locked": "A fiók ideiglenesen zárolva. Próbáld újra 15 perc múlva.",
}

MONTHS = ("január", "február", "március", "április", "május", "június", "július",
          "augusztus", "szeptember", "október", "november", "december")
WEEKDAYS = ("hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat", "vasárnap")


def month_name(month: str) -> str:
    """"2027-01" -> "január" """
    return MONTHS[int(month[5:7]) - 1]


def month_label(month: str) -> str:
    return f"{month[:4]}. {month_name(month)}"


def month_from(month: str) -> str:
    """"februártól", "szeptembertől" """
    name = month_name(month)
    return name + ("től" if name.endswith("ber") else "tól")


def weekday(day: str) -> str:
    return WEEKDAYS[date.fromisoformat(day).weekday()]


def day_label(day: str) -> str:
    """"2027-01-25" -> "január 25., hétfő" """
    return f"{month_name(day)} {int(day[8:])}., {weekday(day)}"


def number(value: Decimal) -> str:
    return format(value.normalize(), "f").replace(".", ",")
