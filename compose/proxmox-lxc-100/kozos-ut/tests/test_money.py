from decimal import Decimal

import pytest

from app.money import fmt_eur, parse_amount, parse_decimal


@pytest.mark.parametrize("text,minor", [
    ("12,50", 1250), ("12.50", 1250), ("12,5", 1250), ("12", 1200),
    ("999,99", 99999), ("1000", 100000), (" 7 ", 700)])
def test_parse_amount_accepts(text, minor):
    assert parse_amount(text) == minor


@pytest.mark.parametrize("text", [
    "", "abc", "-3", "0", "1,2,3", "12,345", "0,00", "12,", "0.500",
    "12 50", "1 200", "١٢", "9" * 30,
    "71.990", "1.200", "1.200,50", "1000,01"])
def test_parse_amount_rejects(text):
    with pytest.raises(ValueError):
        parse_amount(text)


def test_fmt_eur():
    assert fmt_eur(336) == "3,36 €"
    assert fmt_eur(-271) == "-2,71 €"
    assert fmt_eur(120050) == "1 200,50 €"
    assert fmt_eur(0) == "0,00 €"


def test_parse_decimal():
    assert parse_decimal("41,40") == Decimal("41.40")
    assert parse_decimal(" 0.395 ") == Decimal("0.395")
    assert parse_decimal("6") == 6
    assert parse_decimal("0", allow_zero=True) == 0


@pytest.mark.parametrize("bad", [
    "", "abc", "-1", "0", "1,2345", "1 200", "1e3", "NaN", "Infinity", "٣", "1234567"])
def test_parse_decimal_rejects(bad):
    with pytest.raises(ValueError):
        parse_decimal(bad)
