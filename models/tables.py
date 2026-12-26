"""Модель ресторанного стола для будущей таблицы ``public.tables``."""

from dataclasses import dataclass, field
from typing import ClassVar


@dataclass(slots=True)
class RestaurantTable:
    """Один конкретный стол в ресторане, доступный для бронирования.

    ``table_number`` — отображаемый номер стола в зале, а ``seats`` —
    максимальное количество гостей за ним. До сохранения в базе ``id``
    отсутствует.
    """

    # Отдельное имя нужно, потому что имя класса RestaurantTable не совпадает
    # с именем таблицы в базе данных.
    __table_name__: ClassVar[str] = "tables"

    table_number: int = field(metadata={"unique": True, "check": "table_number > 0"})
    seats: int = field(metadata={"check": "seats > 0"})
    id: int | None = field(default=None, metadata={"primary_key": True})

    def __post_init__(self) -> None:
        """Проверяет данные стола перед передачей в базу данных."""
        if isinstance(self.table_number, bool) or not isinstance(self.table_number, int):
            raise ValueError("Номер стола должен быть целым числом")
        if self.table_number <= 0:
            raise ValueError("Номер стола должен быть положительным числом")
        if isinstance(self.seats, bool) or not isinstance(self.seats, int):
            raise ValueError("Количество мест должно быть целым числом")
        if self.seats <= 0:
            raise ValueError("Количество мест должно быть положительным числом")
        if self.id is not None and (
            isinstance(self.id, bool) or not isinstance(self.id, int) or self.id <= 0
        ):
            raise ValueError("Идентификатор стола должен быть положительным числом")
