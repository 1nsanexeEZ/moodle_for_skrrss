"""Разбор JSON-файла с тестами: всё проверяется здесь, до первого обращения к базе.

Формат — те же поля, что у `TestCreate`: один тест, список тестов или `{"tests": [...]}`.
"""

import json
from collections.abc import Sequence
from typing import Any

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from heimdall_server.disciplines import Discipline
from heimdall_server.schemas.tests import TestCreate

# Весь список ошибок в одном сообщении не прочитать: хватит первых, остальные — числом.
MAX_SHOWN_ERRORS = 5
MAX_SHOWN_TITLE = 60

_ERROR_MESSAGES = {
    "missing": "обязательное поле не заполнено",
    "string_type": "ожидается строка",
    "string_unicode": "недопустимые символы",
    "string_too_short": "значение не может быть пустым",
    "string_too_long": "слишком длинное значение (не больше {max_length} символов)",
    "int_type": "ожидается целое число",
    "int_parsing": "ожидается целое число",
    "int_from_float": "ожидается целое число",
    "float_type": "ожидается число",
    "float_parsing": "ожидается число",
    "bool_type": "ожидается true или false",
    "bool_parsing": "ожидается true или false",
    "greater_than_equal": "значение должно быть не меньше {ge}",
    "less_than_equal": "значение должно быть не больше {le}",
    "list_type": "ожидается список",
    "too_long": "слишком много элементов (не больше {max_length})",
    "model_type": "ожидается объект с полями",
    "model_attributes_type": "ожидается объект с полями",
}
_LIST_ITEM_NAMES = {"questions": "вопрос", "options": "вариант", "accepted_answers": "ответ"}


class ImportFileError(Exception):
    """Файл не прочитать: не JSON, не та структура или в нём нет тестов."""


class ImportDataError(ImportFileError):
    """Файл прочитан, но какой-то из тестов не прошёл проверку."""


def _read_items(raw: bytes) -> list[Any]:
    try:
        # NaN и Infinity — расширение Python, а не JSON: в вопросах им делать нечего.
        data = json.loads(raw.decode("utf-8-sig"), parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ImportFileError("Файл не является корректным JSON в кодировке UTF-8") from error

    if isinstance(data, dict):
        items = data["tests"] if "tests" in data else [data]
    else:
        items = data
    if not isinstance(items, list):
        raise ImportFileError('Ожидается тест, список тестов или объект вида {"tests": [...]}')
    if not items:
        raise ImportFileError("В файле нет ни одного теста")
    return items


def _reject_constant(name: str) -> None:
    raise ValueError(f"Недопустимое значение {name}")


def _place(loc: Sequence[int | str]) -> str:
    """("questions", 0, "text") → «вопрос № 1, поле text»."""
    parts: list[str] = []
    for position, key in enumerate(loc):
        if isinstance(key, int):
            parts[-1] = f"{_LIST_ITEM_NAMES.get(str(loc[position - 1]), 'элемент')} № {key + 1}"
        else:
            parts.append(f"поле {key}")
    return ", ".join(parts)


def _message(error: ErrorDetails) -> str:
    context = error.get("ctx", {})
    if error["type"] == "value_error":
        # Сообщения собственных проверок схемы уже написаны по-русски.
        return str(context["error"])
    if error["type"] == "literal_error":
        return f"допустимые значения: {str(context['expected']).replace(' or ', ', ')}"
    template = _ERROR_MESSAGES.get(error["type"], "недопустимое значение")
    return template.format(**context)


def _test_label(number: int, item: Any) -> str:
    title = item.get("title") if isinstance(item, dict) else None
    if isinstance(title, str) and title.strip():
        return f"Тест № {number} («{title.strip()[:MAX_SHOWN_TITLE]}»)"
    return f"Тест № {number}"


def _describe(number: int, item: Any, error: ErrorDetails) -> str:
    place = ", ".join(filter(None, (_test_label(number, item), _place(error["loc"]))))
    return f"{place}: {_message(error)}"


def parse_tests_file(raw: bytes, discipline: Discipline | None = None) -> list[TestCreate]:
    """Проверяет весь файл целиком. Тесту без дисциплины достаётся `discipline`, если она задана,
    иначе значение по умолчанию из схемы. Ошибки собираются по всем тестам сразу.
    """
    items = _read_items(raw)
    tests: list[TestCreate] = []
    problems: list[str] = []
    for number, item in enumerate(items, start=1):
        if discipline is not None and isinstance(item, dict) and "discipline" not in item:
            item = {**item, "discipline": discipline}
        try:
            tests.append(TestCreate.model_validate(item))
        except ValidationError as error:
            problems.extend(_describe(number, item, e) for e in error.errors())
    if problems:
        shown = "; ".join(problems[:MAX_SHOWN_ERRORS])
        rest = len(problems) - MAX_SHOWN_ERRORS
        tail = f"; и ещё ошибок: {rest}" if rest > 0 else ""
        raise ImportDataError(f"Ни один тест не добавлен. {shown}{tail}")
    return tests
