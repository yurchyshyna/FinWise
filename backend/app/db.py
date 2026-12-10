"""PostgreSQL."""

import psycopg
from psycopg.rows import dict_row

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id               SERIAL PRIMARY KEY,
    email            TEXT NOT NULL UNIQUE,
    password_hash    TEXT NOT NULL,
    monthly_income   NUMERIC(12, 2),
    telegram_chat_id TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transactions (
    id          SERIAL PRIMARY KEY,
    amount      NUMERIC(12, 2) NOT NULL,
    category    TEXT NOT NULL DEFAULT 'Інші витрати',
    description TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT 'manual',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS user_id INT REFERENCES users(id);
CREATE INDEX IF NOT EXISTS idx_transactions_user_created
    ON transactions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS limits (
    id              SERIAL PRIMARY KEY,
    user_id         INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category        TEXT NOT NULL,
    monthly_amount  NUMERIC(12, 2) NOT NULL CHECK (monthly_amount > 0),
    notified_month  TEXT,
    UNIQUE (user_id, category)
);

CREATE TABLE IF NOT EXISTS notifications (
    id         SERIAL PRIMARY KEY,
    user_id    INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    limit_id   INT REFERENCES limits(id) ON DELETE SET NULL,
    channel    TEXT NOT NULL DEFAULT 'app',
    text       TEXT NOT NULL,
    sent_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

MONTH_START = "date_trunc('month', now())"


def connect():
    return psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        row_factory=dict_row,
        connect_timeout=5,
    )


def init_db() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)


def ping() -> None:
    with connect() as conn:
        conn.execute("SELECT 1")


def create_user(email: str, password_hash: str) -> dict | None:
    """Створює користувача. Повертає None, якщо така пошта вже зареєстрована."""
    with connect() as conn:
        return conn.execute(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s) "
            "ON CONFLICT (email) DO NOTHING "
            "RETURNING id, email, monthly_income, telegram_chat_id",
            (email, password_hash),
        ).fetchone()


def get_user_by_email(email: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "SELECT id, email, password_hash, monthly_income, telegram_chat_id "
            "FROM users WHERE email = %s",
            (email,),
        ).fetchone()


def get_user(user_id: int) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "SELECT id, email, monthly_income, telegram_chat_id FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()


def update_user(user_id: int, fields: dict) -> dict | None:
    """Оновлює дозволені поля профілю (місячний дохід, чат Telegram)."""
    allowed = {"monthly_income", "telegram_chat_id"}
    items = [(k, v) for k, v in fields.items() if k in allowed]
    if items:
        sets = ", ".join(f"{k} = %s" for k, _ in items)
        with connect() as conn:
            conn.execute(
                f"UPDATE users SET {sets} WHERE id = %s",
                [v for _, v in items] + [user_id],
            )
    return get_user(user_id)


def list_transactions(user_id: int, limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, amount, category, description, source, created_at "
            "FROM transactions WHERE user_id = %s ORDER BY created_at DESC LIMIT %s",
            (user_id, limit),
        ).fetchall()
    return rows


def add_transaction(
    user_id: int, amount: float, category: str, description: str
) -> dict:
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO transactions (user_id, amount, category, description) "
            "VALUES (%s, %s, %s, %s) "
            "RETURNING id, amount, category, description, source, created_at",
            (user_id, amount, category, description),
        ).fetchone()
    return row


def add_transactions(user_id: int, items: list[dict]) -> int:
    """Масово додає операції (імпорт виписки). Повертає кількість доданих."""
    rows = [{**item, "user_id": user_id} for item in items]
    with connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO transactions "
                "(user_id, amount, category, description, source, created_at) "
                "VALUES (%(user_id)s, %(amount)s, %(category)s, %(description)s, "
                "%(source)s, %(created_at)s)",
                rows,
            )
    return len(rows)


LIMITS_SQL = (
    "SELECT l.id, l.user_id, l.category, l.monthly_amount, "
    "COALESCE(SUM(t.amount), 0) AS spent, "
    "(l.notified_month = to_char(now(), 'YYYY-MM')) AS notified "
    "FROM limits l LEFT JOIN transactions t "
    "ON t.user_id = l.user_id AND t.category = l.category "
    f"AND t.created_at >= {MONTH_START} "
)


def list_limits(user_id: int) -> list[dict]:
    """Ліміти користувача з сумою витрат за поточний місяць."""
    with connect() as conn:
        return conn.execute(
            LIMITS_SQL + "WHERE l.user_id = %s GROUP BY l.id ORDER BY l.category",
            (user_id,),
        ).fetchall()


def all_limits() -> list[dict]:
    """Усі ліміти всіх користувачів (для фонової перевірки воркером)."""
    with connect() as conn:
        return conn.execute(LIMITS_SQL + "GROUP BY l.id ORDER BY l.id").fetchall()


def upsert_limit(user_id: int, category: str, amount: float) -> dict:
    """Створює або змінює ліміт категорії; після зміни сповіщення можливе знову."""
    with connect() as conn:
        return conn.execute(
            "INSERT INTO limits (user_id, category, monthly_amount) VALUES (%s, %s, %s) "
            "ON CONFLICT (user_id, category) DO UPDATE "
            "SET monthly_amount = EXCLUDED.monthly_amount, notified_month = NULL "
            "RETURNING id, category, monthly_amount",
            (user_id, category, amount),
        ).fetchone()


def delete_limit(user_id: int, limit_id: int) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM limits WHERE id = %s AND user_id = %s", (limit_id, user_id)
        )
        return cur.rowcount > 0


def record_notification(user_id: int, limit_id: int, text: str, channel: str) -> None:
    """Зберігає сповіщення й позначає ліміт як такий, про який уже повідомлено."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO notifications (user_id, limit_id, channel, text) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, limit_id, channel, text),
        )
        conn.execute(
            "UPDATE limits SET notified_month = to_char(now(), 'YYYY-MM') WHERE id = %s",
            (limit_id,),
        )


def list_notifications(user_id: int, limit: int = 20) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT id, channel, text, sent_at FROM notifications "
            "WHERE user_id = %s ORDER BY sent_at DESC LIMIT %s",
            (user_id, limit),
        ).fetchall()
