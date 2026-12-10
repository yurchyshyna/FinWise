from fastapi.testclient import TestClient

from app import main, auth
from app.categorizer import categorize
from app.sources import CsvFormatError, CsvSource

client = TestClient(main.app)
AUTH = {"Authorization": "Bearer " + auth.create_token(1)}

SAMPLE = """date,amount,description
01.12.2026,-250.50,АТБ маркет
02.12.2026,-120,Uklon поїздка
03.12.2026,15000,Зарплата
04.12.2026,-3000,Переказ між своїми рахунками
05.12.2026,-99,Невідомий магазин
"""


def test_categorize():
    assert categorize("АТБ маркет") == "Продукти"
    assert categorize("Netflix") == "Розваги"
    assert categorize("щось незрозуміле") == "Інші витрати"


def test_csv_skips_income_and_own_transfers():
    items = CsvSource(SAMPLE).fetch()
    assert [i["category"] for i in items] == ["Продукти", "Транспорт", "Інші витрати"]
    assert all(i["amount"] > 0 for i in items)
    assert all(i["source"] == "csv" for i in items)


def test_csv_semicolon_and_decimal_comma():
    text = "date;amount;description\n2026-12-01;-1 250,40;Сільпо\n"
    items = CsvSource(text).fetch()
    assert str(items[0]["amount"]) == "1250.40"


def test_csv_wrong_format():
    try:
        CsvSource("a,b\n1,2\n").fetch()
    except CsvFormatError:
        return
    raise AssertionError("очікувалась помилка формату")


def test_import_endpoint(monkeypatch):
    monkeypatch.setattr(main.db, "add_transactions", lambda user_id, items: len(items))
    response = client.post(
        "/api/import",
        content=SAMPLE.encode("utf-8"),
        headers={"content-type": "text/csv", **AUTH},
    )
    assert response.status_code == 200
    assert response.json() == {
        "imported": 3,
        "by_category": {"Продукти": 1, "Транспорт": 1, "Інші витрати": 1},
    }


def test_import_endpoint_bad_file():
    response = client.post("/api/import", content=b"x,y\n1,2\n", headers=AUTH)
    assert response.status_code == 422
