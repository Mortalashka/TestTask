from datetime import date, timedelta

from app.funnel import compute_report, filter_records, reached_stage
from app.models import MerchantRecord
from app.stages import STAGES

COLS = [s.column for s in STAGES]
D0 = date(2026, 1, 1)


def make(merchant_id, manager, source, dates, payment_amount=None, row=1):
    return MerchantRecord(
        row_number=row,
        merchant_id=merchant_id,
        dates=dict(zip(COLS, dates)),
        manager=manager,
        source=source,
        payment_amount=payment_amount,
    )


def build_dataset():
    r1 = make(
        "R1",
        "Иванов",
        "ads",
        [D0, D0 + timedelta(1), D0 + timedelta(3), D0 + timedelta(6), D0 + timedelta(10)],
        payment_amount=100.0,
    )
    r2 = make(
        "R2",
        "Петров",
        "ads",
        [
            D0 + timedelta(5),
            D0 + timedelta(6),
            D0 + timedelta(8),
            D0 + timedelta(11),
            D0 + timedelta(15),
        ],
        payment_amount=200.0,
    )
    r3 = make(
        "R3",
        "Иванов",
        "referral",
        [D0 + timedelta(2), D0 + timedelta(3), None, None, None],
    )
    r4 = make(
        "R4",
        "Петров",
        "referral",
        [D0 + timedelta(2), None, D0 + timedelta(5), None, None],
    )
    return [r1, r2, r3, r4]


def test_reached_stage_full_chain():
    r1 = build_dataset()[0]
    assert reached_stage(r1) == (4, False)


def test_reached_stage_detects_anomaly():
    r4 = build_dataset()[3]
    idx, is_anomaly = reached_stage(r4)
    assert idx == 0
    assert is_anomaly is True


def test_filter_records_by_manager():
    records = build_dataset()
    filtered = filter_records(records, None, None, "Иванов")
    assert {r.merchant_id for r in filtered} == {"R1", "R3"}


def test_filter_records_by_period():
    records = build_dataset()
    filtered = filter_records(records, D0 + timedelta(2), D0 + timedelta(2), None)
    assert {r.merchant_id for r in filtered} == {"R3", "R4"}


def test_compute_report_funnel_counts_and_anomalies():
    report = compute_report(build_dataset())

    assert report["anomalies_excluded"] == 1

    counts = {s.key: s.count for s in report["funnel"]}
    assert counts == {
        "manager_contact": 3,
        "registration": 3,
        "kyc": 2,
        "moderation": 2,
        "first_payment": 2,
    }

    by_key = {s.key: s for s in report["funnel"]}
    assert by_key["registration"].pct_from_previous == 100.0
    assert by_key["kyc"].pct_from_previous == 66.7
    assert by_key["first_payment"].pct_from_start == 66.7


def test_compute_report_by_source():
    report = compute_report(build_dataset())
    by_source = {row.source: row for row in report["by_source"]}

    assert by_source["ads"].clients == 2
    assert by_source["ads"].converted == 2
    assert by_source["ads"].conversion_pct == 100.0
    assert by_source["ads"].turnover == 300.0

    assert by_source["referral"].clients == 2
    assert by_source["referral"].converted == 0
    assert by_source["referral"].conversion_pct == 0.0
    assert by_source["referral"].turnover == 0.0


def test_compute_report_timings():
    report = compute_report(build_dataset())
    timings = {(t.from_stage, t.to_stage): t for t in report["timings"]}

    contact_to_reg = timings[("Обращение к менеджеру", "Регистрация")]
    assert contact_to_reg.sample_size == 3
    assert contact_to_reg.avg_days == 1.0
    assert contact_to_reg.median_days == 1.0

    reg_to_kyc = timings[("Регистрация", "KYC")]
    assert reg_to_kyc.sample_size == 2
    assert reg_to_kyc.avg_days == 2.0

    mod_to_payment = timings[("Модерация", "Первый платёж")]
    assert mod_to_payment.sample_size == 2
    assert mod_to_payment.avg_days == 4.0
