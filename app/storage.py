"""In-memory хранилище последнего загруженного датасета.

Ни базы данных, ни файла на диске — по условию AGENTS.md. Перезапуск
процесса стирает данные, это осознанное ограничение (см. SPEC.md).
"""

from __future__ import annotations

from app.models import MerchantRecord, UploadOutcome


class DataStore:
    def __init__(self) -> None:
        self.records: list[MerchantRecord] = []
        self.last_upload: UploadOutcome | None = None

    def replace(self, records: list[MerchantRecord], outcome: UploadOutcome) -> None:
        self.records = records
        self.last_upload = outcome

    def has_data(self) -> bool:
        return len(self.records) > 0


store = DataStore()
