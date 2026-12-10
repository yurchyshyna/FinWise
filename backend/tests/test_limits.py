from fastapi.testclient import TestClient

from app import auth, limits, main, worker

client = TestClient(main.app)
AUTH = {"Authorization": "Bearer " + auth.create_token(1)}


def row(spent, amount=1000, notified=False, **extra):
    base = {"id": 1, "user_id": 1, "category": "Кафе і ресторани",
            "monthly_amount": amount, "spent": spent, "notified": notified}
    return {**base, **extra}


def test_find_exceeded():
    rows = [row(500), row(1000, id=2), row(1500, id=3), row(1500, id=4, notified=True)]
    assert [r["id"] for r in limits.find_exceeded(rows)] == [2, 3]


def test_status_of():
    assert limits.status_of(100, 1000) == "ok"
    assert limits.status_of(800, 1000) == "warning"
    assert limits.status_of(1000, 1000) == "exceeded"
    assert limits.status_of(5, 0) == "ok"


def test_message_text():
    text = limits.message_for(row(1200.5))
    assert "Кафе і ресторани" in text
    assert "1200.50" in text and "1000.00" in text


def test_send_telegram_without_token(monkeypatch):
    monkeypatch.setattr(limits.settings, "telegram_bot_token", "")
    assert limits.send_telegram("123", "привіт") is False


def test_worker_creates_notification_once(monkeypatch):
    recorded = []
    monkeypatch.setattr(worker.db, "all_limits", lambda: [row(1300), row(100, id=2)])
    monkeypatch.setattr(worker.db, "get_user", lambda uid: {"telegram_chat_id": "42"})
    monkeypatch.setattr(worker.limits, "send_telegram", lambda chat, text: True)
    monkeypatch.setattr(
        worker.db, "record_notification",
        lambda user_id, limit_id, text, channel: recorded.append((user_id, limit_id, channel)),
    )
    assert worker.check_limits() == 1
    assert recorded == [(1, 1, "telegram")]


def test_worker_falls_back_to_app_channel(monkeypatch):
    recorded = []
    monkeypatch.setattr(worker.db, "all_limits", lambda: [row(2000)])
    monkeypatch.setattr(worker.db, "get_user", lambda uid: {"telegram_chat_id": None})
    monkeypatch.setattr(worker.limits, "send_telegram", lambda chat, text: False)
    monkeypatch.setattr(
        worker.db, "record_notification",
        lambda user_id, limit_id, text, channel: recorded.append(channel),
    )
    assert worker.check_limits() == 1
    assert recorded == ["app"]


def test_list_limits_endpoint(monkeypatch):
    monkeypatch.setattr(
        main.db, "list_limits",
        lambda user_id: [row(900, id=7, category="Продукти")],
    )
    response = client.get("/api/limits", headers=AUTH)
    assert response.status_code == 200
    item = response.json()[0]
    assert item["status"] == "warning" and item["category"] == "Продукти"


def test_set_limit(monkeypatch):
    saved = {}

    def fake_upsert(user_id, category, amount):
        saved["args"] = (user_id, category, amount)
        return {"id": 1, "category": category, "monthly_amount": amount}

    monkeypatch.setattr(main.db, "upsert_limit", fake_upsert)
    response = client.put(
        "/api/limits", json={"category": " Продукти ", "monthly_amount": 5000}, headers=AUTH
    )
    assert response.status_code == 200
    assert saved["args"] == (1, "Продукти", 5000)


def test_set_limit_invalid():
    response = client.put(
        "/api/limits", json={"category": "Продукти", "monthly_amount": 0}, headers=AUTH
    )
    assert response.status_code == 422


def test_delete_limit(monkeypatch):
    monkeypatch.setattr(main.db, "delete_limit", lambda user_id, limit_id: limit_id == 1)
    assert client.delete("/api/limits/1", headers=AUTH).status_code == 204
    assert client.delete("/api/limits/2", headers=AUTH).status_code == 404


def test_limits_require_login():
    assert client.get("/api/limits").status_code == 401
    assert client.get("/api/notifications").status_code == 401


def test_notifications_list(monkeypatch):
    monkeypatch.setattr(
        main.db, "list_notifications",
        lambda user_id: [{"id": 1, "channel": "app", "text": "тест"}],
    )
    response = client.get("/api/notifications", headers=AUTH)
    assert response.json()[0]["text"] == "тест"
