"""Логіка лімітів витрат: пошук перевищень і формування сповіщень."""

import json
import logging
import urllib.error
import urllib.request

from .config import settings


def find_exceeded(rows: list[dict]) -> list[dict]:
    """Повертає ліміти, які досягнуто або перевищено в поточному місяці.

    Кожен рядок містить: id, user_id, category, monthly_amount, spent, notified (bool).
    Ліміт вважається досягнутим, коли витрати не менші за встановлену суму.
    Про кожен ліміт сповіщають один раз за місяць (notified).
    """
    return [
        row
        for row in rows
        if float(row["spent"]) >= float(row["monthly_amount"]) and not row["notified"]
    ]


def status_of(spent: float, amount: float) -> str:
    """ok – усе гаразд, warning – витрачено понад 80 %, exceeded – ліміт досягнуто."""
    if amount <= 0:
        return "ok"
    if spent >= amount:
        return "exceeded"
    if spent >= 0.8 * amount:
        return "warning"
    return "ok"


def message_for(row: dict) -> str:
    return (
        f"Ліміт категорії «{row['category']}» досягнуто: витрачено "
        f"{float(row['spent']):.2f} грн із {float(row['monthly_amount']):.2f} грн на місяць."
    )


def send_telegram(chat_id: str, text: str) -> bool:
    """Надсилає повідомлення через Telegram Bot API. Без токена нічого не робить."""
    token = settings.telegram_bot_token
    if not token or not chat_id:
        return False
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10):
            return True
    except urllib.error.HTTPError as error:
        try:
            reason = json.loads(error.read().decode()).get("description", "")
        except Exception:
            reason = ""
        logging.warning(
            "Telegram відхилив повідомлення: HTTP %s %s", error.code, reason
        )
        return False
    except Exception as error:
        logging.warning(
            "Не вдалося надіслати повідомлення в Telegram: %s", type(error).__name__
        )
        return False
