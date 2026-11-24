"""Задание студенту: разделы по его модемам и частотный план, при котором пары не мешают."""

from itertools import combinations

import pytest

from heimdall_server.services.lab_tasks import (
    SYMBOL_RATE_KSPS,
    TaskModem,
    build_task,
    pair_plan,
)
from heimdall_server.services.modem_checks import Carrier, Link, bandwidth_khz, min_gap_khz

BUS = Link("bus")


@pytest.fixture(autouse=True)
def _clean_state():
    # Заданию база не нужна: перекрываем общую фикстуру из conftest.
    yield


def params(section) -> dict[str, str]:
    return {param.name: param.value for param in section.params}


def test_three_pairs_on_one_bus_do_not_interfere():
    """Любые две несущие аудитории (6 модемов) разнесены больше, чем нужно приёмнику.

    Carrier search bw берём с запасом — 1800 кГц, как на модеме .103.
    """
    carriers = []
    for position in (1, 2, 3):
        plan = pair_plan(position, BUS)
        carriers += [plan.forward_khz, plan.back_khz]
    width = bandwidth_khz(SYMBOL_RATE_KSPS, None)
    carrier = Carrier(modem_id=1, title="", pair_position=1, point_khz=0, bandwidth_khz=width)
    gap = min_gap_khz(1800, SYMBOL_RATE_KSPS, carrier)
    assert all(abs(a - b) >= gap for a, b in combinations(carriers, 2))
    assert all(950_000 <= frequency <= 2_150_000 for frequency in carriers)


def test_dama_station_gets_only_its_section():
    hub = TaskModem("Стол 2", "hub", is_yours=False, serial_number="20097516")
    station = TaskModem("Стол 1", "station", is_yours=True, serial_number="20097360")
    task = build_task("dama", 2, [station, hub], BUS)
    assert task is not None
    (section,) = task.sections
    assert "станция" in section.title
    assert params(section)["RX — прямой канал центра"] == "1 460 000 кГц"
    assert "центром «Стол 2»" in task.goal


def test_dama_hub_writes_station_serial_and_matching_frequencies():
    hub = TaskModem("Стол 2", "hub", is_yours=True, serial_number="20097516")
    station = TaskModem("Стол 1", "station", is_yours=False, serial_number="20097360")
    task = build_task("dama", 1, [station, hub], BUS)
    assert task is not None
    (section,) = task.sections
    values = params(section)
    assert values["Serial number станции"] == "97360"
    assert values["TDM TX — прямой канал"] == "1 410 000 кГц"
    assert values["RX и Return channel — обратный"] == "1 400 000 кГц"
    assert any("Serial number: 97360" in step and "TX mode: ON" in step for step in section.steps)


def test_scpc_student_alone_gets_both_modems_with_mirrored_frequencies():
    a = TaskModem("Место 1 — A", None, is_yours=True, serial_number=None)
    b = TaskModem("Место 1 — B", None, is_yours=True, serial_number=None)
    task = build_task("scpc", 1, [a, b], BUS)
    assert task is not None
    first, second = (params(section) for section in task.sections)
    assert first["Частота передачи (TX)"] == second["Частота приёма (RX)"]
    assert first["Частота приёма (RX)"] == second["Частота передачи (TX)"]
    assert first["SVLAN к напарнику / от напарника"] == "11 / 12"
    assert second["SVLAN к напарнику / от напарника"] == "12 / 11"


def test_satellite_frequencies_come_from_teacher():
    a = TaskModem("A", None, is_yours=True, serial_number=None)
    b = TaskModem("B", None, is_yours=False, serial_number=None)
    task = build_task("scpc", 1, [a, b], Link("satellite", 2_325_000))
    assert task is not None
    assert params(task.sections[0])["Частота передачи (TX)"] == "назовёт преподаватель"


def test_r448tn_station_gets_its_own_frequencies_and_addresses():
    """Станцию задаёт роль, а не порядок в паре: здесь станция № 2 — первый модем."""
    second = TaskModem("Р-448ТН 2", "station2", is_yours=True, serial_number=None)
    first = TaskModem("Р-448ТН 1", "station1", is_yours=False, serial_number=None)
    task = build_task("r448tn", 1, [second, first], BUS)
    assert task is not None
    (section,) = task.sections
    assert section.title == "Модем «Р-448ТН 2» — станция № 2"
    values = params(section)
    assert values["Частота приёма (RX)"] == "3 788 238 кГц"
    assert values["Частота передачи (TX)"] == "6 110 634 кГц"
    assert values["IP address модема"] == "192.168.34.1 /24"
    assert values["TX map"] == "192.168.29.0 /24 → SVLAN 34"
    assert values["SVLAN RX"] == "29"
    assert values["ПК обучающегося"] == "192.168.34.234 /24, шлюз 192.168.34.1"
    assert values["MODCOD передачи"] == "SF QPSK 5/6"
    steps = "\n".join(section.steps)
    assert "Frequency (kHz): впишите 3788238" in steps
    assert "LO (kHz) 5150000" in steps and "SpInv поставьте" in steps
    assert "Адрес 10.10.10.102 в таблице не удаляйте" in steps
    assert "TLC enable" in steps and "ACM enable" in steps
    assert "станции № 1 «Р-448ТН 1» и № 2 «Р-448ТН 2»" in task.goal


def test_r448tn_station1_and_alone_without_roles():
    """Без ролей станции идут по порядку; один студент на оба модема получает обе секции."""
    a = TaskModem("A", None, is_yours=True, serial_number=None)
    b = TaskModem("B", None, is_yours=True, serial_number=None)
    task = build_task("r448tn", 3, [a, b], BUS)  # без плана — значения плана № 1 из пула
    assert task is not None
    first, second = task.sections
    assert first.title == "Модем «A» — станция № 1"
    values = params(first)
    assert values["Частота приёма (RX)"] == "3 789 366 кГц"
    assert values["Частота передачи (TX)"] == "6 111 762 кГц"
    assert values["IP address модема"] == "192.168.29.1 /24"
    assert values["TX map"] == "192.168.34.0 /24 → SVLAN 29"
    assert values["SVLAN RX"] == "34"
    assert values["ПК обучающегося"] == "192.168.29.229 /24, шлюз 192.168.29.1"
    assert any("ping 192.168.34.234" in step for step in first.steps)
    assert params(second)["IP address модема"] == "192.168.34.1 /24"
