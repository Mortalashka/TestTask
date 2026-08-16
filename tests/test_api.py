from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage import store

FIXTURES = Path(__file__).parent / "fixtures"
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_store():
    store.replace([], None)
    yield
    store.replace([], None)


def _upload(name: str, content_type: str = "text/csv"):
    content = (FIXTURES / name).read_bytes()
    return client.post("/api/upload", files={"file": (name, content, content_type)})


def test_report_is_empty_before_any_upload():
    res = client.get("/api/report")
    assert res.status_code == 200
    assert res.json()["has_data"] is False


def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_upload_valid_csv_then_report():
    up = _upload("valid.csv")
    assert up.status_code == 200
    body = up.json()
    assert body["accepted"] is True
    assert body["total_rows"] == 17
    assert body["valid_rows"] == 8
    assert len(body["skipped"]) == 9

    res = client.get("/api/report")
    assert res.status_code == 200
    data = res.json()

    assert data["has_data"] is True
    assert set(data["managers"]) == {"Иванов", "Петров", "Сидорова"}
    assert data["anomalies_excluded"] == 1

    counts = {s["key"]: s["count"] for s in data["funnel"]}
    assert counts == {
        "manager_contact": 7,
        "registration": 5,
        "kyc": 4,
        "moderation": 3,
        "first_payment": 3,
    }

    by_source = {row["source"]: row for row in data["by_source"]}
    assert by_source["ads"]["clients"] == 3
    assert by_source["ads"]["converted"] == 2
    assert by_source["ads"]["turnover"] == 3500.5
    assert by_source["referral"]["clients"] == 3
    assert by_source["referral"]["converted"] == 0
    assert by_source["seo"]["clients"] == 2
    assert by_source["seo"]["converted"] == 1


def test_upload_with_missing_columns_is_rejected_and_keeps_existing_data():
    ok = _upload("valid.csv")
    assert ok.status_code == 200

    bad = _upload("missing_columns.csv")
    assert bad.status_code == 400
    assert "source" in bad.json()["detail"]

    # предыдущие данные не должны были стереться после отклонённого файла
    res = client.get("/api/report")
    data = res.json()
    assert data["has_data"] is True
    assert set(data["managers"]) == {"Иванов", "Петров", "Сидорова"}


def test_upload_empty_file_returns_400():
    res = _upload("empty.csv")
    assert res.status_code == 400


def test_filter_by_manager_recomputes_funnel():
    _upload("valid.csv")

    res = client.get("/api/report", params={"manager": "Иванов"})
    data = res.json()

    counts = {s["key"]: s["count"] for s in data["funnel"]}
    assert counts["manager_contact"] == 3  # M001, M002, M005
    assert counts["first_payment"] == 2  # M001, M005
    assert data["anomalies_excluded"] == 0  # аномалия (M006) относится к Петрову


def test_reupload_fully_replaces_previous_dataset():
    _upload("valid.csv")
    _upload("valid2.csv")

    res = client.get("/api/report")
    data = res.json()

    assert data["managers"] == ["Кузнецов"]
    assert data["sources"] == ["email"]
    counts = {s["key"]: s["count"] for s in data["funnel"]}
    assert all(c == 1 for c in counts.values())
