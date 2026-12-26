"""Графический интерфейс для мини-системы бронирования.

Запуск:
    python main.py

Перед первым использованием заполните параметры PostgreSQL в файле ``.env``
и на вкладке «Система» нажмите «Подготовить базу данных».
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any, Callable

import backend


DATETIME_FORMAT = "%Y-%m-%d %H:%M"


def parse_positive_integer(value: str, field_name: str) -> int:
    """Преобразует строку формы в положительный целый идентификатор."""
    try:
        number = int(value.strip())
    except ValueError as error:
        raise ValueError(f"Поле «{field_name}» должно быть целым числом") from error

    if number <= 0:
        raise ValueError(f"Поле «{field_name}» должно быть положительным числом")
    return number


def parse_integer(value: str, field_name: str) -> int:
    """Преобразует строку формы в целое число."""
    try:
        return int(value.strip())
    except ValueError as error:
        raise ValueError(f"Поле «{field_name}» должно быть целым числом") from error


def parse_datetime(value: str, field_name: str) -> datetime:
    """Читает дату формы в формате ``ГГГГ-ММ-ДД ЧЧ:ММ``."""
    try:
        return datetime.strptime(value.strip(), DATETIME_FORMAT)
    except ValueError as error:
        raise ValueError(
            f"Поле «{field_name}» должно иметь формат ГГГГ-ММ-ДД ЧЧ:ММ"
        ) from error


def format_value(value: Any) -> str:
    """Преобразует значение базы данных в отображаемое и редактируемое поле."""
    if isinstance(value, datetime):
        return value.strftime(DATETIME_FORMAT)
    return str(value)


class BookingApplication(tk.Tk):
    """Главное окно с вкладками всех операций публичного API backend.py."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Система бронирования ресторана")
        self.minsize(940, 600)
        self._configure_style()

        notebook = ttk.Notebook(self, padding=10)
        notebook.pack(fill=tk.BOTH, expand=True)

        notebook.add(SystemTab(notebook), text="Система")
        notebook.add(
            ResourceTab(
                notebook,
                title="Пользователи",
                fields=(
                    ("name", "Имя", lambda value: value.strip()),
                    ("age", "Возраст", lambda value: parse_integer(value, "Возраст")),
                ),
                create=backend.create_user,
                get_all=backend.get_all_users,
                get_by_id=backend.get_user_by_id,
                update=backend.update_user,
                delete=backend.delete_user,
            ),
            text="Пользователи",
        )
        notebook.add(
            ResourceTab(
                notebook,
                title="Столы",
                fields=(
                    (
                        "table_number",
                        "Номер стола",
                        lambda value: parse_positive_integer(value, "Номер стола"),
                    ),
                    (
                        "seats",
                        "Количество мест",
                        lambda value: parse_positive_integer(value, "Количество мест"),
                    ),
                ),
                create=backend.create_table,
                get_all=backend.get_all_tables,
                get_by_id=backend.get_table_by_id,
                update=backend.update_table,
                delete=backend.delete_table,
            ),
            text="Столы",
        )
        notebook.add(
            ResourceTab(
                notebook,
                title="Бронирования",
                fields=(
                    (
                        "user_id",
                        "ID пользователя",
                        lambda value: parse_positive_integer(value, "ID пользователя"),
                    ),
                    (
                        "table_id",
                        "ID стола",
                        lambda value: parse_positive_integer(value, "ID стола"),
                    ),
                    (
                        "starts_at",
                        "Начало",
                        lambda value: parse_datetime(value, "Начало"),
                    ),
                    (
                        "ends_at",
                        "Окончание",
                        lambda value: parse_datetime(value, "Окончание"),
                    ),
                ),
                create=backend.create_booking,
                get_all=backend.get_all_bookings,
                get_by_id=backend.get_booking_by_id,
                update=backend.update_booking,
                delete=backend.delete_booking,
                hint="Время укажите в формате ГГГГ-ММ-ДД ЧЧ:ММ.",
            ),
            text="Бронирования",
        )
        notebook.add(AvailabilityTab(notebook), text="Доступность")

    def _configure_style(self) -> None:
        style = ttk.Style(self)
        style.configure("Title.TLabel", font=("Segoe UI", 14, "bold"))
        style.configure("Status.TLabel", padding=(0, 8, 0, 0))
        style.configure("TButton", padding=(8, 4))


class BaseTab(ttk.Frame):
    """Общие обработка ошибок и строка статуса для вкладок приложения."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padding=10)
        self.status = tk.StringVar(value="Готово к работе")

    def show_status(self, text: str) -> None:
        self.status.set(text)

    def run_action(self, action: Callable[[], Any], success_message: str) -> Any | None:
        """Запускает операцию бэкенда и показывает пользователю её результат."""
        try:
            result = action()
        except Exception as error:  # Бэкенд может передать ошибку PostgreSQL напрямую.
            message = str(error) or error.__class__.__name__
            self.show_status(f"Ошибка: {message}")
            messagebox.showerror("Операция не выполнена", message, parent=self.winfo_toplevel())
            return None

        self.show_status(success_message)
        return result

    def add_status_label(self, *, grid_row: int | None = None, columnspan: int = 1) -> None:
        """Добавляет строку состояния с тем же менеджером геометрии, что и вкладка."""
        label = ttk.Label(self, textvariable=self.status, style="Status.TLabel")
        if grid_row is None:
            label.pack(anchor=tk.W, fill=tk.X, side=tk.BOTTOM)
        else:
            label.grid(row=grid_row, column=0, columnspan=columnspan, sticky=tk.SW)


FieldDefinition = tuple[str, str, Callable[[str], Any]]


class ResourceTab(BaseTab):
    """Вкладка CRUD и поиска для одного типа сущности."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        title: str,
        fields: tuple[FieldDefinition, ...],
        create: Callable[..., int],
        get_all: Callable[[], list[tuple[Any, ...]]],
        get_by_id: Callable[[int], tuple[Any, ...] | None],
        update: Callable[..., bool],
        delete: Callable[[int], bool],
        hint: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.fields = fields
        self.create = create
        self.get_all = get_all
        self.get_by_id = get_by_id
        self.update = update
        self.delete = delete
        self.entries: dict[str, ttk.Entry] = {}
        self.search_id = tk.StringVar()

        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        ttk.Label(self, text=title, style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 10)
        )

        self._build_form(hint)
        self._build_list()
        self.add_status_label(grid_row=2, columnspan=2)

    def _build_form(self, hint: str | None) -> None:
        form = ttk.LabelFrame(self, text="Данные записи", padding=12)
        form.grid(row=1, column=0, sticky=tk.NSEW, padx=(0, 12))
        form.columnconfigure(1, weight=1)

        for row, (key, label, _) in enumerate(self.fields):
            ttk.Label(form, text=f"{label}:").grid(row=row, column=0, sticky=tk.W, pady=4)
            entry = ttk.Entry(form, width=30)
            entry.grid(row=row, column=1, sticky=tk.EW, pady=4)
            self.entries[key] = entry

        button_row = len(self.fields)
        ttk.Button(form, text="Создать", command=self.create_record).grid(
            row=button_row, column=0, sticky=tk.EW, pady=(12, 4)
        )
        ttk.Button(form, text="Обновить", command=self.update_record).grid(
            row=button_row, column=1, sticky=tk.EW, pady=(12, 4)
        )
        ttk.Button(form, text="Удалить", command=self.delete_record).grid(
            row=button_row + 1, column=0, sticky=tk.EW, pady=4
        )
        ttk.Button(form, text="Очистить форму", command=self.clear_form).grid(
            row=button_row + 1, column=1, sticky=tk.EW, pady=4
        )
        if hint:
            ttk.Label(form, text=hint, wraplength=250).grid(
                row=button_row + 2, column=0, columnspan=2, sticky=tk.W, pady=(8, 0)
            )

    def _build_list(self) -> None:
        container = ttk.Frame(self)
        container.grid(row=1, column=1, sticky=tk.NSEW)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)

        search = ttk.Frame(container)
        search.grid(row=0, column=0, sticky=tk.EW, pady=(0, 8))
        ttk.Label(search, text="ID:").pack(side=tk.LEFT)
        ttk.Entry(search, textvariable=self.search_id, width=10).pack(side=tk.LEFT, padx=(4, 8))
        ttk.Button(search, text="Найти по ID", command=self.find_record).pack(side=tk.LEFT)
        ttk.Button(search, text="Показать все", command=self.refresh_records).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        columns = ("id",) + tuple(field[0] for field in self.fields)
        self.tree = ttk.Treeview(container, columns=columns, show="headings", selectmode="browse")
        for column, heading in zip(columns, ("ID",) + tuple(field[1] for field in self.fields)):
            self.tree.heading(column, text=heading)
            self.tree.column(column, width=125, minwidth=70, anchor=tk.W)
        self.tree.column("id", width=60, stretch=False)
        self.tree.grid(row=1, column=0, sticky=tk.NSEW)
        self.tree.bind("<<TreeviewSelect>>", self.select_record)

        scrollbar = ttk.Scrollbar(container, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky=tk.NS)
        self.tree.configure(yscrollcommand=scrollbar.set)

    def _record_values(self) -> list[Any]:
        return [converter(self.entries[key].get()) for key, _, converter in self.fields]

    def _selected_id(self) -> int:
        selected = self.tree.selection()
        if selected:
            return int(self.tree.item(selected[0], "values")[0])
        return parse_positive_integer(self.search_id.get(), "ID")

    def _insert_record(self, record: tuple[Any, ...]) -> None:
        # SELECT * возвращает поля модели и id последним; в таблице ID показываем первым.
        *values, record_id = record
        display_values = (record_id,) + tuple(format_value(value) for value in values)
        self.tree.insert("", tk.END, values=display_values)

    def _clear_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

    def refresh_records(self) -> None:
        records = self.run_action(self.get_all, f"Список «{self.title.lower()}» обновлён")
        if records is None:
            return
        self._clear_tree()
        for record in records:
            self._insert_record(record)

    def find_record(self) -> None:
        try:
            record_id = parse_positive_integer(self.search_id.get(), "ID")
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self.winfo_toplevel())
            return

        record = self.run_action(
            lambda: self.get_by_id(record_id), f"Запись с ID {record_id} найдена"
        )
        if record is None:
            if self.status.get().startswith("Ошибка:"):
                return
            self.show_status(f"Запись с ID {record_id} не найдена")
            messagebox.showinfo("Поиск", "Запись с таким ID не найдена.", parent=self.winfo_toplevel())
            return

        self._clear_tree()
        self._insert_record(record)
        item = self.tree.get_children()[0]
        self.tree.selection_set(item)
        self.tree.focus(item)

    def create_record(self) -> None:
        try:
            values = self._record_values()
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self.winfo_toplevel())
            return
        record_id = self.run_action(lambda: self.create(*values), "Запись успешно создана")
        if record_id is not None:
            self.search_id.set(str(record_id))
            self.clear_form(keep_search=True)
            self.refresh_records()

    def update_record(self) -> None:
        try:
            record_id = self._selected_id()
            values = self._record_values()
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self.winfo_toplevel())
            return
        updated = self.run_action(
            lambda: self.update(record_id, *values), "Запись успешно обновлена"
        )
        if updated is False:
            self.show_status(f"Запись с ID {record_id} не найдена")
            messagebox.showinfo("Обновление", "Запись с таким ID не найдена.", parent=self.winfo_toplevel())
        elif updated:
            self.refresh_records()

    def delete_record(self) -> None:
        try:
            record_id = self._selected_id()
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self.winfo_toplevel())
            return
        if not messagebox.askyesno(
            "Подтверждение удаления",
            f"Удалить запись с ID {record_id}?",
            parent=self.winfo_toplevel(),
        ):
            return
        deleted = self.run_action(
            lambda: self.delete(record_id), "Запись успешно удалена"
        )
        if deleted is False:
            self.show_status(f"Запись с ID {record_id} не найдена")
            messagebox.showinfo("Удаление", "Запись с таким ID не найдена.", parent=self.winfo_toplevel())
        elif deleted:
            self.clear_form()
            self.refresh_records()

    def select_record(self, _event: tk.Event[Any]) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        values = self.tree.item(selected[0], "values")
        self.search_id.set(values[0])
        for (_, _, _), value, entry in zip(self.fields, values[1:], self.entries.values()):
            entry.delete(0, tk.END)
            entry.insert(0, value)

    def clear_form(self, keep_search: bool = False) -> None:
        for entry in self.entries.values():
            entry.delete(0, tk.END)
        self.tree.selection_remove(self.tree.selection())
        if not keep_search:
            self.search_id.set("")
        self.show_status("Форма очищена")


class SystemTab(BaseTab):
    """Вкладка для явной инициализации схемы через ``backend.create_tables``."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        ttk.Label(self, text="Подготовка системы", style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(
            self,
            text=(
                "Перед началом работы заполните параметры PostgreSQL в .env. "
                "Кнопка создаст таблицы пользователей, столов и бронирований, если их ещё нет."
            ),
            wraplength=700,
        ).pack(anchor=tk.W, pady=(12, 20))
        ttk.Button(
            self, text="Подготовить базу данных", command=self.create_tables
        ).pack(anchor=tk.W)
        self.add_status_label()

    def create_tables(self) -> None:
        self.run_action(backend.create_tables, "База данных подготовлена")
        if not self.status.get().startswith("Ошибка:"):
            messagebox.showinfo(
                "Готово", "Таблицы пользователей, столов и бронирований готовы к работе.",
                parent=self.winfo_toplevel(),
            )


class AvailabilityTab(BaseTab):
    """Вкладка проверки доступности, соответствующая check_table_availability."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.table_id = ttk.Entry(self, width=25)
        self.starts_at = ttk.Entry(self, width=25)
        self.ends_at = ttk.Entry(self, width=25)
        self.exclude_booking_id = ttk.Entry(self, width=25)

        ttk.Label(self, text="Проверка доступности стола", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 10)
        )
        ttk.Label(
            self, text="Время укажите в формате ГГГГ-ММ-ДД ЧЧ:ММ."
        ).grid(row=1, column=0, columnspan=2, sticky=tk.W, pady=(0, 12))

        for row, (label, entry) in enumerate(
            (
                ("ID стола:", self.table_id),
                ("Начало:", self.starts_at),
                ("Окончание:", self.ends_at),
                ("Исключить ID бронирования:", self.exclude_booking_id),
            ),
            start=2,
        ):
            ttk.Label(self, text=label).grid(row=row, column=0, sticky=tk.W, pady=4)
            entry.grid(row=row, column=1, sticky=tk.W, pady=4)

        ttk.Button(self, text="Проверить", command=self.check_availability).grid(
            row=6, column=0, columnspan=2, sticky=tk.W, pady=(12, 0)
        )
        self.add_status_label(grid_row=7, columnspan=2)

    def check_availability(self) -> None:
        try:
            table_id = parse_positive_integer(self.table_id.get(), "ID стола")
            starts_at = parse_datetime(self.starts_at.get(), "Начало")
            ends_at = parse_datetime(self.ends_at.get(), "Окончание")
            excluded_value = self.exclude_booking_id.get().strip()
            exclude_booking_id = (
                parse_positive_integer(excluded_value, "Исключить ID бронирования")
                if excluded_value
                else None
            )
        except ValueError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=self.winfo_toplevel())
            return

        available = self.run_action(
            lambda: backend.check_table_availability(
                table_id, starts_at, ends_at, exclude_booking_id
            ),
            "Проверка доступности выполнена",
        )
        if available is None:
            return
        message = "Стол свободен на выбранный интервал." if available else "Стол уже занят на выбранный интервал."
        messagebox.showinfo("Доступность стола", message, parent=self.winfo_toplevel())


def run_app() -> None:
    """Создаёт и запускает приложение; не выполняется при импорте модуля."""
    app = BookingApplication()
    app.mainloop()


if __name__ == "__main__":
    run_app()
