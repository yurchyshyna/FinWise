"""Автентифікація: хешування паролів (scrypt) і токени доступу формату JWT (HS256).

Використано лише стандартну бібліотеку Python, щоб не додавати нових залежностей.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import time

from fastapi import Depends, HTTPException, Request

from .config import settings

TOKEN_TTL_SECONDS = 7 * 24 * 3600
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


def normalize_email(email: str) -> str:
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email)) and len(email) <= 254


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        check = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(check.hex(), digest)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(message: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest())


def create_token(user_id: int, secret: str | None = None, ttl: int = TOKEN_TTL_SECONDS) -> str:
    secret = secret or settings.auth_secret
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"sub": str(user_id), "exp": int(time.time()) + ttl}).encode())
    message = f"{header}.{payload}"
    return f"{message}.{_sign(message, secret)}"


def decode_token(token: str, secret: str | None = None) -> int | None:
    """Повертає id користувача або None, якщо токен хибний чи прострочений."""
    secret = secret or settings.auth_secret
    try:
        header, payload, signature = token.split(".")
        if not hmac.compare_digest(signature, _sign(f"{header}.{payload}", secret)):
            return None
        data = json.loads(_unb64(payload))
        if data["exp"] < time.time():
            return None
        return int(data["sub"])
    except (ValueError, KeyError, TypeError):
        return None


def current_user_id(request: Request) -> int:
    """Залежність FastAPI: витягує id користувача із заголовка Authorization: Bearer."""
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    user_id = decode_token(token) if scheme.lower() == "bearer" and token else None
    if user_id is None:
        raise HTTPException(status_code=401, detail="Потрібен вхід у систему")
    return user_id


CurrentUser = Depends(current_user_id)
