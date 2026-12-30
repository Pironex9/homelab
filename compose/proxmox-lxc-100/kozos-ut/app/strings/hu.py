"""Strings raised from Python, and dates in words. Page copy lives in the
templates."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

S = {
    "login_failed": "Hibás felhasználónév vagy jelszó.",
    "login_locked": "A fiók ideiglenesen zárolva. Próbáld újra 15 perc múlva.",
    "odo_digits": "A km-óra utolsó három számjegye vagy a teljes állása kell.",
    "odo_first": "Ide most a teljes km-óraállás kell, nem az utolsó három számjegy.",
    "odo_low": "Ez nem több, mint egy korábbi tankolásnál ({km} km).",
    "odo_high": "Ez nem kevesebb, mint egy későbbi tankolásnál ({km} km).",
    "bad_date": "Ez a dátum nem létezik.",
    "future_date": "Jövőbeli dátumra még nem rögzíthetsz.",
    "bad_litres": "A litert számmal írd be, például 41,4.",
    "bad_total": "Az összeget így írd be: 71,99.",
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


def number1(value: Decimal) -> str:
    """One decimal, for anything measured."""
    return f"{value.quantize(Decimal('0.1'), ROUND_HALF_UP)}".replace(".", ",")


def litres(millilitres: int) -> str:
    return number(Decimal(millilitres) / 1000)
