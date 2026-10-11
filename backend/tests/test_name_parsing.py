import io

from openpyxl import Workbook

from heimdall_server.services.codes import CODE_ALPHABET, generate_code, normalize_code
from heimdall_server.services.name_parsing import (
    ParsedName,
    parse_csv,
    parse_full_name,
    parse_text,
    parse_xlsx,
)


def test_full_name_variants() -> None:
    assert parse_full_name("Иванов Иван Иванович") == ParsedName("Иванов", "Иван", "Иванович")
    assert parse_full_name("  12. петров пётр  ") == ParsedName("Петров", "Пётр", None)
    assert parse_full_name("3) СИДОРОВА АННА СЕРГЕЕВНА") == ParsedName(
        "Сидорова", "Анна", "Сергеевна"
    )
    assert parse_full_name("Римский-Корсаков Николай") == ParsedName(
        "Римский-Корсаков", "Николай", None
    )
    assert parse_full_name("Ёлкин Е.Е.") == ParsedName("Ёлкин", "Е.", "Е.")
    assert parse_full_name("Оглы Мамед Али оглы") == ParsedName("Оглы", "Мамед", "Али Оглы")


def test_garbage_is_rejected() -> None:
    assert parse_full_name("Иванов") is None
    assert parse_full_name("Список группы 333:") is None
    assert parse_full_name("123 456") is None
    assert parse_full_name("a b c d e f") is None


def test_parse_text_collects_skipped() -> None:
    result = parse_text("Список группы 333:\n1. Иванов Иван\n\n2. Петров Пётр Петрович\n???")
    assert result.names == [
        ParsedName("Иванов", "Иван", None),
        ParsedName("Петров", "Пётр", "Петрович"),
    ]
    assert result.skipped == ["Список группы 333:", "???"]


def test_parse_csv_cp1251_with_header() -> None:
    data = "№;Фамилия;Имя;Отчество\n1;Иванов;Иван;Иванович\n2;Петров;Пётр;\n".encode("cp1251")
    result = parse_csv(data)
    assert result.names == [
        ParsedName("Иванов", "Иван", "Иванович"),
        ParsedName("Петров", "Пётр", None),
    ]


def test_parse_xlsx_fio_column_and_headerless() -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(["№", "ФИО", "Группа"])
    ws.append([1, "Иванов Иван Иванович", "333"])
    ws.append([2, "Петров Пётр", "333"])
    buf = io.BytesIO()
    wb.save(buf)
    assert [n.last_name for n in parse_xlsx(buf.getvalue()).names] == ["Иванов", "Петров"]

    wb = Workbook()
    ws = wb.active
    ws.append([1, "Сидоров", "Сидор", "Сидорович"])
    buf = io.BytesIO()
    wb.save(buf)
    assert parse_xlsx(buf.getvalue()).names == [ParsedName("Сидоров", "Сидор", "Сидорович")]


def test_codes() -> None:
    for _ in range(100):
        code = generate_code()
        assert len(code) == 4
        assert set(code) <= set(CODE_ALPHABET)
    assert not set("01OIL") & set(CODE_ALPHABET)
    # Кириллица в русской раскладке превращается в латиницу
    assert normalize_code(" авс2 ") == "ABC2"
