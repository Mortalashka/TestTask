"""FastAPI-приложение сервиса анализа воронки. Контракт — см. SPEC.md."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.csv_parser import parse_csv
from app.funnel import compute_report, filter_records
from app.models import ReportResponse, SkippedRowOut, UploadResponse
from app.stages import STAGES
from app.storage import store

MANAGER_CONTACT_COLUMN = STAGES[0].column
STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Customer Funnel Analysis Service")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/upload", response_model=UploadResponse)
async def upload(file: UploadFile = File(...)) -> UploadResponse:
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400, detail="Не удалось прочитать файл как текст в кодировке UTF-8"
        ) from exc

    outcome, records = parse_csv(text)

    if not outcome.accepted:
        raise HTTPException(status_code=400, detail=outcome.structural_error)

    store.replace(records, outcome)

    return UploadResponse(
        accepted=True,
        total_rows=outcome.total_rows,
        valid_rows=outcome.valid_rows,
        skipped=[SkippedRowOut(row_number=s.row_number, reason=s.reason) for s in outcome.skipped],
    )


@app.get("/api/report", response_model=ReportResponse)
def report(
    date_from: date | None = None,
    date_to: date | None = None,
    manager: str | None = None,
) -> ReportResponse:
    if not store.has_data():
        return ReportResponse(has_data=False)

    managers = sorted({r.manager for r in store.records})
    sources = sorted({r.source for r in store.records})
    contact_dates = [r.dates[MANAGER_CONTACT_COLUMN] for r in store.records]

    filtered = filter_records(store.records, date_from, date_to, manager)
    computed = compute_report(filtered)

    return ReportResponse(
        has_data=True,
        managers=managers,
        sources=sources,
        date_from=min(contact_dates),
        date_to=max(contact_dates),
        **computed,
    )
