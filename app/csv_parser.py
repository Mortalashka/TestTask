"""Разбор и построчная валидация CSV-выгрузки.

Контракт столбцов и правила валидации — см. SPEC.md ("Допущения").
Решения по обработке краевых случаев, не описанные явно в SPEC.md,
отмечены комментарием "решение агента" — их стоит перепроверить с
владельцем задачи, если реальные данные окажутся другими.
"""

from __future__ import annotations

import csv
import io
import math
from datetime import date

from app.models import MerchantRecord, SkippedRow, UploadOutcome
from app.stages import REQUIRED_COLUMNS, STAGES

FIRST_PAYMENT_COLUMN = STAGES[-1].column  # "first_payment_date"
MANAGER_CONTACT_COLUMN = STAGES[0].column  # "manager_contact_date"


def _parse_date(raw: str) -> date:
    # date.fromisoformat требует ровно YYYY-MM-DD — этим и пользуемся
    # как готовым валидатором формата, а не только парсером.
    return date.fromisoformat(raw.strip())


def _parse_amount(raw: str) -> float:
    normalized = raw.strip().replace(",", ".")
    value = float(normalized)
    if not math.isfinite(value):
        # float("nan") / float("inf") / переполнение ("1e400" -> inf) не
        # бросают ValueError сами по себе, а "<= 0" их не ловит (сравнение
        # с NaN всегда False) — без этой проверки такая строка проходит
        # валидацию и роняет сериализацию отчёта в JSON. Найдено независимым
        # аудитом в сессии 2.
        raise ValueError(f"not a finite number: {raw!r}")
    return value


def _check_dates_in_order(dates: dict[str, date | None]) -> str | None:
    """Заполненные даты этапов должны идти не убывая по порядку этапов.

    Пропущенные (None) этапы в сравнении участия не принимают — это
    отдельно обрабатывает правило "цепочки" при расчёте воронки
    (app/funnel.py). Здесь ловим только явно нелогичный порядок дат:
    например, регистрация раньше первого контакта.
    """
    prev_column: str | None = None
    prev_value: date | None = None
    for stage in STAGES:
        value = dates[stage.column]
        if value is None:
            continue
        if prev_value is not None and value < prev_value:
            return (
                f"{stage.column} ({value.isoformat()}) раньше {prev_column} "
                f"({prev_value.isoformat()}) — даты этапов должны идти по порядку"
            )
        prev_column = stage.column
        prev_value = value
    return None


def parse_csv(text: str) -> tuple[UploadOutcome, list[MerchantRecord]]:
    reader = csv.DictReader(io.StringIO(text))
    header = reader.fieldnames

    if not header:
        return (
            UploadOutcome(
                accepted=False,
                structural_error="Файл пуст или не удалось прочитать заголовок CSV.",
                total_rows=0,
                valid_rows=0,
                skipped=[],
            ),
            [],
        )

    missing = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing:
        return (
            UploadOutcome(
                accepted=False,
                structural_error=(
                    "В файле не хватает обязательных столбцов: "
                    + ", ".join(missing)
                ),
                total_rows=0,
                valid_rows=0,
                skipped=[],
            ),
            [],
        )

    raw_rows = list(reader)
    total_rows = len(raw_rows)

    # Решение агента: дубли merchant_id — пропускаются ВСЕ строки с этим id
    # (не только повторные), так как нет способа понять, какая из них верная.
    id_counts: dict[str, int] = {}
    for row in raw_rows:
        mid = (row.get("merchant_id") or "").strip()
        if mid:
            id_counts[mid] = id_counts.get(mid, 0) + 1
    duplicate_ids = {mid for mid, count in id_counts.items() if count > 1}

    records: list[MerchantRecord] = []
    skipped: list[SkippedRow] = []

    for offset, row in enumerate(raw_rows):
        row_number = offset + 2  # 1 — заголовок, данные начинаются со 2-й строки
        reason = _validate_and_build(row, row_number, duplicate_ids)
        if isinstance(reason, str):
            skipped.append(SkippedRow(row_number=row_number, reason=reason))
        else:
            records.append(reason)

    outcome = UploadOutcome(
        accepted=True,
        structural_error=None,
        total_rows=total_rows,
        valid_rows=len(records),
        skipped=skipped,
    )
    return outcome, records


def _validate_and_build(
    row: dict, row_number: int, duplicate_ids: set[str]
) -> str | MerchantRecord:
    merchant_id = (row.get("merchant_id") or "").strip()
    if not merchant_id:
        return "merchant_id пуст"
    if merchant_id in duplicate_ids:
        return f"дубликат merchant_id ({merchant_id})"

    manager = (row.get("manager") or "").strip()
    if not manager:
        return "manager пуст"

    source = (row.get("source") or "").strip()
    if not source:
        return "source пуст"

    dates: dict[str, date | None] = {}
    for stage in STAGES:
        raw_value = (row.get(stage.column) or "").strip()
        if not raw_value:
            if stage.column == MANAGER_CONTACT_COLUMN:
                return f"{stage.column} пуст, это обязательное поле"
            dates[stage.column] = None
            continue
        try:
            dates[stage.column] = _parse_date(raw_value)
        except ValueError:
            return f"{stage.column}: неверный формат даты, ожидается YYYY-MM-DD"

    order_error = _check_dates_in_order(dates)
    if order_error is not None:
        return order_error

    raw_amount = (row.get("payment_amount") or "").strip()
    has_payment_date = dates[FIRST_PAYMENT_COLUMN] is not None

    if has_payment_date and not raw_amount:
        return "first_payment_date заполнен, а payment_amount пуст"
    if not has_payment_date and raw_amount:
        return "payment_amount указан, а first_payment_date пуст"

    payment_amount: float | None = None
    if raw_amount:
        try:
            payment_amount = _parse_amount(raw_amount)
        except ValueError:
            return "payment_amount: не удалось разобрать как число"
        if payment_amount <= 0:
            return "payment_amount должен быть больше нуля"

    return MerchantRecord(
        row_number=row_number,
        merchant_id=merchant_id,
        dates=dates,
        manager=manager,
        source=source,
        payment_amount=payment_amount,
    )
