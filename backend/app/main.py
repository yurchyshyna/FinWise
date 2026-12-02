"""мінімальна версія для контейнеризації"""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import db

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


@app.get("/api/health")
def health():
    """Перевірка стану: API живий і бачить базу даних."""
    try:
        db.ping()
    except Exception:
        raise HTTPException(status_code=503, detail="База даних недоступна")
    return {"status": "ok"}


@app.get("/api/transactions")
def list_transactions():
    return db.list_transactions()


@app.post("/api/transactions", status_code=201)
def add_transaction(expense: ExpenseIn):
    return db.add_transaction(expense.amount, expense.category, expense.description)


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Метрики у форматі Prometheus."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
