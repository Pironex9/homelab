import pytest

from tests.conftest import TOKEN

AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def _today(on):
    on("2027-01-25")


@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer rossz", TOKEN, f"Basic {TOKEN}",
                                    "Bearer árvíztűrő".encode("latin-1", "replace")])
def test_api_today_needs_the_token(client, header):
    headers = {} if header is None else {"Authorization": header}
    assert client.get("/api/today", headers=headers).status_code == 401


def test_a_login_is_not_a_token(petrol):
    assert petrol.get("/api/today").status_code == 401


def test_api_today_remind(petrol, client):
    def ask():
        r = client.get("/api/today", headers=AUTH)
        assert r.status_code == 200
        return r.json()
    assert ask() == {"date": "2027-01-25", "remind": True}
    for car, remind in (("petrol", False), ("clear", True), ("none", False)):
        petrol.post("/today", data={"date": "2027-01-25", "car": car})
        assert ask()["remind"] is remind


def test_no_reminder_before_the_first_shared_day(client, on):
    on("2027-01-14")
    assert client.get("/api/today", headers=AUTH).json()["remind"] is False
    on("2027-01-15")
    assert client.get("/api/today", headers=AUTH).json()["remind"] is True
