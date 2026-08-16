from pathlib import Path

from app.csv_parser import parse_csv

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_valid_file_accepted_with_partial_skips():
    outcome, records = parse_csv(_read("valid.csv"))

    assert outcome.accepted is True
    assert outcome.structural_error is None
    assert outcome.total_rows == 17
    assert outcome.valid_rows == 8
    assert len(records) == 8
    assert len(outcome.skipped) == 9

    ids = {r.merchant_id for r in records}
    assert ids == {"M001", "M002", "M003", "M004", "M005", "M006", "M007", "M008"}


def test_comma_decimal_amount_is_parsed():
    _, records = parse_csv(_read("valid.csv"))
    m005 = next(r for r in records if r.merchant_id == "M005")
    assert m005.payment_amount == 2500.50


def test_skip_reasons_are_specific():
    outcome, _ = parse_csv(_read("valid.csv"))
    reasons = {s.row_number: s.reason for s in outcome.skipped}

    # M009 встречается дважды подряд — обе строки пропущены как дубликат
    dup_reasons = [r for r in reasons.values() if "дубликат merchant_id (M009)" in r]
    assert len(dup_reasons) == 2

    assert any("неверный формат даты" in r for r in reasons.values())
    assert any(r == "manager пуст" for r in reasons.values())
    assert any("payment_amount пуст" in r for r in reasons.values())
    assert any("не удалось разобрать как число" in r for r in reasons.values())
    assert any("больше нуля" in r for r in reasons.values())
    assert any(r == "merchant_id пуст" for r in reasons.values())
    assert any("даты этапов должны идти по порядку" in r for r in reasons.values())


HEADER = (
    "merchant_id,manager_contact_date,registration_date,kyc_date,"
    "moderation_date,first_payment_date,manager,source,payment_amount\n"
)


def test_out_of_order_dates_are_rejected():
    csv_text = HEADER + "X001,2026-01-10,2026-01-09,,,,Иванов,ads,\n"
    outcome, records = parse_csv(csv_text)

    assert outcome.valid_rows == 0
    assert len(outcome.skipped) == 1
    reason = outcome.skipped[0].reason
    assert "registration_date" in reason
    assert "manager_contact_date" in reason
    assert "даты этапов должны идти по порядку" in reason


def test_equal_consecutive_dates_are_allowed():
    csv_text = HEADER + "X002,2026-01-10,2026-01-10,2026-01-10,,,Иванов,ads,\n"
    outcome, records = parse_csv(csv_text)

    assert outcome.valid_rows == 1
    assert len(outcome.skipped) == 0


def test_nan_and_infinite_amounts_are_rejected():
    # Найдено независимым аудитом (сессия 2): "nan"/"inf"/переполнение
    # проходили "<= 0" (сравнение с NaN всегда False) и роняли сериализацию
    # отчёта в JSON на 500. Три отдельных строки — три разных способа
    # получить нефинитное число.
    csv_text = (
        HEADER
        + "X003,2026-01-10,,,,2026-01-15,Иванов,ads,nan\n"
        + "X004,2026-01-10,,,,2026-01-15,Иванов,ads,inf\n"
        + "X005,2026-01-10,,,,2026-01-15,Иванов,ads,1e400\n"
    )
    outcome, records = parse_csv(csv_text)

    assert outcome.valid_rows == 0
    assert len(records) == 0
    assert len(outcome.skipped) == 3
    assert all("не удалось разобрать как число" in s.reason for s in outcome.skipped)


def test_missing_required_column_rejects_whole_file():
    outcome, records = parse_csv(_read("missing_columns.csv"))

    assert outcome.accepted is False
    assert "source" in outcome.structural_error
    assert records == []


def test_empty_file_rejected():
    outcome, records = parse_csv(_read("empty.csv"))

    assert outcome.accepted is False
    assert outcome.structural_error is not None
    assert records == []
