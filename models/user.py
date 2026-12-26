"""Модель пользователя для таблицы ``public.users``."""

from dataclasses import dataclass, field
from typing import ClassVar


@dataclass(slots=True)
class User:
    """Пользователь мини-системы бронирования.

    Поля модели соответствуют столбцам будущей таблицы ``public.users``:
    ``id``, ``name`` и ``age``. До сохранения в базе ``id`` отсутствует.
    """

    # Имя используется драйвером при автоматическом создании таблицы.
    __table_name__: ClassVar[str] = "users"

    name: str = field(metadata={"max_length": 255})
    age: int = field(metadata={"check": "age >= 0"})
    id: int | None = field(default=None, metadata={"primary_key": True})

    def __post_init__(self) -> None:
        """Проверяет данные пользователя перед передачей в базу данных."""
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Имя пользователя должно быть непустой строкой")
        if isinstance(self.age, bool) or not isinstance(self.age, int):
            raise ValueError("Возраст пользователя должен быть целым числом")
        if self.age < 0:
            raise ValueError("Возраст пользователя не может быть отрицательным")
        if self.id is not None and (
            isinstance(self.id, bool) or not isinstance(self.id, int) or self.id <= 0
        ):
            raise ValueError("Идентификатор пользователя должен быть положительным числом")
