import time

from fastapi.testclient import TestClient

from app import auth, main

client = TestClient(main.app)


def test_password_hash_roundtrip():
    stored = auth.hash_password("secret-pass-1")
    assert stored != "secret-pass-1"
    assert auth.verify_password("secret-pass-1", stored)
    assert not auth.verify_password("other-pass-1", stored)


def test_password_hash_is_salted():
    assert auth.hash_password("same-password") != auth.hash_password("same-password")


def test_verify_password_bad_format():
    assert not auth.verify_password("x", "not-a-hash")


def test_token_roundtrip():
    token = auth.create_token(42)
    assert auth.decode_token(token) == 42


def test_token_tampered_or_wrong_secret():
    token = auth.create_token(42)
    header, payload, signature = token.split(".")
    fake_payload = auth._b64(b'{"sub": "1", "exp": 9999999999}')
    forged = f"{header}.{fake_payload}.{signature}"
    assert auth.decode_token(forged) is None
    assert auth.decode_token(token, secret="інший-секрет") is None
    assert auth.decode_token("сміття") is None


def test_token_expired():
    token = auth.create_token(7, ttl=-1)
    time.sleep(0.01)
    assert auth.decode_token(token) is None


def test_email_validation():
    assert auth.is_valid_email("user@example.com")
    assert not auth.is_valid_email("user@example")
    assert not auth.is_valid_email("без-пошти")
    assert auth.normalize_email("  User@Example.COM ") == "user@example.com"


def test_register_ok(monkeypatch):
    monkeypatch.setattr(
        main.db,
        "create_user",
        lambda email, password_hash: {
            "id": 5, "email": email, "monthly_income": None, "telegram_chat_id": None,
        },
    )
    response = client.post(
        "/api/auth/register", json={"email": "New@Example.com", "password": "password123"}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["user"]["email"] == "new@example.com"
    assert auth.decode_token(data["token"]) == 5


def test_register_duplicate(monkeypatch):
    monkeypatch.setattr(main.db, "create_user", lambda email, password_hash: None)
    response = client.post(
        "/api/auth/register", json={"email": "a@b.co", "password": "password123"}
    )
    assert response.status_code == 409


def test_register_short_password_and_bad_email():
    short = client.post("/api/auth/register", json={"email": "a@b.co", "password": "123"})
    assert short.status_code == 422
    bad = client.post(
        "/api/auth/register", json={"email": "не-пошта", "password": "password123"}
    )
    assert bad.status_code == 422


def test_login_ok_and_wrong_password(monkeypatch):
    user = {
        "id": 9, "email": "a@b.co", "password_hash": auth.hash_password("password123"),
        "monthly_income": None, "telegram_chat_id": None,
    }
    monkeypatch.setattr(main.db, "get_user_by_email", lambda email: user)
    ok = client.post("/api/auth/login", json={"email": "a@b.co", "password": "password123"})
    assert ok.status_code == 200
    assert auth.decode_token(ok.json()["token"]) == 9
    bad = client.post("/api/auth/login", json={"email": "a@b.co", "password": "wrongpass1"})
    assert bad.status_code == 401


def test_login_unknown_user(monkeypatch):
    monkeypatch.setattr(main.db, "get_user_by_email", lambda email: None)
    response = client.post(
        "/api/auth/login", json={"email": "no@one.co", "password": "password123"}
    )
    assert response.status_code == 401


def test_me_requires_token_and_rejects_garbage():
    assert client.get("/api/me").status_code == 401
    response = client.get("/api/me", headers={"Authorization": "Bearer abc.def.ghi"})
    assert response.status_code == 401


def test_update_profile(monkeypatch):
    saved = {}

    def fake_update(user_id, fields):
        saved.update(fields)
        return {"id": user_id, "email": "a@b.co", "monthly_income": 30000,
                "telegram_chat_id": None}

    monkeypatch.setattr(main.db, "update_user", fake_update)
    headers = {"Authorization": "Bearer " + auth.create_token(3)}
    response = client.patch("/api/me", json={"monthly_income": 30000}, headers=headers)
    assert response.status_code == 200
    assert saved == {"monthly_income": 30000}
