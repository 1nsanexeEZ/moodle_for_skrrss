"""Разбор списков студентов: вставленный текст, CSV и Excel.

Понимает нумерацию («1. », «2) »), инициалы («Иванов И.И.»), разделители ; , и табуляцию,
а в таблицах — заголовки «Фамилия / Имя / Отчество» или «ФИО».
"""

import csv
import io
import re
from collections.abc import Iterable
from typing import NamedTuple

from openpyxl import load_workbook


class ParsedName(NamedTuple):
    last_name: str
    first_name: str
    middle_name: str | None


class ParseResult(NamedTuple):
    names: list[ParsedName]
    skipped: list[str]


_NUMBERING = re.compile(r"^\s*\d+\s*[.)\-:]?\s+")
_NAME_PART = re.compile(r"^[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё'\-.]*$")
_JOINED_INITIALS = re.compile(r"^([A-Za-zА-Яа-яЁё])\.\s*([A-Za-zА-Яа-яЁё])\.?$")
_DELIMITERS = re.compile(r"[;,\t]")

MAX_ROWS = 500


def _normalize_part(part: str) -> str:
    part = part.strip()
    # «иванов» / «ИВАНОВ» → «Иванов»; смешанный регистр («МакГрегор») не трогаем.
    if len(part) > 2 and (part.islower() or part.isupper()):
        part = "-".join(p.capitalize() for p in part.split("-"))
    elif len(part) <= 2:
        part = part.upper()
    return part


def parse_full_name(line: str) -> ParsedName | None:
    line = _NUMBERING.sub("", line).strip()
    parts = [p for p in re.split(r"[\s;,\t]+", line) if p]
    if len(parts) == 2 and (m := _JOINED_INITIALS.match(parts[1])):
        parts = [parts[0], f"{m.group(1)}.", f"{m.group(2)}."]
    if not 2 <= len(parts) <= 4 or not all(_NAME_PART.match(p) for p in parts):
        return None
    parts = [_normalize_part(p) for p in parts]
    middle = " ".join(parts[2:]) or None
    return ParsedName(parts[0], parts[1], middle)


def parse_text(text: str) -> ParseResult:
    names: list[ParsedName] = []
    skipped: list[str] = []
    for raw in text.splitlines()[:MAX_ROWS]:
        if not raw.strip():
            continue
        if parsed := parse_full_name(raw):
            names.append(parsed)
        else:
            skipped.append(raw.strip())
    return ParseResult(names, skipped)


def _find_header(row: list[str]) -> dict[str, int] | None:
    lowered = [c.strip().lower() for c in row]
    columns: dict[str, int] = {}
    for i, cell in enumerate(lowered):
        if cell in {"фио", "ф.и.о.", "ф. и. о.", "студент", "фамилия имя отчество"}:
            columns["full"] = i
        elif cell.startswith("фамилия"):
            columns["last"] = i
        elif cell == "имя":
            columns["first"] = i
        elif cell.startswith("отчество"):
            columns["middle"] = i
    if "full" in columns or {"last", "first"} <= columns.keys():
        return columns
    return None


def _cell(row: list[str], columns: dict[str, int], key: str) -> str:
    index = columns.get(key)
    return row[index] if index is not None and index < len(row) else ""


def parse_rows(rows: Iterable[list[str]]) -> ParseResult:
    names: list[ParsedName] = []
    skipped: list[str] = []
    header: dict[str, int] | None = None

    for count, raw_row in enumerate(rows):
        if count >= MAX_ROWS:
            break
        row = [str(c).strip() if c is not None else "" for c in raw_row]
        if not any(row):
            continue
        if header is None and (found := _find_header(row)):
            header = found
            continue

        if header:
            keys = ("full",) if "full" in header else ("last", "first", "middle")
            cells = [_cell(row, header, key) for key in keys]
        else:
            # Без заголовка: отбрасываем номера и пустые ячейки, остальное склеиваем в ФИО.
            cells = [c for c in row if c and not c.replace(".", "").isdigit()]

        line = " ".join(c for c in cells if c)
        if parsed := parse_full_name(line):
            names.append(parsed)
        elif line:
            skipped.append(line)
    return ParseResult(names, skipped)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_csv(data: bytes) -> ParseResult:
    text = _decode(data)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if _DELIMITERS.search(sample) else "\t"
    return parse_rows(csv.reader(io.StringIO(text), delimiter=delimiter))


def parse_xlsx(data: bytes) -> ParseResult:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = (
            [("" if v is None else str(v)) for v in row]
            for row in sheet.iter_rows(values_only=True)
        )
        return parse_rows(rows)
    finally:
        workbook.close()
