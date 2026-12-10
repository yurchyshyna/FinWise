import logging
import os
import pathlib
import signal
import time

from . import db, limits

HEARTBEAT_FILE = pathlib.Path("/tmp/worker-heartbeat")
INTERVAL = int(os.environ.get("WORKER_INTERVAL_SECONDS", "30"))

running = True


def stop(signum, frame):
    """Коректне завершення при сигналі SIGTERM (фактор IX з 12-Factor App)."""
    global running
    logging.info("Отримано сигнал зупинки, завершую роботу")
    running = False


def check_limits() -> int:
    """Перевіряє ліміти всіх користувачів і створює сповіщення. Повертає їх кількість."""
    sent = 0
    for row in limits.find_exceeded(db.all_limits()):
        text = limits.message_for(row)
        user = db.get_user(row["user_id"]) or {}
        delivered = limits.send_telegram(user.get("telegram_chat_id") or "", text)
        db.record_notification(
            row["user_id"], row["id"], text, "telegram" if delivered else "app"
        )
        logging.info(
            "Сповіщення про ліміт: користувач %s, %s", row["user_id"], row["category"]
        )
        sent += 1
    return sent


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logging.info("Воркер запущено, інтервал %s с", INTERVAL)

    while running:
        try:
            db.ping()
            HEARTBEAT_FILE.touch()
            logging.info("Воркер працює, база доступна")
        except Exception:
            logging.exception("Не вдалося підключитися до бази")
        else:
            try:
                check_limits()
            except Exception:
                logging.exception("Не вдалося перевірити ліміти")
        for _ in range(INTERVAL):
            if not running:
                break
            time.sleep(1)


if __name__ == "__main__":
    main()
