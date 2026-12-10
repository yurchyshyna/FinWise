"""Джерела операцій: спільний інтерфейс і реалізація для CSV-виписки.

Інтерфейс TransactionSource дозволяє пізніше додати реалізацію для банківського API
(BankApiSource), не змінюючи решту системи (ADR-0003).
"""

import csv
import io
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Protocol

from .categorizer import categorize, is_own_transfer

DATE_FORMATS = ("%d.%m.%Y", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S")


class CsvFormatError(ValueError):
    """Файл виписки має неочікуваний формат."""


class TransactionSource(Protocol):
    def fetch(self) -> list[dict]:
        """Повертає список витрат: amount (>0), category, description, created_at, source."""


def _parse_date(value: str) -> datetime:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise CsvFormatError(f"Невідомий формат дати: {value!r}")


def _parse_amount(value: str) -> Decimal:
    cleaned = value.strip().replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        raise CsvFormatError(f"Некоректна сума: {value!r}")


class CsvSource:
    """Виписка у форматі CSV з колонками date, amount, description (роздільник , або ;).

    Від'ємна сума – витрата, додатна – надходження (пропускається).
    Перекази між власними рахунками також пропускаються.
    """

    def __init__(self, text: str):
        self.text = text.lstrip("﻿")

    def fetch(self) -> list[dict]:
        sample = self.text[:2048]
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.DictReader(io.StringIO(self.text), delimiter=delimiter)
        fields = {(f or "").strip().lower() for f in (reader.fieldnames or [])}
        if not {"date", "amount", "description"} <= fields:
            raise CsvFormatError("Очікуються колонки: date, amount, description")
        result = []
        for raw in reader:
            row = {(k or "").strip().lower(): (v or "") for k, v in raw.items()}
            amount = _parse_amount(row["amount"])
            description = row["description"].strip()
            if amount >= 0 or is_own_transfer(description):
                continue
            result.append({
                "amount": -amount,
                "category": categorize(description),
                "description": description,
                "created_at": _parse_date(row["date"]),
                "source": "csv",
            })
        return result
