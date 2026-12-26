"""Инициализация таблиц мини-системы бронирования."""

import sys

from models.booking import Booking
from models.tables import RestaurantTable
from models.user import User
from postgres_driver import PostgreSQLDriver


def create_tables() -> None:
    """Создаёт таблицы пользователей, столов и бронирований, если их ещё нет."""
    # Один блок with использует одно подключение и одну транзакцию для всех DDL-запросов.
    with PostgreSQLDriver() as database:
        database.create_table_from_model(User)
        database.create_table_from_model(RestaurantTable)
        database.create_table_from_model(Booking)


def create_user(name, age):
    with PostgreSQLDriver() as db:
        return db.insert(User(name=name, age=age))


def get_all_users():
    with PostgreSQLDriver() as db:
        return db.select(User)


def get_user_by_id(user_id):
    with PostgreSQLDriver() as db:
        rows = db.select(User, user_id)
        return rows[0] if rows else None


def update_user(user_id, name, age):
    with PostgreSQLDriver() as db:
        return db.update(User(name=name, age=age), user_id)


def delete_user(user_id):
    with PostgreSQLDriver() as db:
        return db.delete(User, user_id)


def create_table(table_number, seats):
    with PostgreSQLDriver() as db:
        return db.insert(RestaurantTable(
            table_number=table_number, seats=seats
        ))


def get_all_tables():
    with PostgreSQLDriver() as db:
        return db.select(RestaurantTable)


def get_table_by_id(table_id):
    with PostgreSQLDriver() as db:
        rows = db.select(RestaurantTable, table_id)
        return rows[0] if rows else None


def update_table(table_id, table_number, seats):
    with PostgreSQLDriver() as db:
        return db.update(RestaurantTable(
            table_number=table_number, seats=seats
        ), table_id)


def delete_table(table_id):
    with PostgreSQLDriver() as db:
        return db.delete(RestaurantTable, table_id)



def create_booking(user_id, table_id, starts_at, ends_at):
    booking = Booking(
        user_id=user_id,
        table_id=table_id,
        starts_at=starts_at,
        ends_at=ends_at
    )

    with PostgreSQLDriver() as db:
        db.lock_table(table_id)

        if not db.check_table_availability(
            table_id, starts_at, ends_at
        ):
            raise ValueError("Столик уже забронирован")

        return db.insert(booking)


def get_all_bookings():
    with PostgreSQLDriver() as db:
        return db.select(Booking)


def get_booking_by_id(booking_id):
    with PostgreSQLDriver() as db:
        rows = db.select(Booking, booking_id)
        return rows[0] if rows else None


def update_booking(booking_id, user_id, table_id,
                   starts_at, ends_at):
    booking = Booking(
        user_id=user_id,
        table_id=table_id,
        starts_at=starts_at,
        ends_at=ends_at
    )

    with PostgreSQLDriver() as db:
        db.lock_table(table_id)

        if not db.check_table_availability(
            table_id, starts_at, ends_at, booking_id
        ):
            raise ValueError("Столик уже забронирован")

        return db.update(booking, booking_id)


def delete_booking(booking_id):
    with PostgreSQLDriver() as db:
        return db.delete(Booking, booking_id)

    
if __name__ == "__main__":
    try:
        create_tables()
        print("Таблицы users, tables и bookings готовы к работе.")
    except RuntimeError as error:
        print(f"Не удалось создать таблицы: {error}", file=sys.stderr)
        sys.exit(1)

def check_table_availability(
    table_id, starts_at, ends_at,
    exclude_booking_id=None
):
    if ends_at <= starts_at:
        raise ValueError(
            "Конец бронирования должен быть позже начала"
        )

    with PostgreSQLDriver() as db:
        if not db.select(RestaurantTable, table_id):
            raise ValueError("Столик не найден")

        return db.check_table_availability(
            table_id, starts_at, ends_at,
            exclude_booking_id
        )