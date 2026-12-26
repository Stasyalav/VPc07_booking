"""Простой модуль для работы с таблицей public.users в PostgreSQL."""

import os
import re
import warnings
from dataclasses import fields, is_dataclass
from datetime import datetime
from types import UnionType
from typing import Union, get_args, get_origin, get_type_hints

import psycopg2
from psycopg2 import sql
from dotenv import load_dotenv

from models.user import User


REQUIRED_ENVIRONMENT_VARIABLES = (
    "DB_HOST",
    "DB_PORT",
    "DB_NAME",
    "DB_USER",
    "DB_PASSWORD",
)

SQL_TYPES = {
    int: "INTEGER",
    str: "TEXT",
    datetime: "TIMESTAMP",
}
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
CHECK_PATTERN = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\s*(?:>=|>|<=|<|=)\s*(?:[A-Za-z_][A-Za-z0-9_]*|\d+)$"
)


class PostgreSQLDriver:
    """Выполняет CRUD-операции с таблицей public.users."""

    def __init__(self) -> None:
        # Загружаем настройки так же, как в main.py.
        load_dotenv(override=False)
        self._connection = None

    def __enter__(self):
        """Открывает одно подключение для операций внутри блока ``with``."""
        if self._connection is not None:
            raise RuntimeError("Подключение PostgreSQL уже открыто")

        try:
            self._connection = self._get_connection()
            return self
        except (psycopg2.Error, ValueError) as error:
            raise RuntimeError(f"Не удалось открыть подключение к PostgreSQL: {error}") from error

    def __exit__(self, exception_type, exception, traceback) -> bool:
        """Фиксирует транзакцию или откатывает её и всегда закрывает подключение."""
        connection = self._connection
        self._connection = None

        if connection is None:
            return False

        try:
            if exception_type is None:
                connection.commit()
            else:
                connection.rollback()
        finally:
            connection.close()

        # Исключение из блока with не подавляется.
        return False

    def _get_connection(self):
        """Создаёт подключение к PostgreSQL по настройкам из .env."""
        missing_variables = [
            variable
            for variable in REQUIRED_ENVIRONMENT_VARIABLES
            if not os.getenv(variable)
        ]
        if missing_variables:
            names = ", ".join(missing_variables)
            raise ValueError(f"Не заданы переменные окружения: {names}")

        return psycopg2.connect(
            host=os.environ["DB_HOST"],
            port=os.environ["DB_PORT"],
            dbname=os.environ["DB_NAME"],
            user=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
        )

    @staticmethod
    def _validate_user_data(name: str, age: int) -> None:
        """Проверяет обязательное имя и допустимый возраст пользователя."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Имя пользователя должно быть непустой строкой")
        if isinstance(age, bool) or not isinstance(age, int):
            raise ValueError("Возраст пользователя должен быть целым числом")
        if age < 0:
            raise ValueError("Возраст пользователя не может быть отрицательным")

    @staticmethod
    def _validate_identifier(identifier: str, field_name: str) -> None:
        """Разрешает в SQL-идентификаторах только безопасные символы."""
        if not isinstance(identifier, str) or not IDENTIFIER_PATTERN.fullmatch(identifier):
            raise ValueError(f"Некорректное имя {field_name}: {identifier!r}")

    @staticmethod
    def _unwrap_optional(annotation):
        """Возвращает базовый тип и признак возможности значения None."""
        origin = get_origin(annotation)
        if origin not in (Union, UnionType):
            return annotation, False

        arguments = get_args(annotation)
        non_none_types = [argument for argument in arguments if argument is not type(None)]
        if len(non_none_types) != 1 or len(non_none_types) == len(arguments):
            raise ValueError(f"Неподдерживаемая аннотация типа: {annotation!r}")
        return non_none_types[0], True

    @classmethod
    def _get_table_name(cls, model: type) -> str:
        """Берёт имя таблицы из модели или строит его по имени класса."""
        table_name = getattr(model, "__table_name__", f"{model.__name__.lower()}s")
        cls._validate_identifier(table_name, "таблицы")
        return table_name

    @classmethod
    def _build_column_definition(cls, model_field, annotation):
        """Строит SQL-описание одного столбца по типу и метаданным поля."""
        column_name = model_field.name
        cls._validate_identifier(column_name, "столбца")
        metadata = model_field.metadata
        base_type, is_optional = cls._unwrap_optional(annotation)

        if metadata.get("primary_key"):
            if base_type is not int:
                raise ValueError("Первичный ключ должен иметь тип int | None")
            return sql.SQL("{} SERIAL PRIMARY KEY").format(sql.Identifier(column_name))

        sql_type = SQL_TYPES.get(base_type)
        if sql_type is None:
            raise ValueError(
                f"Для поля {column_name!r} не определён тип PostgreSQL: {base_type!r}"
            )

        max_length = metadata.get("max_length")
        if max_length is not None:
            if base_type is not str or isinstance(max_length, bool) or not isinstance(max_length, int):
                raise ValueError(f"Некорректное ограничение длины для поля {column_name!r}")
            if max_length <= 0:
                raise ValueError(f"Длина поля {column_name!r} должна быть положительной")
            sql_type = f"VARCHAR({max_length})"

        parts = [sql.Identifier(column_name), sql.SQL(sql_type)]
        if not is_optional:
            parts.append(sql.SQL("NOT NULL"))
        if metadata.get("unique"):
            parts.append(sql.SQL("UNIQUE"))

        check = metadata.get("check")
        if check is not None:
            if not isinstance(check, str) or not CHECK_PATTERN.fullmatch(check):
                raise ValueError(f"Некорректное CHECK-ограничение для поля {column_name!r}")
            parts.append(sql.SQL("CHECK ({})").format(sql.SQL(check)))

        foreign_key = metadata.get("foreign_key")
        if foreign_key is not None:
            if not isinstance(foreign_key, str) or foreign_key.count(".") != 1:
                raise ValueError(f"Некорректный внешний ключ для поля {column_name!r}")
            target_table, target_column = foreign_key.split(".")
            cls._validate_identifier(target_table, "ссылочной таблицы")
            cls._validate_identifier(target_column, "ссылочного столбца")
            parts.append(
                sql.SQL("REFERENCES {}.{} ({})").format(
                    sql.Identifier("public"),
                    sql.Identifier(target_table),
                    sql.Identifier(target_column),
                )
            )

        return sql.SQL(" ").join(parts)

    @classmethod
    def _get_expected_column_schema(cls, model: type) -> dict[str, tuple[str, str, int | None]]:
        """Возвращает ожидаемые типы и nullable-свойства столбцов модели."""
        type_hints = get_type_hints(model)
        expected_schema = {}

        for model_field in fields(model):
            base_type, is_optional = cls._unwrap_optional(type_hints[model_field.name])
            metadata = model_field.metadata

            if metadata.get("primary_key"):
                expected_schema[model_field.name] = ("integer", "NO", None)
                continue

            sql_type = SQL_TYPES.get(base_type)
            if sql_type is None:
                raise ValueError(
                    f"Для поля {model_field.name!r} не определён тип PostgreSQL: {base_type!r}"
                )

            max_length = metadata.get("max_length")
            if max_length is not None:
                expected_schema[model_field.name] = (
                    "character varying",
                    "YES" if is_optional else "NO",
                    max_length,
                )
            else:
                postgres_type = {
                    "INTEGER": "integer",
                    "TEXT": "text",
                    "TIMESTAMP": "timestamp without time zone",
                }[sql_type]
                expected_schema[model_field.name] = (
                    postgres_type,
                    "YES" if is_optional else "NO",
                    None,
                )

        return expected_schema

    @classmethod
    def _warn_if_schema_differs(cls, cursor, model: type, table_name: str) -> None:
        """Предупреждает о расхождении таблицы с моделью, ничего не изменяя."""
        cursor.execute(
            """
            SELECT column_name, data_type, is_nullable, character_maximum_length
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position;
            """,
            (table_name,),
        )
        actual_schema = {
            column_name: (data_type, is_nullable, maximum_length)
            for column_name, data_type, is_nullable, maximum_length in cursor.fetchall()
        }
        expected_schema = cls._get_expected_column_schema(model)

        if actual_schema != expected_schema:
            warnings.warn(
                f"Структура таблицы public.{table_name} отличается от модели "
                f"{model.__name__}. Таблица не изменена автоматически.",
                RuntimeWarning,
                stacklevel=3,
            )

    def create_table_from_model(self, model: type) -> None:
        """Создаёт таблицу по полям dataclass-модели, если она отсутствует.

        Типы полей и SQL-ограничения берутся из аннотаций и ``metadata``
        модели. Метод не изменяет структуру уже существующей таблицы.
        """
        if not isinstance(model, type) or not is_dataclass(model):
            raise ValueError("Для создания таблицы требуется класс dataclass-модели")

        connection = self._connection
        owns_connection = connection is None

        try:
            if connection is None:
                connection = self._get_connection()

            type_hints = get_type_hints(model)
            columns = [
                self._build_column_definition(model_field, type_hints[model_field.name])
                for model_field in fields(model)
            ]
            statement = sql.SQL("CREATE TABLE IF NOT EXISTS {}.{} ({})").format(
                sql.Identifier("public"),
                sql.Identifier(self._get_table_name(model)),
                sql.SQL(", ").join(columns),
            )

            with connection.cursor() as cursor:
                cursor.execute(statement)
                self._warn_if_schema_differs(cursor, model, self._get_table_name(model))

            # В контекстном менеджере всю транзакцию подтверждает __exit__.
            if owns_connection:
                connection.commit()
        except (KeyError, TypeError, ValueError, psycopg2.Error) as error:
            if owns_connection and connection is not None:
                connection.rollback()
            raise RuntimeError(f"Не удалось создать таблицу по модели {model.__name__}: {error}") from error
        finally:
            if owns_connection and connection is not None:
                connection.close()

    def create_users_table(self) -> None:
        """Сохраняет прежний API и создаёт ``users`` через модель ``User``."""
        self.create_table_from_model(User)

    def get_server_version(self) -> str:
        """Проверяет подключение и возвращает версию PostgreSQL."""
        connection = None

        try:
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute("SELECT version();")
                return cursor.fetchone()[0]
        except (psycopg2.Error, ValueError) as error:
            raise RuntimeError(f"Не удалось подключиться к PostgreSQL: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def create_user(self, user: User):
        """Сохраняет модель ``User`` и возвращает добавленную строку с новым id."""
        connection = None

        try:
            if not isinstance(user, User):
                raise ValueError("Для создания пользователя требуется экземпляр User")
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO public.users (name, age)
                    VALUES (%s, %s)
                    RETURNING id, name, age;
                    """,
                    (user.name, user.age),
                )
                user = cursor.fetchone()
            connection.commit()
            return user
        except (psycopg2.Error, ValueError) as error:
            if connection is not None:
                connection.rollback()
            raise RuntimeError(f"Не удалось создать пользователя: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def get_user_by_id(self, user_id: int):
        """Возвращает пользователя по идентификатору или None, если его нет."""
        connection = None

        try:
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, name, age FROM public.users WHERE id = %s;",
                    (user_id,),
                )
                return cursor.fetchone()
        except (psycopg2.Error, ValueError) as error:
            raise RuntimeError(f"Не удалось получить пользователя: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def get_all_users(self):
        """Возвращает список всех пользователей."""
        connection = None

        try:
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute("SELECT id, name, age FROM public.users ORDER BY id;")
                return cursor.fetchall()
        except (psycopg2.Error, ValueError) as error:
            raise RuntimeError(f"Не удалось получить пользователей: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def update_user(self, user_id: int, name: str, age: int):
        """Обновляет имя и возраст пользователя, возвращает изменённую строку."""
        connection = None

        try:
            self._validate_user_data(name, age)
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE public.users
                    SET name = %s, age = %s
                    WHERE id = %s
                    RETURNING id, name, age;
                    """,
                    (name, age, user_id),
                )
                user = cursor.fetchone()
            connection.commit()
            return user
        except (psycopg2.Error, ValueError) as error:
            if connection is not None:
                connection.rollback()
            raise RuntimeError(f"Не удалось обновить пользователя: {error}") from error
        finally:
            if connection is not None:
                connection.close()

    def delete_user(self, user_id: int) -> bool:
        """Удаляет пользователя и возвращает True, если строка была удалена."""
        connection = None

        try:
            connection = self._get_connection()
            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM public.users WHERE id = %s RETURNING id;",
                    (user_id,),
                )
                deleted_user = cursor.fetchone()
            connection.commit()
            return deleted_user is not None
        except (psycopg2.Error, ValueError) as error:
            if connection is not None:
                connection.rollback()
            raise RuntimeError(f"Не удалось удалить пользователя: {error}") from error
        finally:
            if connection is not None:
                connection.close()


    def select(self, model, record_id=None):
        """Получает данные из таблицы указанной модели."""
        table_name = self._get_table_name(model)

        query = sql.SQL("SELECT * FROM public.{}").format(
            sql.Identifier(table_name)
        )

        params = ()

        if record_id is not None:
            query += sql.SQL(" WHERE id = %s")
            params = (record_id,)

        query += sql.SQL(" ORDER BY id")

        with self._connection.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()

    def insert(self, model):
        """Добавляет запись на основе объекта модели."""
        table_name = self._get_table_name(type(model))

        data = {
            field.name: getattr(model, field.name)
            for field in fields(model)
            if not field.metadata.get("primary_key")
        }

        query = sql.SQL(
            "INSERT INTO public.{} ({}) VALUES ({}) RETURNING id"
        ).format(
            sql.Identifier(table_name),
            sql.SQL(", ").join(map(sql.Identifier, data)),
            sql.SQL(", ").join(
                sql.Placeholder() for _ in data
            )
        )

        with self._connection.cursor() as cursor:
            cursor.execute(query, tuple(data.values()))
            return cursor.fetchone()[0]

    def update(self, model, record_id):
        """Обновляет запись по её идентификатору."""
        table_name = self._get_table_name(type(model))

        data = {
            field.name: getattr(model, field.name)
            for field in fields(model)
            if not field.metadata.get("primary_key")
        }

        query = sql.SQL(
            "UPDATE public.{} SET {} WHERE id = %s"
        ).format(
            sql.Identifier(table_name),
            sql.SQL(", ").join(
                sql.SQL("{} = %s").format(sql.Identifier(name))
                for name in data
            )
        )

        with self._connection.cursor() as cursor:
            cursor.execute(
                query, (*data.values(), record_id)
            )
            return cursor.rowcount > 0

    def delete(self, model, record_id):
        """Удаляет запись по её идентификатору."""
        table_name = self._get_table_name(model)

        query = sql.SQL(
            "DELETE FROM public.{} WHERE id = %s"
        ).format(sql.Identifier(table_name))

        with self._connection.cursor() as cursor:
            cursor.execute(query, (record_id,))
            return cursor.rowcount > 0


    def check_table_availability(
        self, table_id, starts_at, ends_at,
        exclude_booking_id=None
    ):
        """Проверяет отсутствие пересекающихся бронирований."""
        query = """
            SELECT id FROM public.bookings
            WHERE table_id = %s
              AND starts_at < %s
              AND ends_at > %s
        """

        params = [table_id, ends_at, starts_at]

        if exclude_booking_id is not None:
            query += " AND id != %s"
            params.append(exclude_booking_id)

        with self._connection.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.fetchone() is None

    def lock_table(self, table_id):
        """Блокирует запись столика до завершения транзакции."""
        with self._connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id FROM public.tables
                WHERE id = %s
                FOR UPDATE
                """,
                (table_id,)
            )

            if cursor.fetchone() is None:
                raise ValueError("Столик не найден")
