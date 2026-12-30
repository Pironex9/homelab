from decimal import Decimal as D

from app.strings import hu


def test_months_in_words():
    assert [hu.month_from(f"2027-{m:02d}") for m in (1, 2, 5, 9, 12)] == [
        "januártól", "februártól", "májustól", "szeptembertől", "decembertől"]
    assert [hu.month_of(f"2027-{m:02d}") for m in (4, 8, 10, 12)] == [
        "az áprilisi", "az augusztusi", "az októberi", "a decemberi"]


def test_stamp_is_local():
    assert hu.stamp("2027-01-31T23:30:00Z") == "február 1., 0:30"


def test_numbers():
    assert (hu.number("6.20"), hu.number(D("100")), hu.number("0.390")) == ("6,2", "100", "0,39")
    assert (hu.number1(D("6.15")), hu.number1(D("3.0967"))) == ("6,2", "3,1")
    assert (hu.litres(41400), hu.litres(40000), hu.litres(41044)) == ("41,4", "40", "41,044")
