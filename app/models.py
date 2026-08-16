"""Внутренние структуры данных и модели ответов API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from pydantic import BaseModel


@dataclass
class MerchantRecord:
    row_number: int
    merchant_id: str
    dates: dict[str, Optional[date]]  # ключ — column из app.stages.STAGES
    manager: str
    source: str
    payment_amount: Optional[float]


@dataclass
class SkippedRow:
    row_number: int
    reason: str


@dataclass
class UploadOutcome:
    accepted: bool
    structural_error: Optional[str]
    total_rows: int
    valid_rows: int
    skipped: list[SkippedRow]


class SkippedRowOut(BaseModel):
    row_number: int
    reason: str


class UploadResponse(BaseModel):
    accepted: bool
    structural_error: Optional[str] = None
    total_rows: int = 0
    valid_rows: int = 0
    skipped: list[SkippedRowOut] = []


class FunnelStageOut(BaseModel):
    key: str
    label: str
    count: int
    pct_from_previous: Optional[float]
    pct_from_start: Optional[float]


class SourceRowOut(BaseModel):
    source: str
    clients: int
    converted: int
    conversion_pct: Optional[float]
    turnover: float


class TimingRowOut(BaseModel):
    from_stage: str
    to_stage: str
    avg_days: Optional[float]
    median_days: Optional[float]
    sample_size: int


class ReportResponse(BaseModel):
    has_data: bool
    managers: list[str] = []
    sources: list[str] = []
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    funnel: list[FunnelStageOut] = []
    anomalies_excluded: int = 0
    by_source: list[SourceRowOut] = []
    timings: list[TimingRowOut] = []
