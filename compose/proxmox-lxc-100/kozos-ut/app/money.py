"""Amounts in and out. Money is integer cents; everything else is Decimal."""
from __future__ import annotations

import re
from decimal import Decimal

# A dot followed by exactly three digits is a thousands separator ("1.200");
# a comma or dot followed by one or two digits is the decimal mark. "12,345"
# is ambiguous and rejected. A space is a thousands separator only between
# groups of exactly three digits ("1 200", "12 000"); "12 50" is a typo.
_SPACED = re.compile(r"[0-9]{1,3}(?: [0-9]{3})+(?:[.,][0-9]{1,2})?")
_AMOUNT = re.compile(
    r"([1-9][0-9]{0,2}(?:\.[0-9]{3})+|[0-9]+)(?:[.,]([0-9]{1,2}))?")


# A million euros: far above any tank or parking fee, far below what SQLite
# arithmetic chokes on.
MAX_MINOR = 10 ** 8


def parse_amount(text: str) -> int:
    # A no-break space is how many keyboards and copy-pastes write "1 200".
    cleaned = text.replace("\u00a0", " ").replace("\u202f", " ").strip()
    if " " in cleaned:
        if not _SPACED.fullmatch(cleaned):
            raise ValueError(f"not an amount: {text!r}")
        cleaned = cleaned.replace(" ", "")
    m = _AMOUNT.fullmatch(cleaned)
    if not m:
        raise ValueError(f"not an amount: {text!r}")
    whole = int(m.group(1).replace(".", ""))
    cents = int((m.group(2) or "0").ljust(2, "0"))
    minor = whole * 100 + cents
    if minor <= 0:
        raise ValueError("amount must be positive")
    if minor > MAX_MINOR:
        raise ValueError("amount too large")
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
