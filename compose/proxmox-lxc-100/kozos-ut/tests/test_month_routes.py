import json
import re

import pytest

from app.models import Extra
from app.services import months
from tests.helpers import D, day, pay_january, seed, text

FIVE = dict(d18="petrol", d19="petrol", d20="petrol", d21="electric", d22="electric")
MONTH = "/month/2027-01"


@pytest.fixture(autouse=True)
def _today(on):
    on("2027-01-25")


@pytest.fixture
def app(users):
    seed(users, **FIVE)
    return users


def post_day(c, date, car):
    return c.post(f"/day/{date}", data={"date": date, "car": car})


def test_logged_out_goes_to_login(client):
    for path in (MONTH, "/day/2027-01-18", "/price/2027-01", "/extras"):
        assert client.get(path).headers["location"] == "/login"


def test_forgotten_day_is_filled_in_from_the_month(users, electric):
    seed(users, d18="petrol")
    assert 'href="/day/2027-01-19"' in electric.get(MONTH).text
    page = text(electric.get("/day/2027-01-19"))
    assert "január 19., kedd" in page and "A te autód +2,71 €" in page
    r = post_day(electric, "2027-01-19", "electric")
    assert (r.status_code, r.headers["location"]) == (303, MONTH)
    assert day(users, "2027-01-19").car == "electric"
    post_day(electric, "2027-01-19", "clear")
    assert day(users, "2027-01-19") is None


def test_month_totals_from_both_sides(app, petrol, electric):
    mine, theirs = text(petrol.get(MONTH)), text(electric.get(MONTH))
    assert "Béla 4,66 €-val tartozik." in mine and "4,66 €-val tartozol." in theirs
    assert "3 nap, napi 3,36 € +10,08 €" in mine and "2 nap, napi 2,71 € −5,42 €" in mine
    assert "3 nap, napi 3,36 € −10,08 €" in theirs and "2 nap, napi 2,71 € +5,42 €" in theirs


def test_the_calendar_says_whose_car_it_was(app, petrol):
    post_day(petrol, "2027-01-15", "none")
    page = petrol.get(MONTH).text
    for label in ("január 18., hétfő: A te autód", "január 21., csütörtök: Béla autója",
                  "január 15., péntek: Külön", "január 25., hétfő: üres"):
        assert f'aria-label="{label}' in page
    assert 'href="/day/2027-01-26"' not in page   # tomorrow


def test_a_weekend_column_only_when_recorded(app, petrol):
    assert 'href="/day/2027-01-16"' not in petrol.get(MONTH).text
    post_day(petrol, "2027-01-16", "petrol")
    assert 'href="/day/2027-01-16"' in petrol.get(MONTH).text


def test_bad_month_or_date_is_404(app, petrol):
    for path in ("/month/2027-13", "/month/0000-01", "/month/2027-1", "/month/2027-02",
                 "/price/2027-13", "/price/2027-02", "/day/2027-02-30", "/day/20270118",
                 "/day/2027-01-26"):
        assert petrol.get(path).status_code == 404, path
    assert post_day(petrol, "2027-01-26", "petrol").status_code == 404
    assert post_day(petrol, "2027-02-30", "petrol").status_code == 404
    assert post_day(petrol, "2027-01-20", "bicikli").status_code == 422


def test_month_steps(app, petrol, on):
    assert "/month/2026-12" not in petrol.get(MONTH).text   # before the start
    assert "/month/2027-02" not in petrol.get(MONTH).text   # not yet
    on("2027-02-01")
    assert 'href="/month/2027-02"' in petrol.get(MONTH).text
    assert f'href="{MONTH}"' in petrol.get("/month/2027-02").text


def test_breakdown_half_equals_the_day_price(app):
    with app.state.db.session() as s:
        got = months.breakdown(s, "2027-01")
        state = months.state(s, "2027-01", "2027-01-25")
    p, e = got["petrol"], got["electric"]
    assert (p["half_minor"], e["half_minor"]) == (336, 271)
    assert (p["half_minor"], e["half_minor"]) == (state.petrol_day_minor, state.electric_day_minor)
    assert (p["shared_km"], p["use_per_100"], p["unit_price"], p["wear"]) == (
        "20", "6.20", "1.743", "6")
    assert (p["measured_month"], e["measured_month"]) == ("2026-12", None)
    assert json.loads(json.dumps(got)) == got


@pytest.mark.parametrize("km, wear, price", [
    ("20", "6", "0.39"), ("13.5", "5", "0"), ("12.5", "0", "0.39"), ("7.3", "6.7", "0.273")])
def test_breakdown_always_adds_up(users, km, wear, price):
    from app.models import Rate
    seed(users)
    with users.state.db.session() as s:
        for key, value in (("shared_km", km), ("wear", wear), ("electric_price", price)):
            s.query(Rate).filter_by(key=key).one().value = value
        s.flush()
        for car in months.breakdown(s, "2027-01").values():
            assert car["energy_minor"] + car["wear_minor"] == car["total_minor"]
            assert car["total_minor"] == 2 * car["half_minor"]
            assert car["wear_minor"] == 0 if D(wear) == 0 else car["wear_minor"] > 0
        assert (car["energy_minor"] == 0) == (D(price) == 0)


def test_price_page(app, petrol, electric):
    for c in (petrol, electric):
        page = text(c.get("/price/2027-01"))
        assert "6,2 l/100 km" in page and "1,743 €/l" in page
        assert "a decemberi tankolásokból" in page
        assert "19,4 kWh/100 km" in page and "0,39 €/kWh" in page
        assert "3,36 €" in page and "2,71 €" in page


def test_price_page_before_any_measurement(users, petrol):
    seed(users, fills=[])
    assert "kezdőérték" in text(petrol.get("/price/2027-01"))


def test_breakdown_hides_fill_ups_from_electric(app, petrol, electric):
    for path in ("/", MONTH, "/price/2027-01", "/day/2027-01-20"):
        response = electric.get(path)
        assert response.status_code == 200, path
        page = response.text
        for secret in ("84655", "84 655", "85323", "85 323", "668", "655", "1323", "1 323",
                       "2026-12-", "december 14", "december 27", "71,99", "41,4"):
            assert secret not in page, (path, secret)


def test_missing_setting(users, petrol):
    seed(users, skip=("wear",), d18="petrol")
    assert "€" not in text(petrol.get(MONTH))
    assert petrol.get("/price/2027-01").headers["location"] == "/"
    assert "€" not in text(petrol.get("/day/2027-01-18"))


ITEM = {"form_id": "x1", "date": "2027-01-20", "amount": "2,00", "note": "parkolás"}


def add_item(c, app, owes="electric", **kw):
    from app.models import User
    with app.state.db.session() as s:
        owed_by = s.query(User).filter_by(car=owes).one().id
    return c.post("/extras", data=ITEM | {"owed_by": owed_by} | kw)


def test_item_is_added_and_removed(app, petrol, electric):
    r = add_item(petrol, app)
    assert (r.status_code, r.headers["location"]) == (303, MONTH)
    add_item(petrol, app)   # the same form again
    page = petrol.get(MONTH)
    assert "Béla 6,66 €-val tartozik." in text(page)
    assert "parkolás" in text(page) and "+2,00 €" in text(page)
    assert "−2,00 €" in text(electric.get(MONTH))
    action = re.search(r'action="(/extras/\d+/delete)"', page.text)[1]
    assert electric.post(action).headers["location"] == MONTH
    assert "Béla 4,66 €-val tartozik." in text(petrol.get(MONTH))
    assert petrol.post("/extras/99/delete").status_code == 404


def test_item_form_does_not_guess_who_owes(app, petrol):
    page = petrol.get("/extras?month=2027-01").text
    assert "checked" not in page and page.count('name="owed_by"') == 2


@pytest.mark.parametrize("typed, says", [
    ({"amount": "sok"}, "összeg"), ({"note": " "}, "Írd be"), ({"owed_by": ""}, "Válaszd ki"),
    ({"owed_by": "99"}, "Válaszd ki"), ({"date": "2027-01-26"}, "Jövő"),
    ({"date": "20270120"}, "dátum")])
def test_a_typo_keeps_the_item_filled_in(app, petrol, typed, says):
    r = add_item(petrol, app, **typed)
    assert r.status_code == 422 and says in text(r)
    if "amount" not in typed:
        assert 'value="2,00"' in r.text
    with app.state.db.session() as s:
        assert s.query(Extra).count() == 0


def test_paid_month_is_closed(app, petrol):
    add_item(petrol, app)
    with app.state.db.session() as s:
        pay_january(s)
        item = s.query(Extra).one().id
    page = petrol.get(MONTH)
    assert "/day/" not in page.text and "/extras" not in page.text
    for r in (post_day(petrol, "2027-01-19", "none"), add_item(petrol, app, form_id="x2"),
              petrol.post(f"/extras/{item}/delete"), petrol.get("/day/2027-01-19")):
        assert (r.status_code, r.headers["location"]) == (303, MONTH + "?closed=1")
    assert "már ki van fizetve" in text(petrol.get(MONTH + "?closed=1"))
    assert day(app, "2027-01-19").car == "petrol"


def test_home_leads_to_month_day_and_price(app, petrol):
    page = petrol.get("/").text
    for path in (MONTH, "/day/2027-01-22", "/price/2027-01"):
        assert f'href="{path}"' in page


def test_an_item_shows_without_prices(users, petrol):
    seed(users, skip=("wear",))
    add_item(petrol, users)
    page = petrol.get(MONTH)
    assert "parkolás" in text(page) and "+2,00 €" in text(page) and "/delete" in page.text


def test_back_button_and_a_corrected_item_is_not_lost(app, petrol):
    add_item(petrol, app)
    r = add_item(petrol, app, amount="3,00")
    assert r.status_code == 409
    assert "már elmentetted" in text(r) and 'value="3,00"' in r.text
    assert 'name="form_id" value="x1"' not in r.text


def test_an_item_cannot_land_in_a_month_no_page_shows(app, petrol):
    assert add_item(petrol, app, date="0027-01-20").status_code == 422
    assert post_day(petrol, "0027-01-20", "petrol").status_code == 404
