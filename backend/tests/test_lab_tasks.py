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
