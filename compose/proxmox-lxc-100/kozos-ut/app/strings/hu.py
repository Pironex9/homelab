"""Strings raised from Python, and dates in words. Page copy lives in the
templates."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app import clock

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
    "odd_price": "Ez {price} €/l lenne. Nézd meg a litert és az összeget.",
    "numbers_changed": "A kérdés óta változtak a számok. Nézd át őket, és nyomd meg a Mentést.",
    "refuel_sent": "Ezt az űrlapot más adatokkal már elmentetted. Ha azt javítanád, koppints "
                   "rá a listában. Ha ez egy másik tankolás, nyomd meg újra a Mentést.",
    "item_sent": "Ezt az űrlapot más adatokkal már elmentetted. Ha azt javítanád, előbb töröld "
                 "a hónap oldalán. Ha ez egy másik tétel, nyomd meg újra a Mentést.",
    "no_note": "Írd be, mi ez a tétel.",
    "no_debtor": "Válaszd ki, ki tartozik vele.",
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


def month_of(month: str) -> str:
    """"a decemberi", "az áprilisi" """
    name = month_name(month)
    return f"{'az' if name[0] in 'aáo' else 'a'} {name}i"


def weekday(day: str) -> str:
    return WEEKDAYS[date.fromisoformat(day).weekday()]


def day_label(day: str) -> str:
    """"2027-01-25" -> "január 25., hétfő" """
    return f"{month_name(day)} {int(day[8:])}., {weekday(day)}"


def stamp(utc: str) -> str:
    """A now_utc() stamp in words: "január 25., 7:42" """
    return f"{MONTHS[clock.local(utc).month - 1]} {clock.local(utc).day}., {clock.local_time(utc)}"


def number(value: Decimal | str) -> str:
    return format(Decimal(value).normalize(), "f").replace(".", ",")


def number1(value: Decimal) -> str:
    """One decimal, for anything measured."""
    return f"{value.quantize(Decimal('0.1'), ROUND_HALF_UP)}".replace(".", ",")


def number2(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'), ROUND_HALF_UP)}".replace(".", ",")


def litres(millilitres: int) -> str:
    return number(Decimal(millilitres) / 1000)
