"""Фиксированные этапы воронки — контракт из SPEC.md, менять только с вопросом человеку."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Stage:
    key: str
    column: str
    label: str


STAGES: tuple[Stage, ...] = (
    Stage("manager_contact", "manager_contact_date", "Обращение к менеджеру"),
    Stage("registration", "registration_date", "Регистрация"),
    Stage("kyc", "kyc_date", "KYC"),
    Stage("moderation", "moderation_date", "Модерация"),
    Stage("first_payment", "first_payment_date", "Первый платёж"),
)

STAGE_COLUMNS: tuple[str, ...] = tuple(s.column for s in STAGES)

REQUIRED_COLUMNS: tuple[str, ...] = (
    "merchant_id",
    *STAGE_COLUMNS,
    "manager",
    "source",
    "payment_amount",
)
