"""Идемпотентно дополняет базу тестовыми данными для системы бронирования.

Скрипт не удаляет и не обновляет существующие записи. Он использует только
публичные функции модуля ``backend`` и при каждом запуске доводит число
пользователей, столов и бронирований до заданных минимумов.

Запуск из корня проекта:
    .venv\\Scripts\\python.exe seed.py
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import backend


TARGET_USERS = 10
TARGET_TABLES = 6
TARGET_BOOKINGS = 8
BOOKING_DURATION = timedelta(hours=2)
BOOKING_START = datetime(2030, 6, 1, 12, 0)

# Запас кандидатов нужен, если какие-то из этих пользователей уже есть в БД.
USER_CANDIDATES = (
    ("Анна Смирнова", 28),
    ("Иван Петров", 34),
    ("Мария Кузнецова", 25),
    ("Алексей Волков", 41),
    ("Елена Соколова", 31),
    ("Дмитрий Орлов", 37),
    ("Ольга Морозова", 29),
    ("Сергей Васильев", 45),
    ("Наталья Попова", 33),
    ("Артём Лебедев", 26),
    ("Виктория Фёдорова", 38),
    ("Максим Козлов", 30),
    ("Ирина Белова", 36),
    ("Павел Новиков", 27),
    ("Ксения Романова", 32),
)


def get_counts() -> tuple[int, int, int]:
    """Возвращает текущие количества записей через публичный API бэкенда."""
    return (
        len(backend.get_all_users()),
        len(backend.get_all_tables()),
        len(backend.get_all_bookings()),
    )


def create_missing_users() -> list[int]:
    """Добавляет пользователей до целевого количества и возвращает их новые ID."""
    users = backend.get_all_users()
    existing_profiles = {(name, age) for name, age, _user_id in users}
    created_ids = []

    for name, age in USER_CANDIDATES:
        if len(users) >= TARGET_USERS:
            break
        if (name, age) in existing_profiles:
            continue
        user_id = backend.create_user(name, age)
        created_ids.append(user_id)
        users.append((name, age, user_id))
        existing_profiles.add((name, age))

    if len(users) < TARGET_USERS:
        raise RuntimeError("Недостаточно кандидатов для создания пользователей")
    return created_ids


def next_free_table_number(used_numbers: set[int]) -> int:
    """Находит свободный отображаемый номер стола, не меняя существующие."""
    number = 1
    while number in used_numbers:
        number += 1
    return number


def next_unique_seat_count(used_seat_counts: set[int]) -> int:
    """Находит положительное количество мест, которого ещё нет у столов."""
    seats = 2
    while seats in used_seat_counts:
        seats += 1
    return seats


def create_missing_tables() -> list[int]:
    """Добавляет столы до целевого количества с новыми номерами и вместимостью."""
    tables = backend.get_all_tables()
    used_numbers = {table_number for table_number, _seats, _table_id in tables}
    used_seat_counts = {seats for _table_number, seats, _table_id in tables}
    created_ids = []

    while len(tables) < TARGET_TABLES:
        table_number = next_free_table_number(used_numbers)
        seats = next_unique_seat_count(used_seat_counts)
        table_id = backend.create_table(table_number, seats)
        created_ids.append(table_id)
        tables.append((table_number, seats, table_id))
        used_numbers.add(table_number)
        used_seat_counts.add(seats)

    return created_ids


def find_free_interval(table_id: int, preferred_start: datetime) -> tuple[datetime, datetime]:
    """Выбирает первый двухчасовой свободный интервал, сдвигаясь на сутки."""
    starts_at = preferred_start
    while True:
        ends_at = starts_at + BOOKING_DURATION
        if backend.check_table_availability(table_id, starts_at, ends_at):
            return starts_at, ends_at
        starts_at += timedelta(days=1)


def create_missing_bookings() -> list[tuple[int, int, int, datetime, datetime]]:
    """Добавляет бронирования до цели и возвращает данные созданных записей.

    Первые два создаваемых бронирования назначаются на один стол в разные
    непересекающиеся интервалы. Все ID берутся из фактических строк БД.
    """
    users = backend.get_all_users()
    tables = backend.get_all_tables()
    bookings = backend.get_all_bookings()
    user_ids = [user_id for _name, _age, user_id in users]
    table_ids = [table_id for _number, _seats, table_id in tables]
    created = []
    required = max(0, TARGET_BOOKINGS - len(bookings))

    for index in range(required):
        user_id = user_ids[index % len(user_ids)]
        # Индексы 0 и 1 намеренно используют один стол, но в разные даты.
        table_id = table_ids[0 if index < 2 else index % len(table_ids)]
        preferred_start = BOOKING_START + timedelta(days=index, hours=(index % 2) * 3)
        starts_at, ends_at = find_free_interval(table_id, preferred_start)
        booking_id = backend.create_booking(user_id, table_id, starts_at, ends_at)
        created.append((booking_id, user_id, table_id, starts_at, ends_at))

    return created


def print_records(label: str, records: list[tuple[Any, ...]]) -> None:
    """Печатает записи в компактном виде без обращения к настройкам подключения."""
    print(f"{label}:")
    for record in records:
        print(f"  {record}")


def verify_availability() -> None:
    """Проверяет один занятый и один свободный интервал на реальном столе."""
    bookings = backend.get_all_bookings()
    user_id, table_id, starts_at, ends_at, booking_id = bookings[0]
    occupied = backend.check_table_availability(table_id, starts_at, ends_at)

    free_starts_at, free_ends_at = find_free_interval(
        table_id, ends_at + timedelta(hours=1)
    )
    free = backend.check_table_availability(table_id, free_starts_at, free_ends_at)

    print("Проверка доступности:")
    print(
        f"  Занятый: стол ID {table_id}, {starts_at:%Y-%m-%d %H:%M}–"
        f"{ends_at:%Y-%m-%d %H:%M} -> {occupied} (ожидается False)"
    )
    print(
        f"  Свободный: стол ID {table_id}, {free_starts_at:%Y-%m-%d %H:%M}–"
        f"{free_ends_at:%Y-%m-%d %H:%M} -> {free} (ожидается True)"
    )


def main() -> None:
    """Дополняет существующие данные и выводит результат проверки."""
    before = get_counts()
    print(f"До заполнения: пользователей={before[0]}, столов={before[1]}, бронирований={before[2]}")

    created_users = create_missing_users()
    created_tables = create_missing_tables()
    created_bookings = create_missing_bookings()

    after = get_counts()
    print(f"После заполнения: пользователей={after[0]}, столов={after[1]}, бронирований={after[2]}")
    print(f"Создано пользователей (ID): {created_users or 'нет'}")
    print(f"Создано столов (ID): {created_tables or 'нет'}")
    print("Создано бронирований (ID, пользователь ID, стол ID, начало, окончание):")
    for booking_id, user_id, table_id, starts_at, ends_at in created_bookings:
        print(
            f"  {booking_id}, {user_id}, {table_id}, "
            f"{starts_at:%Y-%m-%d %H:%M}, {ends_at:%Y-%m-%d %H:%M}"
        )

    print_records("Пользователи", backend.get_all_users())
    print_records("Столы", backend.get_all_tables())
    print_records("Бронирования", backend.get_all_bookings())
    verify_availability()


if __name__ == "__main__":
    main()
