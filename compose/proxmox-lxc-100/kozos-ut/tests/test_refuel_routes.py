import re

import pytest

from app.services import refuels
from tests.helpers import seed, text


@pytest.fixture(autouse=True)
def _today(on):
    on("2027-01-20")


@pytest.fixture
def app(users):
    seed(users)
    return users


def rows(app):
    with app.state.db.session() as s:
        return refuels.rows(s)


FORM = {"form_id": "f1", "date": "2027-01-20", "litres": "41,04", "total": "72,00",
        "odometer": "985", "tank": "full"}


def send(c, to="/refuels", **kw):
    return c.post(to, data=FORM | kw)


def test_save_and_list(app, petrol):
    r = send(petrol)
    assert (r.status_code, r.headers["location"]) == (303, "/refuels")
    saved = rows(app)[-1]
    assert (saved.odometer, saved.millilitres, saved.total_minor, saved.is_full, saved.skip) == (
        85985, 41040, 7200, 1, 0)
    page = text(petrol.get("/refuels"))
    assert "január 20., szerda" in page and "72,00 €" in page and "6,2 l/100 km" in page


def test_partial_and_skip(app, petrol):
    send(petrol, tank="part", skip="1")
    assert (rows(app)[-1].is_full, rows(app)[-1].skip) == (0, 1)


def test_every_form_has_its_own_id(app, petrol):
    ids = {re.search(r'name="form_id" value="([^"]+)"', petrol.get("/refuels").text)[1]
           for _ in range(2)}
    assert len(ids) == 2


@pytest.mark.parametrize("field, typed, says", [
    ("litres", "sok", "liter"), ("litres", "0", "liter"), ("litres", "900", "liter"),
    ("total", "ötven", "összeg"), ("total", "71.990", "összeg"), ("total", "7,20", "€/l"), ("odometer", "98", "km-óra"),
    ("odometer", "85000", "85 323"), ("date", "2027-01-21", "Jövő"), ("date", "tegnap", "dátum"),
    ("date", "20270120", "dátum"), ("date", "", "dátum")])
def test_a_typo_keeps_the_form_filled_in(app, petrol, field, typed, says):
    r = send(petrol, **{field: typed})
    assert r.status_code == 422
    assert says in text(r)
    for name in {"litres", "total", "odometer", "date"}:
        assert f'value="{(FORM | {field: typed})[name]}"' in r.text
    assert 'name="form_id" value="f1"' in r.text
    assert len(rows(app)) == 3


def test_a_strange_use_asks_first(app, petrol):
    r = send(petrol, litres="20,5")
    assert r.status_code == 422
    assert "3,1 l/100 km" in text(r) and "6,2" in text(r)
    assert "Mentés így" in text(r) and "Kimaradt egy tankolás" in text(r)
    assert len(rows(app)) == 3


def answers(response, choice):
    """What the button sends: earlier answers and this one."""
    kept = re.findall(r'type="hidden" name="answer" value="([^"]+)"', response.text)
    return kept + [re.search(rf'<button[^>]*name="answer" value="([^"]+={choice})"',
                             response.text)[1]]


def test_save_as_it_is(app, petrol):
    r = send(petrol, litres="20,5")
    assert send(petrol, litres="20,5", answer=answers(r, "yes")).status_code == 303
    assert rows(app)[-1].skip == 0


def test_a_changed_number_is_asked_about_again(app, petrol):
    sure = answers(send(petrol, litres="20,5"), "yes")
    r = send(petrol, litres="22", answer=sure)
    assert r.status_code == 422 and "3,3 l/100 km" in text(r)
    assert len(rows(app)) == 3


def test_a_corrected_number_is_saved_with_the_next_tap(app, petrol):
    sure = answers(send(petrol, litres="20,5"), "yes")
    r = send(petrol, answer=sure)   # 41,04 l now, nothing strange left
    assert r.status_code == 422 and "változtak a számok" in text(r)
    assert 'name="answer"' not in r.text
    assert send(petrol).status_code == 303


def test_missed_fill_button_saves_with_skip(app, petrol):
    r = send(petrol, litres="20,5")
    assert send(petrol, litres="20,5", answer=answers(r, "skip")).status_code == 303
    assert rows(app)[-1].skip == 1


def test_two_questions_one_after_the_other(app, petrol):
    late = dict(date="2026-12-26", odometer="300", litres="20", total="35,00")
    first = send(petrol, **late)
    second = send(petrol, **late, answer=answers(first, "yes"))
    assert second.status_code == 422 and "180,0 l/100 km" in text(second)
    assert send(petrol, **late, answer=answers(second, "skip")).status_code == 303
    assert [(r.odometer, r.skip) for r in rows(app)][2:] == [(85300, 0), (85323, 1)]


def test_the_question_names_the_tank_when_it_is_another_one(app, petrol):
    """Both on December 27: the date alone would not tell them apart."""
    r = send(petrol, f"/refuels/{rows(app)[1].id}", date="2026-12-27", odometer="85000",
             litres="62", total="108,50")
    assert "12,8 l/100 km" in text(r) and "Egy másik tankolásnál (85 323 km" in text(r)
    assert "Egy másik" not in text(send(petrol, litres="20,5"))


@pytest.mark.parametrize("junk", ["", "=", "x", "x=yes", "85985-662-20500=torolj"])
def test_a_made_up_answer_answers_nothing(app, petrol, junk):
    assert send(petrol, litres="20,5", answer=junk).status_code == 422
    assert len(rows(app)) == 3


def test_edit(app, petrol):
    last = rows(app)[-1]
    page = petrol.get(f"/refuels/{last.id}")
    assert 'value="85323"' in page.text and 'value="41,4"' in page.text
    assert 'value="71,99"' in page.text
    r = send(petrol, f"/refuels/{last.id}", date=last.date, litres="41,5", total="73,00",
             odometer="85330")
    assert r.status_code == 303
    assert (rows(app)[-1].odometer, rows(app)[-1].millilitres) == (85330, 41500)
    assert send(petrol, f"/refuels/{last.id}", odometer="330").status_code == 422


def test_delete(app, petrol):
    last = rows(app)[-1]
    assert petrol.post(f"/refuels/{last.id}/delete").headers["location"] == "/refuels"
    assert len(rows(app)) == 2
    assert petrol.get(f"/refuels/{last.id}").status_code == 404
    assert send(petrol, f"/refuels/{last.id}", odometer="85323").status_code == 404


def test_electric_gets_403_on_every_refuel_route(app, electric):
    last = rows(app)[-1]
    calls = [electric.get("/refuels"), send(electric), electric.get(f"/refuels/{last.id}"),
             send(electric, f"/refuels/{last.id}"), electric.post(f"/refuels/{last.id}/delete")]
    assert [r.status_code for r in calls] == [403] * 5
    assert len(rows(app)) == 3 and rows(app)[-1].total_minor == last.total_minor
    assert "/refuels" not in electric.get("/").text


def test_menu_has_it_for_the_petrol_user(app, petrol):
    assert 'href="/refuels"' in petrol.get("/").text


def test_back_button_and_a_correction_is_not_lost(app, petrol):
    send(petrol)
    r = send(petrol, litres="42")
    assert r.status_code == 409
    assert "már elmentetted" in text(r) and 'value="42"' in r.text
    assert 'name="form_id" value="f1"' not in r.text
    assert len(rows(app)) == 4


def test_a_late_entry_names_the_tank_it_would_spoil(app, petrol):
    r = send(petrol, date="2026-12-26", odometer="300", litres="40", total="70,00")
    assert r.status_code == 422
    assert "december 27., vasárnap" in text(r) and "180,0 l/100 km" in text(r)


def test_ids_out_of_range_are_not_records(app, petrol):
    for bad in ("0", "-1", "9" * 20):
        assert petrol.get(f"/refuels/{bad}").status_code in (404, 422), bad
        assert send(petrol, f"/refuels/{bad}").status_code in (404, 422), bad
        assert petrol.post(f"/refuels/{bad}/delete").status_code in (303, 404, 422), bad
        assert petrol.post(f"/extras/{bad}/delete").status_code in (404, 422), bad
    assert len(rows(app)) == 3
