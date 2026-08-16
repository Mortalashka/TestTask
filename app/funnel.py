"""Расчёт воронки, среза по источникам и времени между этапами.

Правило (SPEC.md, "Допущения"): этап засчитан только по непрерывной цепочке
с начала. Если у мерчанта заполнен более поздний этап, а более ранний —
нет, вся строка исключается из воронки как аномалия (но не молча —
считается отдельно).
"""

from __future__ import annotations

import statistics
from datetime import date

from app.models import FunnelStageOut, MerchantRecord, SourceRowOut, TimingRowOut
from app.stages import STAGES

FIRST_PAYMENT_COLUMN = STAGES[-1].column
MANAGER_CONTACT_COLUMN = STAGES[0].column


def reached_stage(record: MerchantRecord) -> tuple[int, bool]:
    """Возвращает (индекс последнего этапа непрерывной цепочки, есть ли аномалия)."""
    values = [record.dates[s.column] for s in STAGES]
    prefix = 0
    for i, value in enumerate(values):
        if value is not None:
            prefix = i
        else:
            break
    highest_filled = max((i for i, v in enumerate(values) if v is not None), default=0)
    return prefix, highest_filled > prefix


def filter_records(
    records: list[MerchantRecord],
    date_from: date | None,
    date_to: date | None,
    manager: str | None,
) -> list[MerchantRecord]:
    result = []
    for r in records:
        contact_date = r.dates[MANAGER_CONTACT_COLUMN]
        if date_from is not None and contact_date < date_from:
            continue
        if date_to is not None and contact_date > date_to:
            continue
        if manager is not None and r.manager != manager:
            continue
        result.append(r)
    return result


def compute_report(records: list[MerchantRecord]) -> dict:
    classified = [(r, *reached_stage(r)) for r in records]
    normal = [(r, idx) for r, idx, is_anomaly in classified if not is_anomaly]
    anomalies_excluded = sum(1 for _, _, is_anomaly in classified if is_anomaly)

    funnel = _build_funnel([idx for _, idx in normal])
    by_source = _build_by_source(records, normal)
    timings = _build_timings(normal)

    return {
        "funnel": funnel,
        "anomalies_excluded": anomalies_excluded,
        "by_source": by_source,
        "timings": timings,
    }


def _build_funnel(reached_indexes: list[int]) -> list[FunnelStageOut]:
    counts = [sum(1 for idx in reached_indexes if idx >= i) for i in range(len(STAGES))]
    result = []
    for i, stage in enumerate(STAGES):
        pct_from_previous = (
            round(counts[i] / counts[i - 1] * 100, 1) if i > 0 and counts[i - 1] > 0 else None
        )
        pct_from_start = round(counts[i] / counts[0] * 100, 1) if counts[0] > 0 else None
        result.append(
            FunnelStageOut(
                key=stage.key,
                label=stage.label,
                count=counts[i],
                pct_from_previous=pct_from_previous,
                pct_from_start=pct_from_start,
            )
        )
    return result


def _build_by_source(
    all_filtered: list[MerchantRecord], normal: list[tuple[MerchantRecord, int]]
) -> list[SourceRowOut]:
    last_index = len(STAGES) - 1
    sources = sorted({r.source for r in all_filtered})
    result = []
    for source in sources:
        clients = sum(1 for r in all_filtered if r.source == source)
        converted_records = [
            r for r, idx in normal if r.source == source and idx == last_index
        ]
        converted = len(converted_records)
        conversion_pct = round(converted / clients * 100, 1) if clients > 0 else None
        turnover = sum(r.payment_amount or 0.0 for r in converted_records)
        result.append(
            SourceRowOut(
                source=source,
                clients=clients,
                converted=converted,
                conversion_pct=conversion_pct,
                turnover=round(turnover, 2),
            )
        )
    return result


def _build_timings(normal: list[tuple[MerchantRecord, int]]) -> list[TimingRowOut]:
    result = []
    for i in range(len(STAGES) - 1):
        from_stage = STAGES[i]
        to_stage = STAGES[i + 1]
        deltas = []
        for r, idx in normal:
            if idx >= i + 1:
                d_from = r.dates[from_stage.column]
                d_to = r.dates[to_stage.column]
                deltas.append((d_to - d_from).days)
        avg_days = round(statistics.mean(deltas), 1) if deltas else None
        median_days = round(statistics.median(deltas), 1) if deltas else None
        result.append(
            TimingRowOut(
                from_stage=from_stage.label,
                to_stage=to_stage.label,
                avg_days=avg_days,
                median_days=median_days,
                sample_size=len(deltas),
            )
        )
    return result
