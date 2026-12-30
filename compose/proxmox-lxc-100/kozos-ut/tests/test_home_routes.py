import pytest

from tests.helpers import day, seed, text

FIVE = dict(d18="petrol", d19="petrol", d20="petrol", d21="electric", d22="electric")


@pytest.fixture(autouse=True)
def _today(on):
    on("2027-01-25")


def tap(c, car, date="2027-01-25"):
    return c.post("/today", data={"date": date, "car": car})


def test_logged_out_goes_to_login(client):
    assert client.get("/").headers["location"] == "/login"


def test_one_tap_records_and_redirects(users, petrol):
    r = tap(petrol, "petrol")
    assert (r.status_code, r.headers["location"]) == (303, "/")
    assert day(users, "2027-01-25").car == "petrol"


def test_stale_today_card_writes_nothing(users, petrol):
    """A phone left open since yesterday must not overwrite yesterday."""
    tap(petrol, "electric")
    r = tap(petrol, "petrol", date="2027-01-24")
    assert r.headers["location"] == "/?stale=1"
    assert day(users, "2027-01-24") is None
    assert day(users, "2027-01-25").car == "electric"
    assert "Közben új nap kezdődött" in text(petrol.get("/?stale=1"))


def test_selected_button_sends_clear(users, petrol):
    page = petrol.get("/").text
    assert 'value="petrol"' in page and 'value="clear"' not in page
    tap(petrol, "petrol")
    page = petrol.get("/").text
    assert 'value="petrol"' not in page and page.count('value="clear"') == 1
    assert 'aria-pressed="true"' in page
    tap(petrol, "clear")
    assert day(users, "2027-01-25") is None


def test_who_recorded_it(petrol, electric):
    tap(electric, "none")
    assert "Rögzítve: Béla, " in text(petrol.get("/"))


def test_nonsense_is_refused(users, petrol):
    assert tap(petrol, "bicikli").status_code == 422
    assert day(users, "2027-01-25") is None


def test_both_see_the_same_debt_in_their_own_words(users, petrol, electric):
    seed(users, **FIVE)
    assert "Béla eddig 4,66 €-val tartozik." in text(petrol.get("/"))
    assert "Eddig 4,66 €-val tartozol." in text(electric.get("/"))


def test_the_other_way_round(users, petrol, electric):
    seed(users, d18="electric")
    assert "Eddig 2,71 €-val tartozol." in text(petrol.get("/"))
    assert "Anna eddig 2,71 €-val tartozik." in text(electric.get("/"))


def test_zero_balance_says_so(users, petrol):
    seed(users, d18="none")
    assert "Nincs tartozás." in text(petrol.get("/"))


def test_buttons_carry_the_price_from_the_viewers_side(users, petrol, electric):
    seed(users)
    mine, theirs = text(petrol.get("/")), text(electric.get("/"))
    assert "A te autód +3,36 €" in mine and "Béla autója −2,71 €" in mine
    assert "A te autód +2,71 €" in theirs and "Anna autója −3,36 €" in theirs


def test_home_without_shared_km_asks_for_setup(users, petrol, electric):
    seed(users, skip=("shared_km",), d18="petrol")
    mine, theirs = petrol.get("/"), electric.get("/")
    assert "közös út" in text(mine) and 'href="/settings"' in mine.text
    assert "Még nincs beállítva." in text(theirs)
    assert "€" not in text(mine) and "€" not in text(theirs)
    tap(petrol, "petrol")
    assert day(users, "2027-01-25").car == "petrol"


def test_last_three_recorded_days(users, petrol):
    seed(users, **FIVE)
    page = text(petrol.get("/"))
    assert "péntek" in page and "csütörtök" in page and "szerda" in page
    assert "kedd" not in page


def test_paid_older_month_line(users, petrol, electric, on):
    """An ended unpaid month has its own line until it is paid."""
    seed(users, **FIVE)
    assert "Január:" not in text(petrol.get("/"))
    on("2027-02-01")
    assert "Január: 4,66 €" in text(petrol.get("/"))
    assert "Január: 4,66 €" in text(electric.get("/"))


def test_an_ended_month_at_zero_still_waits_for_closing(users, petrol, electric, on):
    """Its empty days would never be looked at otherwise."""
    seed(users, d18="none")
    on("2027-02-01")
    for c in (petrol, electric):
        page = c.get("/")
        assert "Január: 0,00 €" in text(page) and "/month/2027-01/settle" in page.text
