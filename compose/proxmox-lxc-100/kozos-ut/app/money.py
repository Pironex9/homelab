"""Amounts in and out. Money is integer cents; everything else is Decimal."""
from __future__ import annotations

import re
from decimal import Decimal

# No thousands separators at all: "71.990" on a fuel receipt would become
# seventy-two thousand euros, and nobody here ever types an amount that large.
_AMOUNT = re.compile(r"([0-9]{1,4})(?:[.,]([0-9]{1,2}))?")
MAX_MINOR = 1000 * 100


def parse_amount(text: str) -> int:
    m = _AMOUNT.fullmatch(text.strip())
    if not m:
        raise ValueError(f"not an amount: {text!r}")
    minor = int(m[1]) * 100 + int((m[2] or "0").ljust(2, "0"))
    if not 0 < minor <= MAX_MINOR:
        raise ValueError("amount out of range")
    return minor


def fmt_eur(minor: int) -> str:
    sign = "-" if minor < 0 else ""
    whole, cents = divmod(abs(minor), 100)
    grouped = f"{whole:,}".replace(",", " ")
    return f"{sign}{grouped},{cents:02d} €"


def fmt_plus(minor: int) -> str:
    """With its sign spelled out, for amounts that add to or take from a debt."""
    if minor == 0:
        return "0 €"
    return ("+" if minor > 0 else "−") + fmt_eur(abs(minor))


def fmt_km(km: int) -> str:
    return f"{km:,}".replace(",", " ")


# Litres, km, cent/km, EUR/l: one plain number, never a thousands separator,
# so a dot is always the decimal mark here ("0.395" is not 395).
_DECIMAL = re.compile(r"[0-9]{1,6}(?:[.,][0-9]{1,3})?")


def parse_decimal(text: str, *, allow_zero: bool = False) -> Decimal:
    cleaned = text.strip()
    if not _DECIMAL.fullmatch(cleaned):
        raise ValueError(f"not a number: {text!r}")
    value = Decimal(cleaned.replace(",", "."))
    if value == 0 and not allow_zero:
        raise ValueError("must be positive")
    return value
