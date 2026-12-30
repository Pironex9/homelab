import pytest

from app.services import rates
from tests.helpers import pay_january, seed, text


@pytest.fixture(autouse=True)
def _today(on):
    on("2027-02-10")


def save(c, key="wear", value="8", when="2027-03"):
    return c.post("/settings", data={"key": key, "value": value, "from": when})


def wear(app):
    with app.state.db.session() as s:
        return [int(rates.get(s, m)["wear"]) for m in ("2027-01", "2027-02", "2027-03")]


def test_from_next_month(users, petrol):
    seed(users)
    assert save(petrol).status_code == 303
    assert wear(users) == [6, 6, 8]
    assert "márciustól 8" in text(petrol.get("/settings"))


def test_from_this_month(users, petrol):
    seed(users)
    save(petrol, when="2027-02")
    assert wear(users) == [6, 8, 8]


def test_settings_offers_ended_unpaid_months_only(users, petrol):
    seed(users, d18="petrol")
    assert "only:2027-01" in petrol.get("/settings").text
    save(petrol, when="only:2027-01")
    assert wear(users) == [8, 6, 6]
    with users.state.db.session() as s:
        pay_january(s)
    assert "only:2027-01" not in petrol.get("/settings").text
    assert save(petrol, value="9", when="only:2027-01").status_code == 409
    assert wear(users) == [8, 6, 6]


@pytest.mark.parametrize("when", ["", "only:2027-13", "only:2027-05", "2027-01", "2027-04", "next"])
def test_any_other_month_is_refused(users, petrol, when):
    seed(users)
    assert save(petrol, when=when).status_code in (409, 422)
    assert wear(users) == [6, 6, 6]


def test_first_values_need_no_month(users, petrol):
    for key, value in (("shared_km", "20"), ("wear", "0"), ("petrol_use", "6,2"),
                       ("petrol_price", "1,75"), ("electric_use", "19,4"),
                       ("electric_price", "0")):
        assert save(petrol, key, value).status_code == 303
    assert wear(users) == [0, 0, 0]


def test_a_typo_is_an_error_on_the_page(users, petrol):
    seed(users)
    r = save(petrol, value="hat")
    assert r.status_code == 422
    assert "Számot írj be" in text(r)


def test_electric_cannot_set_wear(users, electric):
    seed(users)
    assert save(electric).status_code == 403
    assert save(electric, "electric_price", "0,45").status_code == 303


def test_petrol_cannot_change_the_colleagues_numbers(users, petrol):
    seed(users)
    assert save(petrol, "electric_price", "0,45").status_code == 403


def test_a_page_left_open_over_the_month_end_means_what_it_said(users, petrol, on):
    seed(users)
    assert '<option value="2027-03"' in petrol.get("/settings").text
    on("2027-03-01")
    save(petrol, when="2027-03")
    assert wear(users) == [6, 6, 8]
    r = save(petrol, value="9", when="2027-02")
    assert r.status_code == 422 and "Válaszd ki" in text(r)
    assert wear(users) == [6, 6, 8]


def test_a_typo_keeps_the_chosen_month(users, petrol):
    seed(users, d18="petrol")
    r = save(petrol, value="hat", when="only:2027-01")
    assert '<option value="only:2027-01" selected' in r.text


@pytest.mark.parametrize("key, typo", [
    ("petrol_price", "175"), ("petrol_use", "62"), ("wear", "600"), ("shared_km", "2000"),
    ("electric_price", "39"), ("electric_use", "194")])
def test_a_forgotten_comma_is_noticed(users, petrol, key, typo):
    r = save(petrol, key, typo)
    assert r.status_code == 422 and "Ez túl sok" in text(r)
