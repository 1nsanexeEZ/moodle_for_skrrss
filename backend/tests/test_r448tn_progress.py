"""Этапы лабораторной «РМ № 1. Настройка Р-448ТН: С-диапазон, без КА»
на реальных страницах UHP-20X 3.5.

Страницы сняты с модемов аудитории (fixtures/r448tn_c_station1 — станция № 1, _station2 — № 2).
Site setup на них эталонный: питание LNB на Rx1 и опорная 10 МГц на Transmit включены, питание BUC
и 10 МГц на Rx1 — нет. В момент снимка C/N у корреспондентов был вне 6–8 дБ (34.2 дБ у станции № 2
и 12.1 дБ у станции № 1). «Исправленная пара» — те же снимки с C/N в норме.
"""

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from heimdall_server.config import Settings
from heimdall_server.models import LabModem, LabPair, LabPairModem
from heimdall_server.services.lab_progress import update_pair
from heimdall_server.services.modem_checks import (
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
    member_percent,
)
from heimdall_server.services.r448tn_progress import (
    STAGES,
    PairAssignment,
    evaluate_r448tn,
    pool_assignment,
)
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.models import UhpConfig, UhpRoute, UhpStatus

FIXTURES = Path(__file__).parent / "fixtures"
AS_IS_FAILED = {"cn_a", "cn_b"}


@pytest.fixture(autouse=True)
def _clean_state():
    # Правилам база не нужна: перекрываем общую фикстуру из conftest.
    yield


def _modem(folder: str) -> httpx.MockTransport:
    root = FIXTURES / folder

    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.raw_path.decode().lstrip("/").replace("?da=", "_").replace("&dA=", "_rc")
        return httpx.Response(200, text=(root / f"{name}.html").read_text("utf-8"))

    return httpx.MockTransport(handler)


async def _snapshot(folder: str) -> tuple[UhpStatus, UhpConfig]:
    async with httpx.AsyncClient(transport=_modem(folder)) as http:
        snapshot = await UhpClient("http://10.215.17.101", http).read_snapshot()
    assert snapshot.config is not None
    return snapshot.status, snapshot.config


def _view(title: str, status: UhpStatus | None, config: UhpConfig | None) -> ModemView:
    return ModemView(title=title, online=True, status=status, config=config)


async def real_pair() -> tuple[ModemView, ModemView]:
    """Как сейчас в аудитории."""
    return (
        _view("Станция 1", *await _snapshot("r448tn_c_station1")),
        _view("Станция 2", *await _snapshot("r448tn_c_station2")),
    )


def fixed(m: ModemView, cn_db: float = 7.0) -> ModemView:
    """C/N сигнала корреспондента на демодуляторе — `cn_db` (Site setup у снимков уже эталонный)."""
    assert m.status and m.config
    config = m.config
    status = m.status.model_copy(
        update={"demodulator": m.status.demodulator.model_copy(update={"cn_db": cn_db})}
    )
    return _view(m.title, status, config)


def with_profile(m: ModemView, **changes: object) -> ModemView:
    assert m.config and m.config.active_profile
    profile = m.config.active_profile.model_copy(update=changes)
    return _view(m.title, m.status, m.config.model_copy(update={"active_profile": profile}))


def all_items(progress: PairProgress) -> dict[str, ProgressItem]:
    return {item.key: item for stage in progress.stages for item in stage.items}


def failed(progress: PairProgress) -> set[str]:
    return {key for key, item in all_items(progress).items() if not item.ok}


async def test_as_in_the_classroom_now():
    s1, s2 = await real_pair()
    progress = evaluate_r448tn(s1, s2)
    assert [stage.key for stage in progress.stages] == [key for key, _, _ in STAGES]
    assert failed(progress) == AS_IS_FAILED
    items = all_items(progress)
    # C/N сигнала станции № 1 меряет станция № 2, а крутит TX level сама станция № 1.
    assert items["cn_a"].owners == ["a"]
    assert "34.2" in (items["cn_a"].hint or "") and "увеличьте число" in (items["cn_a"].hint or "")
    assert "12.1" in (items["cn_b"].hint or "")
    assert progress.link_up
    assert progress.stage == "level"
    # site 20 + профиль 30 + связь 20 + уровень 0 + IP routing 20.
    assert progress.percent == 90


async def test_fixed_pair_is_hundred_percent():
    s1, s2 = await real_pair()
    progress = evaluate_r448tn(fixed(s1), fixed(s2))
    assert failed(progress) == set()
    assert progress.percent == 100
    assert progress.stage == "done"


async def test_wrong_rx_frequency():
    s1, s2 = await real_pair()
    assert s2.profile is not None
    rx = s2.profile.rx.model_copy(update={"frequency_khz": 3_789_366})
    progress = evaluate_r448tn(fixed(s1), with_profile(fixed(s2), rx=rx))
    assert failed(progress) == {"rx_b"}
    hint = all_items(progress)["rx_b"].hint or ""
    assert "TDM/SCPC RX" in hint and "3788238" in hint and "3789366" in hint


async def test_wrong_tx_modcod():
    s1, s2 = await real_pair()
    assert s1.profile is not None and s1.profile.tx is not None
    tx = s1.profile.tx.model_copy(update={"modcod": "SF QPSK 3/4"})
    progress = evaluate_r448tn(with_profile(fixed(s1), tx=tx), fixed(s2))
    assert failed(progress) == {"tx_a"}
    assert "SF QPSK 5/6" in (all_items(progress)["tx_a"].hint or "")


async def test_no_svlan_rx():
    s1, s2 = await real_pair()
    s1 = fixed(s1)
    assert s1.config is not None
    routes = [route for route in s1.config.routes if route.kind != "svlan_rx"]
    s1 = _view(s1.title, s1.status, s1.config.model_copy(update={"routes": routes}))
    progress = evaluate_r448tn(s1, fixed(s2))
    assert failed(progress) == {"svlanrx_a"}
    assert "Add SVLAN RX: 34" in (all_items(progress)["svlanrx_a"].hint or "")


async def test_tx_map_to_wrong_svlan():
    s1, s2 = await real_pair()
    s2 = fixed(s2)
    assert s2.config is not None
    routes = [
        route.model_copy(update={"svlan": 35}) if route.kind == "tx_map" else route
        for route in s2.config.routes
    ]
    s2 = _view(s2.title, s2.status, s2.config.model_copy(update={"routes": routes}))
    progress = evaluate_r448tn(fixed(s1), s2)
    assert failed(progress) == {"txmap_b"}
    assert "SVLAN 35" in (all_items(progress)["txmap_b"].hint or "")


async def test_tlc_enabled_and_unread_tabs():
    s1, s2 = await real_pair()
    progress = evaluate_r448tn(with_profile(fixed(s1), tlc_enabled=True), fixed(s2))
    assert failed(progress) == {"adaptive_a"}
    assert "TLC enable" in (all_items(progress)["adaptive_a"].hint or "")
    # Вкладки TLC и ACM не читали (старый клиент) — не штрафуем.
    unread = with_profile(fixed(s1), tlc_enabled=None, acm_enabled=None)
    assert all_items(evaluate_r448tn(unread, fixed(s2)))["adaptive_a"].ok is True


async def test_no_link_means_no_level():
    s1, s2 = await real_pair()
    s2 = fixed(s2)
    assert s2.status is not None
    demodulator = s2.status.demodulator.model_copy(update={"is_up": False, "cn_db": 0.0})
    s2 = _view(s2.title, s2.status.model_copy(update={"demodulator": demodulator}), s2.config)
    progress = evaluate_r448tn(fixed(s1), s2)
    assert failed(progress) == {"link_ab", "cn_a"}
    items = all_items(progress)
    assert items["link_ab"].owners == ["a", "b"]
    assert "Сначала связь" in (items["cn_a"].hint or "")
    assert not progress.link_up


async def test_low_cn_asks_to_raise_level():
    s1, s2 = await real_pair()
    # Демодулятор станции № 2 слышит станцию № 1 слабо: громче передавать станции № 1.
    progress = evaluate_r448tn(fixed(s1), fixed(s2, cn_db=4.5))
    assert failed(progress) == {"cn_a"}
    hint = all_items(progress)["cn_a"].hint or ""
    assert "4.5" in hint and "у «Станция 1»" in hint and "уменьшите число" in hint


async def test_offline_modem_has_no_data():
    s1, _ = await real_pair()
    offline = ModemView(title="Станция 2", online=False, status=None, config=None)
    progress = evaluate_r448tn(fixed(s1), offline)
    items = all_items(progress)
    unknown = {key for key, item in items.items() if item.ok is None}
    # Всё о станции № 2, связь и C/N станции № 1: его меряет демодулятор станции № 2.
    expected = {key for key in items if key.endswith("_b")} | {"link_ab", "link_ba", "cn_a"}
    assert unknown == expected
    assert all("не отвечает" in (items[key].hint or "") for key in unknown)
    # Проверки станции № 1 по ней самой выполнены.
    assert {key for key, item in items.items() if item.ok is False} == set()


async def test_no_profile():
    s1, s2 = await real_pair()
    s1 = fixed(s1)
    assert s1.config is not None
    s1 = _view(s1.title, s1.status, s1.config.model_copy(update={"active_profile": None}))
    items = all_items(evaluate_r448tn(s1, fixed(s2)))
    for key in ("running_a", "rx_a", "tx_a", "adaptive_a", "txon_a"):
        assert items[key].ok is False and "Profiles" in (items[key].hint or ""), key


async def test_each_station_gets_own_percent():
    """Станция № 1 не включила питание LNB: её процент ниже, у станции № 2 — 100 %."""
    s1, s2 = await real_pair()
    s1 = fixed(s1)
    assert s1.config is not None
    site = s1.config.site
    config = s1.config.model_copy(
        update={
            "site": site.model_copy(update={"rx1": site.rx1.model_copy(update={"power": False})})
        }
    )
    progress = evaluate_r448tn(_view(s1.title, s1.status, config), fixed(s2))
    assert failed(progress) == {"power_a"}
    assert member_percent(progress, ["b"]) == 100
    assert member_percent(progress, ["a"]) < 100
    assert member_percent(progress, ["a", "b"]) == progress.percent


async def test_swapped_roles_follow_what_was_configured():
    """Преподаватель назначил станцией № 1 модем, настроенный как станция № 2 (так было на
    занятии): сервер меняет роли местами и оценивает пару по фактической настройке."""
    now = datetime.now(UTC)
    settings = Settings(database_url="postgresql+asyncpg://unused")

    def slot(
        position: int, role: str, folder_snapshot: tuple[UhpStatus, UhpConfig]
    ) -> LabPairModem:
        status, config = folder_snapshot
        modem = LabModem(
            id=position,
            title=f"Стол {position}",
            address=f"10.0.0.{position}",
            status=status.model_dump(mode="json"),
            status_at=now,
            config=config.model_dump(mode="json"),
            config_at=now,
        )
        return LabPairModem(position=position, modem=modem, modem_title=modem.title, role=role)

    station2 = slot(1, "station1", await _snapshot("r448tn_c_station2"))
    station1 = slot(2, "station2", await _snapshot("r448tn_c_station1"))
    pair = LabPair(position=1, modems=[station2, station1], members=[], progress=None)

    update_pair(pair, Link("bus", 0), [], settings, now, "r448tn")

    assert (station1.role, station2.role) == ("station1", "station2")
    assert pair.progress_percent == 90
    assert failed(PairProgress.model_validate(pair.progress)) == AS_IS_FAILED

    # Повторный пересчёт ничего не переставляет обратно.
    update_pair(pair, Link("bus", 0), [], settings, now, "r448tn")
    assert (station1.role, station2.role) == ("station1", "station2")


def with_site(m: ModemView, rx1: dict[str, bool], transmit: dict[str, bool]) -> ModemView:
    assert m.config
    site = m.config.site
    update = {
        "rx1": site.rx1.model_copy(update=rx1),
        "transmit": site.transmit.model_copy(update=transmit),
    }
    return _view(
        m.title, m.status, m.config.model_copy(update={"site": site.model_copy(update=update)})
    )


@pytest.mark.parametrize(
    ("rx1", "transmit", "key", "hint"),
    [
        ({"power": False}, {}, "power_a", "Rx1: отметьте Power"),
        ({}, {"power": True}, "power_a", "Transmit: снимите Power"),
        ({"ref_10mhz": True}, {}, "ref10_a", "Rx1: снимите 10MHz"),
        ({}, {"ref_10mhz": False}, "ref10_a", "Transmit: отметьте 10MHz"),
    ],
)
async def test_power_and_reference_follow_the_task(
    rx1: dict[str, bool], transmit: dict[str, bool], key: str, hint: str
):
    """Питание LNB включено, BUC — нет; опорная 10 МГц на BUC (Transmit) включена, на LNB — нет."""
    s1, s2 = await real_pair()
    progress = evaluate_r448tn(with_site(fixed(s1), rx1, transmit), fixed(s2))
    assert failed(progress) == {key}
    assert hint in (all_items(progress)[key].hint or "")


def test_frequency_plans_shift_both_carriers() -> None:
    from heimdall_server.services.r448tn_progress import (
        FREQUENCY_PLAN_STEP_KHZ,
        STATIONS,
        default_frequency_plan,
        pool_assignment,
        station_plan,
    )

    # План № 1 — исходное задание целиком, с адресами и SVLAN.
    assert station_plan(1) == STATIONS[1]
    assert station_plan(2, pool_assignment(1)) == STATIONS[2]
    two = station_plan(1, pool_assignment(2))
    assert two.tx_khz == STATIONS[1].tx_khz + FREQUENCY_PLAN_STEP_KHZ
    assert two.rx_khz == STATIONS[1].rx_khz - FREQUENCY_PLAN_STEP_KHZ
    subnets = set()
    for plan in range(1, 7):
        pool = pool_assignment(plan)
        one, other = station_plan(1, pool), station_plan(2, pool)
        # Передача станции № 1 и приём станции № 2 — одна и та же несущая на ПЧ в любом плане.
        assert one.tx_khz - 4_750_000 == 5_150_000 - other.rx_khz
        assert other.tx_khz - 4_750_000 == 5_150_000 - one.rx_khz
        # TX map станции ведёт в сеть корреспондента, его SVLAN станция принимает.
        assert one.tx_map_network == other.ip_address.removesuffix(".1") + ".0"
        assert other.tx_map_network == one.ip_address.removesuffix(".1") + ".0"
        assert one.svlan_rx == other.tx_map_svlan and other.svlan_rx == one.tx_map_svlan
        subnets |= {one.tx_map_network, other.tx_map_network}
    # На общем коммутаторе у рабочих мест разные сети.
    assert len(subnets) == 12
    assert [default_frequency_plan(n) for n in (1, 2, 6, 7)] == [1, 2, 6, 1]


# Снимок модемов 10.215.17.101 и .102 от 2026-11-06: связь поднята, но не по плану № 1.
LIVE_AS_SET = {
    "a": ("192.168.8.1", "192.168.7.0", 8, 7, 3_789_650, 6_111_178),
    "b": ("192.168.7.1", "192.168.8.0", 7, 8, 3_788_822, 6_110_350),
}


def _with_routes(
    m: ModemView, ip: str, tx_map: str, tx_svlan: int, rx_svlan: int, rx_khz: int, tx_khz: int
) -> ModemView:
    """Как на живых модемах: заводские адреса не мешают, маска через пробел."""
    assert m.config is not None
    common = {"vlan": None, "title": "", "priority": None, "destination": None}
    routes = [
        UhpRoute(kind="ip_address", type_code="A", network=network, svlan=None, **common)
        for network in ("192.168.222.222 /29", "10.0.0.185 /24", f"{ip} /24")
    ]
    routes += [
        UhpRoute(kind="tx_map", type_code="M", network=f"{tx_map} /24", svlan=tx_svlan, **common),
        UhpRoute(
            kind="svlan_rx", type_code="V", network=f"Svlan-{rx_svlan}", svlan=rx_svlan, **common
        ),
    ]
    view = _view(m.title, m.status, m.config.model_copy(update={"routes": routes}))
    assert view.profile is not None and view.profile.tx is not None
    rx = view.profile.rx.model_copy(update={"frequency_khz": rx_khz})
    tx = view.profile.tx.model_copy(update={"frequency_khz": tx_khz})
    return with_profile(view, rx=rx, tx=tx)


def _assignment(*live: tuple) -> PairAssignment:
    def station(ip: str, _map: str, svlan: int, _rx: int, rx_khz: int, tx_khz: int) -> dict:
        return {
            "rx_khz": rx_khz,
            "tx_khz": tx_khz,
            "ip_address": ip,
            "svlan": svlan,
            "pc_address": ip.removesuffix(".1") + ".200",
        }

    return PairAssignment(station1=station(*live[0]), station2=station(*live[1]))


async def test_link_state_off_task_when_stations_agree_but_differ_from_assignment() -> None:
    s1, s2 = await real_pair()
    one, two = fixed(s1), fixed(s2)
    one = _with_routes(one, *LIVE_AS_SET["a"])
    two = _with_routes(two, *LIVE_AS_SET["b"])

    progress = evaluate_r448tn(one, two)
    assert progress.link_up
    assert progress.link_state == "off_task"
    assert all_items(progress)["ip_a"].ok is False

    # Те же значения, заданные преподавателем для этой пары, — уже связь по заданию.
    assigned = evaluate_r448tn(one, two, _assignment(LIVE_AS_SET["a"], LIVE_AS_SET["b"]))
    assert assigned.link_state == "task"
    assert all_items(assigned)["ip_a"].ok and all_items(assigned)["txmap_b"].ok
    assert all_items(assigned)["svlanrx_a"].ok and all_items(assigned)["rx_b"].ok


async def test_link_state_carrier_when_routing_does_not_meet() -> None:
    s1, s2 = await real_pair()
    wrong_svlan = (*LIVE_AS_SET["b"][:3], 99, *LIVE_AS_SET["b"][4:])
    progress = evaluate_r448tn(
        _with_routes(fixed(s1), *LIVE_AS_SET["a"]), _with_routes(fixed(s2), *wrong_svlan)
    )
    assert progress.link_up and progress.link_state == "carrier"


async def test_link_state_none_without_link() -> None:
    s1, s2 = await real_pair()
    assert evaluate_r448tn(s1, s2).link_state == "task"
    assert s2.status is not None
    down = s2.status.demodulator.model_copy(update={"is_up": False})
    silent = _view(s2.title, s2.status.model_copy(update={"demodulator": down}), s2.config)
    progress = evaluate_r448tn(s1, silent)
    assert not progress.link_up and progress.link_state is None


@pytest.mark.parametrize(
    ("patch", "message"),
    [
        ({"pc_address": "192.168.99.5"}, "не в сети модема"),
        ({"pc_address": "192.168.29.1"}, "один адрес"),
        ({"ip_address": "192.168.29.0"}, "адрес сети"),
        ({"ip_address": "999.1.1.1"}, "Неверный IP"),
    ],
)
def test_assignment_rejects_bad_addresses(patch: dict, message: str) -> None:
    good = pool_assignment(1).model_dump()
    with pytest.raises(ValueError, match=message):
        PairAssignment(**{**good, "station1": {**good["station1"], **patch}})


def test_assignment_rejects_one_network_for_both_stations() -> None:
    good = pool_assignment(1).model_dump()
    same = {**good["station2"], "ip_address": "192.168.29.2", "pc_address": "192.168.29.3"}
    with pytest.raises(ValueError, match="одна сеть"):
        PairAssignment(station1=good["station1"], station2=same)
