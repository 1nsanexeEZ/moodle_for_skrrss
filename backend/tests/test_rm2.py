"""РМ № 2 «точка-многоточка»: группа из 4 модемов на снимках настроенного рабочего места.

Страницы сняты 2026-11-06 с модемов .233 (центр), .234 (inroute), .231 и .232 (станции):
fixtures/rm2_*. Частоты на снимках соответствуют плану № 1, адреса — прежней схеме аудитории.
"""

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError

from heimdall_server.services.lab_catalog import LAB_CATALOG, RM2_LAB
from heimdall_server.services.lab_progress import slot_roles
from heimdall_server.services.lab_tasks import TaskModem, build_task
from heimdall_server.services.modem_checks import (
    IF_MAX_KHZ,
    IF_MIN_KHZ,
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
)
from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.services.r448tn_progress import RX_LO_KHZ, TX_LO_KHZ
from heimdall_server.services.r448tn_progress import SYMBOL_RATE_KSPS as RM1_SYMBOL_RATE_KSPS
from heimdall_server.services.r448tn_progress import default_assignment as rm1_default_assignment
from heimdall_server.services.rm2_progress import (
    FORWARD_SYMBOL_RATE_KSPS,
    MANAGEMENT_SUBNET,
    RETURN_SYMBOL_RATE_KSPS,
    ROLES,
    STAGES,
    Rm2Assignment,
    default_assignment,
    evaluate_rm2,
    group_assignment,
    management_addresses,
    role_values,
    roles_of,
)
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.emulator import Air, build_air
from heimdall_server.uhp.emulator.state import Route, configure_ready_pair
from heimdall_server.uhp.models import UhpConfig, UhpRoute, UhpStatus
from tests.test_labs import _make_group, _student_headers
from tests.test_modems import Network

FIXTURES = Path(__file__).parent / "fixtures"
HUB, INROUTE, STATION1, STATION2 = (role.key for role in ROLES)
ROLE_KEYS = [HUB, INROUTE, STATION1, STATION2]
SNAPSHOTS = {
    HUB: "rm2_hub",
    INROUTE: "rm2_inroute",
    STATION1: "rm2_station1",
    STATION2: "rm2_station2",
}
LOS_KHZ = 4_750_000 + 5_150_000


def _modem(folder: str) -> httpx.MockTransport:
    root = FIXTURES / folder

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.raw_path.decode().lstrip("/").replace("?da=", "_").replace("&dA=", "_rc")
        path = root / f"{name}.html"
        if not path.is_file():
            return httpx.Response(404)
        return httpx.Response(200, text=path.read_text("utf-8"))

    return httpx.MockTransport(handler)


async def _snapshot(folder: str) -> tuple[UhpStatus, UhpConfig]:
    async with httpx.AsyncClient(transport=_modem(folder)) as http:
        snapshot = await UhpClient("http://10.215.17.231", http).read_snapshot()
    assert snapshot.config is not None
    return snapshot.status, snapshot.config


def _view(title: str, status: UhpStatus | None, config: UhpConfig | None) -> ModemView:
    return ModemView(title=title, online=True, status=status, config=config)


@pytest.fixture
async def group() -> dict[str, ModemView]:
    return {
        key: _view(f"Модем {key}", *await _snapshot(folder)) for key, folder in SNAPSHOTS.items()
    }


def _with_cn(view: ModemView, cn_db: float = 7.0) -> ModemView:
    assert view.status
    demodulator = view.status.demodulator.model_copy(update={"cn_db": cn_db})
    return _view(
        view.title, view.status.model_copy(update={"demodulator": demodulator}), view.config
    )


def _with_routes(view: ModemView, *routes: UhpRoute) -> ModemView:
    assert view.config
    return _view(view.title, view.status, view.config.model_copy(update={"routes": list(routes)}))


def _route(kind: str, network: str, svlan: int | None = None) -> UhpRoute:
    return UhpRoute(
        kind=kind,  # type: ignore[arg-type]
        type_code="A",
        vlan=None,
        network=network,
        destination=None,
        svlan=svlan,
        priority=None,
        title="",
    )


def all_items(progress: PairProgress) -> dict[str, ProgressItem]:
    return {item.key: item for stage in progress.stages for item in stage.items}


def failed(progress: PairProgress) -> dict[str, str | None]:
    return {key: item.hint for key, item in all_items(progress).items() if not item.ok}


def _snapshot_assignment() -> Rm2Assignment:
    data = default_assignment().model_dump()
    for role, subnet in (("station1", 5), ("station2", 6)):
        data[role].update(ip_address=f"192.168.{subnet}.1", svlan=subnet)
    for values in data.values():
        values.pop("pc_address", None)
    return group_assignment(data)


# --- роли и чтение модемов -----------------------------------------------------------------------


def test_group_is_hub_inroute_and_two_stations():
    assert [role.mode for role in ROLES] == [
        "DAMA hub",
        "DAMA inroute",
        "DAMA station",
        "DAMA station",
    ]
    # Роли группы не совпадают с ролями DAMA и Р-448ТН: у тех занятий свои проверки.
    assert not set(ROLE_KEYS) & {"hub", "station", "station1", "station2"}
    assert RM2_LAB.team_size == 4
    assert RM2_LAB.topology == "p2mp"
    assert RM2_LAB.integration_status == "server_polling"


def test_roles_come_from_slots_or_from_order():
    stored = [STATION2, HUB, INROUTE, STATION1]
    assert [role.key for role in roles_of(stored)] == stored
    assert [role.key for role in roles_of([HUB, HUB, None, None])] == ROLE_KEYS


class _Slot:
    def __init__(self, position: int, role: str | None) -> None:
        self.position, self.role = position, role


def test_slot_roles_of_other_topologies_are_the_same():
    pair = [_Slot(1, None), _Slot(2, None)]
    assert slot_roles(pair, "scpc") == {1: "a", 2: "b"}  # type: ignore[arg-type]
    dama = [_Slot(1, "station"), _Slot(2, "hub")]
    assert slot_roles(dama, "dama") == {1: "station", 2: "hub"}  # type: ignore[arg-type]
    r448tn = [_Slot(1, "station2"), _Slot(2, "station1")]
    assert slot_roles(r448tn, "r448tn") == {1: "b", 2: "a"}  # type: ignore[arg-type]
    group = [_Slot(position + 1, key) for position, key in enumerate(reversed(ROLE_KEYS))]
    assert slot_roles(group, "p2mp") == {  # type: ignore[arg-type]
        1: STATION2,
        2: STATION1,
        3: INROUTE,
        4: HUB,
    }


async def test_inroute_is_read_without_transmit_tabs(group: dict[str, ModemView]):
    """У inroute на модеме нет вкладок TX и Modulator, зато есть Return channel станции."""
    profile = group[INROUTE].profile
    assert profile is not None and profile.mode == "DAMA inroute"
    assert profile.tx is None and profile.modulator is None
    assert [channel.serial_number for channel in profile.return_channels] == [36391, 0]
    assert profile.return_channels[0].frequency_khz == 6_115_522


# --- план № 1 — эталон ---------------------------------------------------------------------------


async def test_reference_workplace_passes_its_saved_plan(group: dict[str, ModemView]):
    progress = evaluate_rm2(group, _snapshot_assignment())
    assert [stage.key for stage in progress.stages] == [key for key, _, _ in STAGES]
    assert sum(weight for _, _, weight in STAGES) == 100
    # Сохранённое задание остаётся рабочим после изменения плана № 1.
    assert failed(progress) == {}
    assert progress.link_up
    assert progress.percent == 100
    assert progress.stage == "done"


async def test_cn_outside_the_norm_is_reported(group: dict[str, ModemView]):
    progress = evaluate_rm2(
        {**group, STATION2: _with_cn(group[STATION2], 12.5)}, _snapshot_assignment()
    )
    assert set(failed(progress)) == {f"cn_{STATION2}"}
    assert progress.percent < 100
    hint = failed(progress)[f"cn_{STATION2}"] or ""
    assert "12.5" in hint and "6–12" in hint and "Modulator" in hint
    low = evaluate_rm2({**group, HUB: _with_cn(group[HUB], 5.0)})
    assert "Return channel 1" in (failed(low)[f"cn_{HUB}"] or "")


async def test_inroute_is_not_checked_as_a_transmitter(group: dict[str, ModemView]):
    items = all_items(evaluate_rm2(group))
    assert f"mod_{INROUTE}" not in items
    assert f"tx_lo_{INROUTE}" not in items
    assert f"ref10_{INROUTE}" not in items
    assert f"dem_{INROUTE}" in items
    assert items[f"running_{INROUTE}"].owners == [INROUTE]
    # Станция в режиме inroute — не станция.
    assert group[STATION1].config and group[STATION1].config.active_profile
    wrong = group[STATION1].config.active_profile.model_copy(update={"mode": "DAMA inroute"})
    view = _view(
        group[STATION1].title,
        group[STATION1].status,
        group[STATION1].config.model_copy(update={"active_profile": wrong}),
    )
    item = all_items(evaluate_rm2({**group, STATION1: view}))[f"running_{STATION1}"]
    assert item.ok is False and "DAMA station" in (item.hint or "")


async def test_return_channels_follow_serial_numbers(group: dict[str, ModemView]):
    """Станция № 1 записана у центра, станция № 2 — у inroute, а не наоборот."""
    items = all_items(evaluate_rm2(group))
    assert items[f"return_{STATION1}"].ok and items[f"return_{STATION2}"].ok
    assert items[f"return_{STATION1}"].owners == [HUB, STATION1]
    assert items[f"return_{STATION2}"].owners == [INROUTE, STATION2]
    # Станции перепутаны: у центра нет SN этой станции.
    swapped = evaluate_rm2({**group, STATION1: group[STATION2], STATION2: group[STATION1]})
    hint = failed(swapped)[f"return_{STATION1}"] or ""
    assert "Serial number 36391" in hint


async def test_silent_modem_is_not_passed_and_not_failed_on_settings(group: dict[str, ModemView]):
    silent = ModemView(title="Станция 2", online=False, status=None, config=None)
    items = all_items(evaluate_rm2({**group, STATION2: silent}))
    assert items[f"online_{STATION2}"].ok is False
    assert items[f"online_{HUB}"].ok is True
    for key in (f"mgmt_{STATION2}", f"running_{STATION2}", f"rx_{STATION2}", f"ip_{STATION2}"):
        assert items[key].ok is None
        assert "не отвечает" in (items[key].hint or "")
    assert evaluate_rm2({**group, STATION2: silent}).percent < 100


# --- задание группы: частотный план № 1 и правки преподавателя -----------------------------------


# План № 1 числами, а не формулой: план нельзя сдвинуть случайно. Занятый группой участок ПЧ,
# кГц: низ полосы прямого канала и верх полосы станции № 2.
PLAN_IF_SPAN = (1_356_636, 1_365_936)
# РМ № 3 на той же шине ПЧ: низ прямого канала и верх второго канала TDMA, кГц.
RM3_IF_SPAN = (1_345_020, 1_356_636)


def _band(center_khz: int, symbol_rate_ksps: int) -> tuple[int, int]:
    """Занятая полоса несущей на ПЧ: SymRate × 1,2 вокруг центра."""
    half = symbol_rate_ksps * 6 // 10
    return center_khz - half, center_khz + half


def _plan_bands() -> list[tuple[int, int]]:
    """Полосы плана на ПЧ: со стороны передачи центра и станций и со стороны всех приёмников."""
    plan = default_assignment()
    forward, inward = FORWARD_SYMBOL_RATE_KSPS, RETURN_SYMBOL_RATE_KSPS
    return [
        _band(plan.hub.tx_khz - TX_LO_KHZ, forward),
        _band(plan.station1.tx_khz - TX_LO_KHZ, inward),
        _band(plan.station2.tx_khz - TX_LO_KHZ, inward),
        _band(RX_LO_KHZ - plan.station1.rx_khz, forward),
        _band(RX_LO_KHZ - plan.station2.rx_khz, forward),
        _band(RX_LO_KHZ - plan.hub.rx_khz, inward),
        _band(RX_LO_KHZ - plan.inroute.rx_khz, inward),
    ]


def _plan_span() -> tuple[int, int]:
    bands = _plan_bands()
    return min(low for low, _ in bands), max(high for _, high in bands)


def _rm1_bands() -> list[tuple[int, int]]:
    """Полосы плана № 1 РМ № 1 на ПЧ: передача и приём обеих станций."""
    pair = rm1_default_assignment()
    centers = [
        pair.station1.tx_khz - TX_LO_KHZ,
        pair.station2.tx_khz - TX_LO_KHZ,
        RX_LO_KHZ - pair.station1.rx_khz,
        RX_LO_KHZ - pair.station2.rx_khz,
    ]
    return [_band(center, RM1_SYMBOL_RATE_KSPS) for center in centers]


def test_default_plan_values():
    plan = default_assignment()
    # Значения плана проходят ту же проверку, что и правки преподавателя.
    assert Rm2Assignment.model_validate(plan.model_dump()) == plan
    # Передача и приём одной несущей сходятся при заданных LO.
    assert plan.hub.tx_khz + plan.station1.rx_khz == LOS_KHZ
    assert plan.hub.tx_khz + plan.station2.rx_khz == LOS_KHZ
    assert plan.station1.tx_khz + plan.hub.rx_khz == LOS_KHZ
    assert plan.station2.tx_khz + plan.inroute.rx_khz == LOS_KHZ
    assert (plan.hub.tx_khz, plan.hub.rx_khz, plan.inroute.rx_khz) == (
        6_107_458,
        3_786_306,
        3_784_478,
    )
    assert (plan.station1.tx_khz, plan.station2.tx_khz, plan.station1.rx_khz) == (
        6_113_694,
        6_115_522,
        3_792_542,
    )
    assert (plan.hub.ip_address, plan.hub.svlan) == ("192.168.4.1", 4)
    assert plan.inroute.ip_address == "192.168.4.2"
    assert (plan.station1.ip_address, plan.station1.svlan) == ("192.168.6.1", 6)
    assert (plan.station2.ip_address, plan.station2.svlan) == ("192.168.5.1", 5)
    assert (plan.hub.pc_address, plan.station1.pc_address, plan.station2.pc_address) == (
        "192.168.4.3",
        "192.168.6.2",
        "192.168.5.2",
    )
    # Без сохранённого задания — план № 1.
    assert group_assignment(None) == plan


def test_plan_occupies_its_if_span_inside_the_modem_range():
    assert _plan_span() == PLAN_IF_SPAN
    assert all(IF_MIN_KHZ <= low and high <= IF_MAX_KHZ for low, high in _plan_bands())


def test_plan_stays_clear_of_rm1_and_rm3_on_the_shared_bus():
    rm1 = _rm1_bands()
    for rm2_low, rm2_high in _plan_bands():
        assert all(rm2_high <= low or high <= rm2_low for low, high in rm1)
    # Несущие РМ № 1 стоят между прямым каналом и обратными каналами РМ № 2.
    hub_high = _plan_bands()[0][1]
    station_low = min(low for low, _ in _plan_bands()[1:3])
    assert min(low for low, _ in rm1) - hub_high == 1940
    assert station_low - max(high for _, high in rm1) == 1104
    # План № 1 снят с эталона и примыкает к каналам TDMA РМ № 3 без зазора.
    assert _plan_span()[0] == RM3_IF_SPAN[1]


def test_plan_one_routing_follows_the_classroom_diagram():
    plan = default_assignment()
    hub = role_values(ROLES[0], plan)
    assert (hub.rx_khz, hub.ip_address, hub.svlan_rx) == (3_786_306, "192.168.4.1", 6)
    assert hub.tx_maps == (("192.168.6.0", 4), ("192.168.5.0", 4))
    inroute = role_values(ROLES[1], plan)
    assert (inroute.ip_address, inroute.tx_maps, inroute.svlan_rx) == ("192.168.4.2", (), 5)
    assert role_values(ROLES[2], plan).tx_maps == (("192.168.4.0", 6),)
    station = role_values(ROLES[3], plan)
    assert station.tx_maps == (("192.168.4.0", 5),)
    assert station.svlan_rx == 4


def test_plan_does_not_share_networks_or_svlans_with_rm1():
    def network(address: str) -> str:
        return address.rsplit(".", 1)[0]

    plan = default_assignment()
    members = (plan.hub, plan.station1, plan.station2)
    pair = rm1_default_assignment()
    stations = (pair.station1, pair.station2)
    assert not {network(m.ip_address) for m in members} & {network(s.ip_address) for s in stations}
    assert not {m.svlan for m in members} & {s.svlan for s in stations}


def _edited() -> Rm2Assignment:
    """Преподаватель сменил сети и SVLAN, сдвинул частоты второй станции."""
    data = default_assignment().model_dump()
    data["hub"].update(ip_address="192.168.40.1", svlan=40, pc_address="192.168.40.3")
    data["inroute"].update(ip_address="192.168.40.2", rx_khz=3_790_000)
    data["station1"].update(ip_address="192.168.41.1", svlan=41, pc_address="192.168.41.2")
    data["station2"].update(
        ip_address="192.168.42.1", svlan=42, tx_khz=6_110_000, pc_address="192.168.42.222"
    )
    return Rm2Assignment.model_validate(data)


def test_legacy_plan_chooses_unused_pc_addresses_without_changing_modems():
    data = _edited().model_dump(exclude={"hub": {"pc_address"}, "station1": {"pc_address"}})
    data["inroute"]["ip_address"] = "192.168.40.3"
    data["station1"]["ip_address"] = "192.168.41.2"
    plan = group_assignment(data)
    assert plan.hub.pc_address == "192.168.40.2"
    assert plan.inroute.ip_address == "192.168.40.3"
    assert plan.station1.ip_address == "192.168.41.2"
    assert plan.station1.pc_address == "192.168.41.1"
    assert plan.station2.pc_address == "192.168.42.222"


async def test_checks_follow_values_set_by_the_teacher(group: dict[str, ModemView]):
    progress = evaluate_rm2(group, _edited())
    bad = failed(progress)
    assert "192.168.40.1" in (bad[f"ip_{HUB}"] or "")
    assert "192.168.41.0" in (bad[f"txmap1_{HUB}"] or "")
    assert "41" in (bad[f"svlanrx_{HUB}"] or "")
    assert "3790000" in (bad[f"rx_{INROUTE}"] or "")
    assert "6110000" in (bad[f"return_{STATION2}"] or "")
    assert "192.168.40.0" in (bad[f"txmap1_{STATION2}"] or "")
    # Что не менялось, остаётся верным.
    assert f"rx_{STATION1}" not in bad and f"tx_{HUB}" not in bad
    # Эталон по своим значениям проходит: проверка смотрит только на задание.
    assert failed(evaluate_rm2(group, _snapshot_assignment())) == {}


@pytest.mark.parametrize(
    ("role", "patch", "message"),
    [
        ("inroute", {"ip_address": "192.168.9.2"}, "одной сети"),
        ("inroute", {"ip_address": "192.168.4.1"}, "один адрес"),
        ("station1", {"ip_address": "192.168.4.7"}, "разные сети"),
        ("station2", {"svlan": 6}, "разные SVLAN"),
        ("hub", {"ip_address": "192.168.4.0"}, "адрес сети"),
        ("hub", {"ip_address": "999.1.1.1"}, "Неверный IP"),
        ("hub", {"pc_address": "192.168.4.2"}, "уже занят"),
        ("station1", {"pc_address": "192.168.6.1"}, "уже занят"),
        ("station2", {"pc_address": "192.168.9.2"}, "одной сети"),
        ("station2", {"pc_address": "192.168.5.255"}, "адрес сети"),
    ],
)
def test_bad_assignment_is_rejected(role: str, patch: dict, message: str):
    data = default_assignment().model_dump()
    data[role].update(patch)
    with pytest.raises(ValidationError, match=message):
        Rm2Assignment.model_validate(data)


# --- управляющий адрес ---------------------------------------------------------------------------


async def test_management_address_comes_from_routing_table(group: dict[str, ModemView]):
    assert str(MANAGEMENT_SUBNET) == "10.10.10.0/24"
    assert group[HUB].config is not None
    # На эталоне управляющий адрес заводской (10.0.0.x): он тоже засчитывается.
    assert management_addresses(group[HUB].config) == ["10.0.0.153"]
    classroom = _with_routes(group[HUB], _route("ip_address", "10.10.10.105 /24"))
    assert classroom.config is not None
    assert management_addresses(classroom.config) == ["10.10.10.105"]
    # Опрашивается модем по 10.215.17.x, но важна только таблица маршрутов.
    without = _with_routes(
        group[HUB],
        _route("ip_address", "192.168.4.1 /24"),
        _route("ip_address", "10.215.17.233 /24"),
    )
    item = all_items(evaluate_rm2({**group, HUB: without}))[f"mgmt_{HUB}"]
    assert item.ok is False
    assert "10.10.10.0/24" in (item.hint or "") and "10.215.17.233/24" in (item.hint or "")


async def test_management_address_ignores_other_routes_and_service_addresses(
    group: dict[str, ModemView],
):
    config = group[HUB].config
    assert config is not None
    routes = [
        _route("tx_map", "10.0.0.5 /24", svlan=7),
        _route("ip_address", "10.0.0.0 /24"),
        _route("ip_address", "10.0.0.255 /24"),
        _route("ip_address", "10.0.1.5 /24"),
        _route("ip_address", "не адрес"),
    ]
    assert management_addresses(config.model_copy(update={"routes": routes})) == []


async def test_missing_management_address_blocks_completion(group: dict[str, ModemView]):
    """За управляющий адрес нет процента, но группа без него не выполнена."""
    ready = {key: _with_cn(view) for key, view in group.items()}
    assert ready[HUB].config is not None
    routes = [r for r in ready[HUB].config.routes if not r.network.startswith("10.0.0.")]
    progress = evaluate_rm2(
        {**ready, HUB: _with_routes(ready[HUB], *routes)}, _snapshot_assignment()
    )
    assert set(failed(progress)) == {f"mgmt_{HUB}"}
    assert progress.percent == 99
    assert progress.stage == "address"


# --- задание обучающегося -------------------------------------------------------------------------


def _task_modems(yours: str) -> list[TaskModem]:
    serials = {STATION1: "40336588", STATION2: "40336391"}
    return [
        TaskModem(f"Стол {index}", key, is_yours=key == yours, serial_number=serials.get(key))
        for index, key in enumerate(ROLE_KEYS, start=1)
    ]


def _task_text(yours: str, assignment: Rm2Assignment | None = None) -> str:
    task = build_task("p2mp", 1, _task_modems(yours), Link(), 1, assignment)
    assert task is not None
    (section,) = task.sections
    params = "\n".join(f"{param.name}: {param.value}" for param in section.params)
    return "\n".join([section.title, params, *section.steps])


def test_task_of_each_role_has_its_values():
    hub = _task_text(HUB)
    assert "Стол 1" in hub and "DAMA hub" in hub
    assert "Frequency (kHz): впишите 6107458" in hub
    assert "Frequency (kHz): впишите 3786306" in hub
    assert "Serial number: 36588" in hub and "Station number: впишите 1" in hub
    assert "Ссылка «Add TX map»: сеть 192.168.5.0" in hub
    assert "Ссылка «Add TX map»: сеть 192.168.6.0" in hub
    assert "10.10.10.0/24" in hub

    inroute = _task_text(INROUTE)
    assert "Frequency (kHz): впишите 3784478" in inroute
    assert "Serial number: 36391" in inroute and "Station number: впишите 2" in inroute
    assert "Add TX map" not in inroute and "Modulator" not in inroute.replace("у inroute", "")
    assert "192.168.4.2" in inroute

    station = _task_text(STATION2)
    assert "Frequency (kHz): впишите 3792542" in station
    assert "6 115 522" in station and "SymRate (kSps): впишите 1370" in station
    assert "Ссылка «Add TX map»: сеть 192.168.4.0, маска 24, SVLAN 5" in station
    assert "Add SVLAN RX»: SVLAN 4" in station


def test_task_follows_values_set_by_the_teacher():
    text = _task_text(STATION2, _edited())
    assert "192.168.42.1" in text
    assert "сеть 192.168.40.0, маска 24, SVLAN 42" in text
    assert "SVLAN RX: 40" in text
    assert "6 110 000" in text
    assert "192.168.5.1" not in text
    assert "192.168.42.222 /24, шлюз 192.168.42.1" in text
    # Без значения задания — план № 1.
    task = build_task("p2mp", 1, _task_modems(STATION1), Link(), 2)
    assert task is not None
    assert "192.168.6.1" in "\n".join(p.value for p in task.sections[0].params)


@pytest.mark.parametrize(
    ("role", "pc", "management", "address", "gateway"),
    [
        (HUB, "ПК5", "10.10.10.155", "192.168.4.3", "192.168.4.1"),
        (INROUTE, "ПК5", "10.10.10.155", "192.168.4.3", "192.168.4.1"),
        (STATION1, "ПК7", "10.10.10.153", "192.168.6.2", "192.168.6.1"),
        (STATION2, "ПК6", "10.10.10.154", "192.168.5.2", "192.168.5.1"),
    ],
)
def test_task_distinguishes_management_and_exercise_addresses(
    role, pc, management, address, gateway
):
    text = _task_text(role)
    assert f"{pc}, LAN2" in text
    assert f"{management} /24" in text
    assert f"{address} /24, шлюз {gateway}" in text
    assert f"IP {address}, маска 255.255.255.0, шлюз {gateway}" in text


def test_task_of_a_wrong_size_group_is_none():
    assert build_task("p2mp", 1, _task_modems(HUB)[:2], Link()) is None
    # Остальным занятиям по-прежнему нужна пара.
    assert build_task("dama", 1, _task_modems(HUB), Link()) is None


# --- каталог, запуск, монитор --------------------------------------------------------------------


@pytest.fixture
async def air(app: FastAPI) -> AsyncIterator[Air]:
    air = build_air(4)
    poller: ModemPoller = app.state.modem_poller
    poller.transport = Network(air)
    yield air
    poller.transport = None


async def _register(client: AsyncClient, air: Air) -> list[int]:
    ids = []
    for index, modem in enumerate(air.modems):
        response = await client.post(
            "/api/labs/modems",
            json={"title": f"Стол {index + 1}", "address": modem.management_ip},
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def _body(
    group_id: int,
    modem_ids: list[int],
    students: list[dict],
    **pair: object,
) -> dict:
    # Один обучающийся ведёт центр и inroute, другой — обе станции.
    student_ids = [students[0]["id"], students[0]["id"], students[1]["id"], students[1]["id"]]
    return {
        "lab_key": "rm2",
        "group_id": group_id,
        "allow_without_admission": True,
        "modem_pairs": [
            {
                "modems": [
                    {"modem_id": modem_id, "student_id": student_id, "role": key}
                    for modem_id, student_id, key in zip(
                        modem_ids, student_ids, ROLE_KEYS, strict=True
                    )
                ],
                **pair,
            }
        ],
    }


async def test_catalog_offers_group_roles_and_plans(teacher_client: AsyncClient, air: Air):
    assert RM2_LAB in LAB_CATALOG
    catalog = (await teacher_client.get("/api/labs/catalog")).json()
    entries = {entry["key"]: entry for entry in catalog}
    rm2 = entries["rm2"]
    assert rm2["integration_status"] == "server_polling"
    assert rm2["team_size"] == 4
    assert rm2["modem_roles"] == ROLE_KEYS
    assert rm2["frequency_plans"] == []
    # По умолчанию один план — № 1.
    assert [plan["number"] for plan in rm2["rm2_plans"]] == [1]
    assert rm2["rm2_plans"][0]["hub"]["tx_khz"] == 6_107_458
    # У РМ № 1 всё как было.
    rm1 = entries["r448tn-c-band"]
    assert rm1["modem_roles"] == ["station1", "station2"]
    assert rm1["rm2_plans"] == []
    assert rm1["frequency_plans"][0]["station1"]["ip_address"] == "192.168.29.1"


async def test_group_of_four_launches_and_shows_on_the_monitor(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    # Сервер опрашивает модемы по другим адресам: 10.0.0.x есть только в их таблице маршрутов.
    # У четвёртого модема управляющего адреса нет.
    for index, modem in enumerate(air.modems[:3]):
        modem.config.routes.append(Route("A", f"10.0.0.{111 + index} /24", "LAN, LOCAL"))
    await poller.poll_due()

    response = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text
    launch = response.json()
    (pair,) = launch["pairs"]
    assert all(not modem["address"].startswith("10.0.0.") for modem in pair["modems"])
    assert [modem["role"] for modem in pair["modems"]] == ROLE_KEYS
    assert [modem["position"] for modem in pair["modems"]] == [1, 2, 3, 4]
    # План по номеру группы, значения подставлены из пула.
    assert pair["frequency_plan"] == 1
    assert pair["assignment"] is None
    assert pair["rm2_assignment"]["hub"]["tx_khz"] == 6_107_458
    assert pair["plan_edited"] is False
    assert [stage["key"] for stage in pair["progress"]["stages"]] == [k for k, _, _ in STAGES]
    # У заводских модемов совпадают лишь отдельные настройки Site setup.
    assert pair["start_percent"] < 10
    items = all_items(PairProgress.model_validate(pair["progress"]))
    assert items[f"online_{HUB}"].ok is True
    assert items[f"mgmt_{HUB}"].ok is True
    assert items[f"mgmt_{STATION2}"].ok is False
    assert items[f"running_{HUB}"].ok is False
    assert len(pair["members"]) == 2
    assert [modem["student_id"] for modem in pair["modems"]] == [
        students[0]["id"],
        students[0]["id"],
        students[1]["id"],
        students[1]["id"],
    ]

    # Процент пересчитывается кругом опроса, как у остальных занятий.
    await poller.poll_due()
    await poller.update_progress()
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert pair["progress"] is not None
    assert pair["completed_at"] is None

    # С какого компьютера бы обучающийся ни зашёл, задание определяет его вход, а не адрес ПК.
    headers = await _student_headers(client, students[0])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [modem["role"] for modem in command["modems"]] == ROLE_KEYS
    assert [modem["is_yours"] for modem in command["modems"]] == [True, True, False, False]
    assert [section["title"] for section in command["task"]["sections"]] == [
        "Модем «Стол 1» — DAMA Hub, режим DAMA hub",
        "Модем «Стол 2» — DAMA Inroute, режим DAMA inroute",
    ]
    headers = await _student_headers(client, students[1])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [modem["is_yours"] for modem in command["modems"]] == [False, False, True, True]
    assert [section["title"] for section in command["task"]["sections"]] == [
        "Модем «Стол 3» — DAMA Station № 1, режим DAMA station",
        "Модем «Стол 4» — DAMA Station № 2, режим DAMA station",
    ]
    # Процент обучающегося — по его двум модемам.
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert len({member["student_id"] for member in pair["members"]}) == 2
    # «Что не доделал»: непройденные проверки модемов каждого обучающегося, у каждого свои.
    todo = {member["student_id"]: member["todo"] for member in pair["members"]}
    assert all(todo.values())
    assert todo[students[0]["id"]] != todo[students[1]["id"]]
    assert {"stage", "title", "hint", "no_data"} <= set(todo[students[0]["id"]][0])

    # Методичка, привязанная к РМ № 2, приходит в задании; общая и чужого РМ — нет.
    for title, lab_key in (("РМ № 2", "rm2"), ("РМ № 3", "rm3"), ("Общая", "")):
        uploaded = await teacher_client.post(
            "/api/materials",
            files={"file": ("m.pdf", b"%PDF-1.7", "application/pdf")},
            data={"title": title, "discipline": "skrrss", "lab_key": lab_key},
        )
        assert uploaded.status_code == 201, uploaded.text
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert [material["title"] for material in command["materials"]] == ["РМ № 2"]

    busy = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students)
    )
    assert busy.status_code == 409


async def test_created_plan_launches_and_a_missing_one_is_refused(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    await app.state.modem_poller.poll_due()

    missing = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students, frequency_plan=2)
    )
    assert missing.status_code == 400
    assert "плана № 2 нет" in missing.json()["detail"]
    created = await teacher_client.post(
        "/api/labs/frequency-plans",
        json={"lab_key": "rm2", "assignment": _edited().model_dump()},
    )
    assert created.json() == {"number": 2}
    response = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students, frequency_plan=2)
    )
    assert response.status_code == 201, response.text
    (pair,) = response.json()["pairs"]
    assert pair["frequency_plan"] == 2
    assert pair["rm2_assignment"] == _edited().model_dump()
    assert pair["plan_edited"] is False


async def test_teacher_sets_plan_and_values_of_a_group(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    await app.state.modem_poller.poll_due()

    too_big = await teacher_client.post(
        "/api/labs/launches",
        json=_body(group_id, modem_ids, students, frequency_plan=2),
    )
    assert too_big.status_code == 400
    bad = default_assignment().model_dump()
    bad["station2"]["svlan"] = bad["station1"]["svlan"]
    rejected = await teacher_client.post(
        "/api/labs/launches",
        json=_body(group_id, modem_ids, students, rm2_assignment=bad),
    )
    assert rejected.status_code == 422

    edited = _edited().model_dump()
    response = await teacher_client.post(
        "/api/labs/launches",
        json=_body(group_id, modem_ids, students, rm2_assignment=edited),
    )
    assert response.status_code == 201, response.text
    launch_id = response.json()["id"]
    (pair,) = response.json()["pairs"]
    assert pair["frequency_plan"] == 1
    assert pair["rm2_assignment"] == edited
    assert pair["plan_edited"] is True
    routing = next(s for s in pair["progress"]["stages"] if s["key"] == "routing")
    assert any("192.168.40.1" in item["title"] for item in routing["items"])

    # Значения сохраняются и видны обучающемуся, «как в прошлый раз» их помнит.
    fetched = await teacher_client.get(f"/api/labs/launches/{launch_id}")
    assert fetched.json()["pairs"][0]["rm2_assignment"] == edited
    layout = (
        await teacher_client.get(
            "/api/labs/modem-layout", params={"group_id": group_id, "lab_key": "rm2"}
        )
    ).json()
    assert layout["pairs"][0]["rm2_assignment"] == edited
    assert layout["pairs"][0]["assignment"] is None
    headers = await _student_headers(client, students[1])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    values = {p["name"]: p["value"] for p in command["task"]["sections"][0]["params"]}
    assert values["IP address модема"] == "192.168.41.1 /24"
    assert values["TX map"] == "192.168.40.0 /24 → SVLAN 41"
    assert values["ПК7, LAN2 — IP для работы"] == "192.168.41.2 /24, шлюз 192.168.41.1"
    station2 = {p["name"]: p["value"] for p in command["task"]["sections"][1]["params"]}
    assert station2["ПК6, LAN2 — IP для работы"] == "192.168.42.222 /24, шлюз 192.168.42.1"


async def test_each_student_leads_two_modems(app: FastAPI, teacher_client: AsyncClient, air: Air):
    group_id, students = await _make_group(app, student_count=4)
    modem_ids = await _register(teacher_client, air)
    body = _body(group_id, modem_ids, students)
    slots = body["modem_pairs"][0]["modems"]
    # За центром и inroute разные обучающиеся — так нельзя.
    split = [{**slots[0], "student_id": students[2]["id"]}, *slots[1:]]
    response = await teacher_client.post(
        "/api/labs/launches", json={**body, "modem_pairs": [{"modems": split}]}
    )
    assert response.status_code == 400
    assert "два модема" in response.json()["detail"]
    # Четыре разных обучающегося — тоже.
    four = [{**slot, "student_id": students[i]["id"]} for i, slot in enumerate(slots)]
    response = await teacher_client.post(
        "/api/labs/launches", json={**body, "modem_pairs": [{"modems": four}]}
    )
    assert response.status_code == 400


async def test_group_must_have_four_modems_with_own_roles(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    body = _body(group_id, modem_ids, students)

    # Пара модемов для группы не подходит.
    two = {**body, "modem_pairs": [{"modems": body["modem_pairs"][0]["modems"][:2]}]}
    response = await teacher_client.post("/api/labs/launches", json=two)
    assert response.status_code == 400
    assert "модемов: 4" in response.json()["detail"]

    # Роли не те: два центра, роли другого занятия, без ролей.
    for roles in (
        [HUB, HUB, STATION1, STATION2],
        ["hub", "station", "station1", "station2"],
        [None, None, None, None],
    ):
        slots = [
            {**slot, "role": role}
            for slot, role in zip(body["modem_pairs"][0]["modems"], roles, strict=True)
        ]
        response = await teacher_client.post(
            "/api/labs/launches", json={**body, "modem_pairs": [{"modems": slots}]}
        )
        assert response.status_code == 400, roles
        assert "РМ № 2" in response.json()["detail"]

    # Одинаковые модемы — ошибка на уровне схемы, как и у пар.
    same = [{**slot, "modem_id": modem_ids[0]} for slot in body["modem_pairs"][0]["modems"]]
    response = await teacher_client.post(
        "/api/labs/launches", json={**body, "modem_pairs": [{"modems": same}]}
    )
    assert response.status_code == 422


async def test_layout_is_shared_only_between_labs_of_one_size(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=4)
    modem_ids = await _register(teacher_client, air)

    # Сначала занятие на парах: пара модемов, модемы освобождаются после завершения.
    pairs = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-scpc-link",
            "group_id": group_id,
            "modem_pairs": [
                {
                    "modems": [
                        {"modem_id": modem_ids[0], "student_id": students[0]["id"]},
                        {"modem_id": modem_ids[1], "student_id": students[1]["id"]},
                    ]
                }
            ],
        },
    )
    assert pairs.status_code == 201, pairs.text
    await teacher_client.post(f"/api/labs/launches/{pairs.json()['id']}/close")

    # Потом группа РМ № 2.
    response = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text
    rm2_launch = response.json()["id"]

    async def layout(**params: str) -> dict:
        return (
            await teacher_client.get(
                "/api/labs/modem-layout", params={"group_id": group_id, **params}
            )
        ).json()

    own = await layout(lab_key="rm2")
    assert own["source_launch_id"] == rm2_launch
    assert [slot["role"] for slot in own["pairs"][0]["modems"]] == ROLE_KEYS
    assert own["pairs"][0]["modems"][0]["student_id"] == students[0]["id"]
    # РМ № 1 и старые клиенты — прежнюю пару, группа им не мешает.
    for found in (await layout(lab_key="r448tn-c-band"), await layout()):
        assert found["source_launch_id"] == pairs.json()["id"]
        assert [slot["modem_id"] for slot in found["pairs"][0]["modems"]] == modem_ids[:2]


# --- остальные занятия не сломаны ---------------------------------------------------------------


async def test_pair_labs_still_need_exactly_two_modems(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=4)
    modem_ids = await _register(teacher_client, air)
    slots = [
        {"modem_id": modem_id, "student_id": students[index]["id"]}
        for index, modem_id in enumerate(modem_ids)
    ]
    for lab_key in ("uhp-scpc-link", "uhp-dama-link", "r448tn-c-band"):
        for count in (3, 4):
            response = await teacher_client.post(
                "/api/labs/launches",
                json={
                    "lab_key": lab_key,
                    "group_id": group_id,
                    "modem_pairs": [{"modems": slots[:count]}],
                },
            )
            assert response.status_code == 400, (lab_key, count)
            assert "модемов: 2" in response.json()["detail"]


async def test_rm1_pair_is_unaffected_by_group_labs(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    """РМ № 1 запускается как раньше: своё задание, план и проверки, никаких полей РМ № 2."""
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    await app.state.modem_poller.poll_due()
    response = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "r448tn-c-band",
            "group_id": group_id,
            "allow_without_admission": True,
            "modem_pairs": [
                {
                    "modems": [
                        {
                            "modem_id": modem_ids[0],
                            "student_id": students[0]["id"],
                            "role": "station1",
                        },
                        {
                            "modem_id": modem_ids[1],
                            "student_id": students[1]["id"],
                            "role": "station2",
                        },
                    ],
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    (pair,) = response.json()["pairs"]
    assert pair["frequency_plan"] == 1
    assert pair["rm2_assignment"] is None
    assert pair["assignment"]["station1"]["ip_address"] == "192.168.29.1"
    assert pair["plan_edited"] is False
    assert [stage["key"] for stage in pair["progress"]["stages"]] == [
        "site",
        "profile",
        "link",
        "level",
        "routing",
    ]
    headers = await _student_headers(client, students[0])
    command = (await client.get("/api/student/labs/command", headers=headers)).json()
    assert "частотный план № 1" in command["task"]["goal"]
    values = {p["name"]: p["value"] for p in command["task"]["sections"][0]["params"]}
    assert values["IP address модема"] == "192.168.29.1 /24"
    layout = (
        await teacher_client.get(
            "/api/labs/modem-layout", params={"group_id": group_id, "lab_key": "r448tn-c-band"}
        )
    ).json()
    assert layout["pairs"][0]["assignment"]["station1"]["svlan"] == 29
    assert layout["pairs"][0]["rm2_assignment"] is None


async def test_scpc_pair_still_reaches_link_after_generalisation(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    configure_ready_pair(air.modems[0], air.modems[1], air)
    poller: ModemPoller = app.state.modem_poller
    group_id, students = await _make_group(app)
    modem_ids = await _register(teacher_client, air)
    await poller.poll_due()
    response = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "uhp-scpc-link",
            "group_id": group_id,
            "modem_pairs": [
                {
                    "modems": [
                        {"modem_id": modem_ids[0], "student_id": students[0]["id"]},
                        {"modem_id": modem_ids[1], "student_id": students[1]["id"]},
                    ]
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["pairs"][0]["progress"]["link_up"] is True
