"""Модель бронирования для будущей таблицы ``public.bookings``."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar


@dataclass(slots=True)
class Booking:
    """Бронирование конкретного стола пользователем на заданный интервал.

    ``user_id`` и ``table_id`` — внешние ключи к таблицам ``public.users``
    и ``public.tables`` соответственно. До сохранения в базе ``id`` отсутствует.
    """

    __table_name__: ClassVar[str] = "bookings"

    user_id: int = field(metadata={"foreign_key": "users.id"})
    table_id: int = field(metadata={"foreign_key": "tables.id"})
    starts_at: datetime
    ends_at: datetime = field(metadata={"check": "ends_at > starts_at"})
    id: int | None = field(default=None, metadata={"primary_key": True})

    def __post_init__(self) -> None:
        """Проверяет данные бронирования перед передачей в базу данных."""
        self._validate_positive_id(self.user_id, "Идентификатор пользователя")
        self._validate_positive_id(self.table_id, "Идентификатор стола")

        if not isinstance(self.starts_at, datetime):
            raise ValueError("Начало бронирования должно быть датой и временем")
        if not isinstance(self.ends_at, datetime):
            raise ValueError("Конец бронирования должен быть датой и временем")
        if self.ends_at <= self.starts_at:
            raise ValueError("Конец бронирования должен быть позже его начала")

        if self.id is not None:
            self._validate_positive_id(self.id, "Идентификатор бронирования")

    @staticmethod
    def _validate_positive_id(value: int, field_name: str) -> None:
        """Проверяет, что внешний ключ или идентификатор положителен."""
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{field_name} должен быть положительным целым числом")
