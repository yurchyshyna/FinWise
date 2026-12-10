"""мінімальна версія для контейнеризації"""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import auth, db, limits
from .sources import CsvFormatError, CsvSource

REQUESTS = Counter(
    "http_requests_total",
    "Кількість HTTP-запитів",
    ["method", "path", "status"],
)
DURATION = Histogram(
    "http_request_duration_seconds",
    "Тривалість обробки HTTP-запитів у секундах",
    ["method", "path"],
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="FinWise API", lifespan=lifespan)


@app.middleware("http")
async def collect_metrics(request: Request, call_next):
    """Рахує запити та вимірює час відповіді (метрики RED)."""
    if request.url.path == "/metrics":
        return await call_next(request)
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        REQUESTS.labels(request.method, path, str(status)).inc()
        DURATION.labels(request.method, path).observe(time.perf_counter() - start)


class ExpenseIn(BaseModel):
    amount: float = Field(gt=0, description="Сума витрати")
    category: str = "Інші витрати"
    description: str = ""


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)


class ProfileIn(BaseModel):
    monthly_income: float | None = Field(default=None, ge=0)
    telegram_chat_id: str | None = Field(default=None, max_length=64)


class LimitIn(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    monthly_amount: float = Field(gt=0, description="Місячний ліміт, грн")


def _public(user: dict) -> dict:
    return {k: user[k] for k in ("id", "email", "monthly_income", "telegram_chat_id")}


def _credentials(data: Credentials) -> tuple[str, str]:
    email = auth.normalize_email(data.email)
    if not auth.is_valid_email(email):
        raise HTTPException(
            status_code=422, detail="Некоректна адреса електронної пошти"
        )
    return email, data.password


@app.get("/api/health")
def health():
    """Перевірка стану: API живий і бачить базу даних."""
    try:
        db.ping()
    except Exception:
        raise HTTPException(status_code=503, detail="База даних недоступна")
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201)
def register(data: Credentials):
    email, password = _credentials(data)
    user = db.create_user(email, auth.hash_password(password))
    if user is None:
        raise HTTPException(
            status_code=409, detail="Користувач з такою поштою вже існує"
        )
    return {"token": auth.create_token(user["id"]), "user": _public(user)}


@app.post("/api/auth/login")
def login(data: Credentials):
    email, password = _credentials(data)
    user = db.get_user_by_email(email)
    if user is None or not auth.verify_password(password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Невірна пошта або пароль")
    return {"token": auth.create_token(user["id"]), "user": _public(user)}


@app.get("/api/me")
def get_me(user_id: int = auth.CurrentUser):
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Користувача не знайдено")
    return _public(user)


@app.patch("/api/me")
def update_me(profile: ProfileIn, user_id: int = auth.CurrentUser):
    """Місячний дохід (UC-2) і чат Telegram для сповіщень."""
    user = db.update_user(user_id, profile.model_dump(exclude_unset=True))
    if user is None:
        raise HTTPException(status_code=401, detail="Користувача не знайдено")
    return _public(user)


@app.get("/api/transactions")
def list_transactions(user_id: int = auth.CurrentUser):
    return db.list_transactions(user_id)


@app.post("/api/transactions", status_code=201)
def add_transaction(expense: ExpenseIn, user_id: int = auth.CurrentUser):
    return db.add_transaction(
        user_id, expense.amount, expense.category, expense.description
    )


@app.post("/api/import")
async def import_csv(request: Request, user_id: int = auth.CurrentUser):
    """Імпорт виписки: тіло запиту – текст CSV (колонки date, amount, description)."""
    text = (await request.body()).decode("utf-8", errors="replace")
    try:
        items = CsvSource(text).fetch()
    except CsvFormatError as error:
        raise HTTPException(status_code=422, detail=str(error))
    added = db.add_transactions(user_id, items) if items else 0
    by_category: dict[str, int] = {}
    for item in items:
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1
    return {"imported": added, "by_category": by_category}


@app.get("/api/limits")
def list_limits(user_id: int = auth.CurrentUser):
    """Ліміти категорій із сумою витрат за поточний місяць і статусом."""
    rows = db.list_limits(user_id)
    return [
        {
            "id": row["id"],
            "category": row["category"],
            "monthly_amount": row["monthly_amount"],
            "spent": row["spent"],
            "status": limits.status_of(
                float(row["spent"]), float(row["monthly_amount"])
            ),
        }
        for row in rows
    ]


@app.put("/api/limits")
def set_limit(data: LimitIn, user_id: int = auth.CurrentUser):
    """Встановлює або змінює місячний ліміт категорії (UC-8)."""
    return db.upsert_limit(user_id, data.category.strip(), data.monthly_amount)


@app.delete("/api/limits/{limit_id}", status_code=204)
def remove_limit(limit_id: int, user_id: int = auth.CurrentUser):
    if not db.delete_limit(user_id, limit_id):
        raise HTTPException(status_code=404, detail="Ліміт не знайдено")


@app.get("/api/notifications")
def list_notifications(user_id: int = auth.CurrentUser):
    return db.list_notifications(user_id)


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Метрики у форматі Prometheus."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
