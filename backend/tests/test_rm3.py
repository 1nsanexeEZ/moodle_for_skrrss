"""РМ № 3 «звезда»: группа из 4 модемов на снимках настроенного рабочего места.

Страницы сняты 2026-11-09 с модемов .31 (центр) и .32–.34 (станции): fixtures/rm3_*. Нормы C/N на
эталоне выполнены только на центре, станции принимают центр сильнее нормы, поэтому для 100 % C/N
подставляется поверх снимка, а сами снимки не меняются.
"""

from collections.abc import AsyncIterator
from itertools import pairwise
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import ValidationError

from heimdall_server.services.lab_catalog import LAB_CATALOG, RM3_LAB, modems_in_group
from heimdall_server.services.lab_progress import slot_roles
from heimdall_server.services.lab_tasks import TaskModem, build_task
from heimdall_server.services.modem_checks import (
    IF_MAX_KHZ,
    IF_MIN_KHZ,
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
    member_percent,
)
from heimdall_server.services.modem_poller import ModemPoller
from heimdall_server.services.rm3_progress import (
    CN_ON_HUB_MAX_DB,
    CN_ON_HUB_MIN_DB,
    CN_ON_STATION_MAX_DB,
    CN_ON_STATION_MIN_DB,
    FREQUENCY_PLANS,
    HUB,
    PLAN_SUBNETS,
    REFERENCE_PLAN,
    ROLES,
    RX_LO_KHZ,
    STAGES,
    STATIONS,
    TX_LO_KHZ,
    Rm3Assignment,
    assigned_plan,
    default_frequency_plan,
    evaluate_rm3,
    group_assignment,
    if_bands,
    pool_assignment,
    role_values,
    roles_of,
    seating_error,
)
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.emulator import Air, build_air
from heimdall_server.uhp.models import UhpConfig, UhpHubStation, UhpStatus
from heimdall_server.uhp.pages import READ_ONLY_PATHS
from tests.test_labs import _make_group, _student_headers
from tests.test_modems import Network

FIXTURES = Path(__file__).parent / "fixtures"
HUB_KEY = HUB.key
ST1, ST2, ST3 = (role.key for role in STATIONS)
ROLE_KEYS = [HUB_KEY, ST1, ST2, ST3]
SNAPSHOTS = {
    HUB_KEY: "rm3_hub",
    ST1: "rm3_station1",
    ST2: "rm3_station2",
    ST3: "rm3_station3",
}
ADDRESSES = {
    HUB_KEY: "10.215.17.31",
    ST1: "10.215.17.32",
    ST2: "10.215.17.33",
    ST3: "10.215.17.34",
}
ON_NORM = 13.0


def _page(folder: str, request: httpx.Request) -> httpx.Response:
    name = request.url.raw_path.decode().lstrip("/").replace("?da=", "_")
    path = FIXTURES / folder / f"{name}.html"
    if not path.is_file():
        return httpx.Response(404)
    text = path.read_text("utf-8")
    if name == "cc4":
        # На снятом эталоне у станции № 3 сеть и SVLAN 4, в задании их заменяют 33.
        text = (
            text.replace("192.168.4.", "192.168.33.")
            .replace("Svlan-4", "Svlan-33")
            .replace("<TD>*<TD>4<TD>", "<TD>*<TD>33<TD>")
        )
    return httpx.Response(200, text=text)


def _modem(folder: str, requested: list[str] | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if requested is not None:
            requested.append(request.url.raw_path.decode())
        return _page(folder, request)

    return httpx.MockTransport(handler)


async def _snapshot(folder: str) -> tuple[UhpStatus, UhpConfig]:
    async with httpx.AsyncClient(transport=_modem(folder)) as http:
        snapshot = await UhpClient("http://10.215.17.31", http).read_snapshot()
    assert snapshot.config is not None
    return snapshot.status, snapshot.config


def _view(title: str, status: UhpStatus | None, config: UhpConfig | None) -> ModemView:
    return ModemView(title=title, online=True, status=status, config=config)


@pytest.fixture
async def group() -> dict[str, ModemView]:
    """Снимки как есть: станции принимают центр сильнее нормы."""
    return {
        key: _view(f"Модем {key}", *await _snapshot(folder)) for key, folder in SNAPSHOTS.items()
    }


def _with_cn(view: ModemView, cn_db: float | None = ON_NORM) -> ModemView:
    assert view.status
    demodulator = view.status.demodulator.model_copy(update={"cn_db": cn_db})
    return _view(
        view.title, view.status.model_copy(update={"demodulator": demodulator}), view.config
    )


def _with_hub_stations(view: ModemView, *rows: UhpHubStation) -> ModemView:
    assert view.status
    return _view(
        view.title, view.status.model_copy(update={"hub_stations": list(rows)}), view.config
    )


def _with_profile(view: ModemView, **update: object) -> ModemView:
    assert view.config and view.config.active_profile
    profile = view.config.active_profile.model_copy(update=update)
    return _view(
        view.title, view.status, view.config.model_copy(update={"active_profile": profile})
    )


@pytest.fixture
def ready(group: dict[str, ModemView]) -> dict[str, ModemView]:
    """Всё в норме: C/N центра на станциях подставлен поверх снимка."""
    return {key: _with_cn(view) if key != HUB_KEY else view for key, view in group.items()}


def all_items(progress: PairProgress) -> dict[str, ProgressItem]:
    return {item.key: item for stage in progress.stages for item in stage.items}


def failed(progress: PairProgress) -> dict[str, str | None]:
    return {key: item.hint for key, item in all_items(progress).items() if not item.ok}


# --- чтение модемов ------------------------------------------------------------------------------


async def test_station_reads_only_its_tabs():
    """У станции нет вкладки TX: её раньше читали по умолчанию и получали заводскую ерунду."""
    requested: list[str] = []
    async with httpx.AsyncClient(transport=_modem("rm3_station1", requested)) as http:
        snapshot = await UhpClient("http://10.215.17.32", http).read_snapshot()
    assert snapshot.config is not None
    assert "/ct3?da=1" not in requested
    assert "/ss24" not in requested
    assert "/cl3?da=1" in requested
    profile = snapshot.config.active_profile
    assert profile is not None and profile.mode == "Star station"
    assert profile.tx is None and profile.tdma_rf is None
    assert profile.tlc_enabled is True and profile.tlc_max_level_db == 15
    assert profile.tlc_desired_cn_hub_db is None
    assert snapshot.status.unit.station_number == 1
    assert snapshot.status.hub_stations == []


async def test_hub_reads_tdma_tabs(group: dict[str, ModemView]):
    profile = group[HUB_KEY].profile
    assert profile is not None and profile.mode == "MF hub"
    assert (profile.tlc_max_level_db, profile.tlc_desired_cn_hub_db) == (10, 7.5)
    assert profile.tlc_desired_cn_stations_db == 13.0
    rf = profile.tdma_rf
    assert rf is not None and (rf.symbol_rate_ksps, rf.modcod) == (690, "QPSK 5/6")
    assert len(rf.channels) == 16
    assert [channel.number for channel in rf.channels if channel.enabled] == [1, 2]
    assert (rf.channels[1].rx_khz, rf.channels[1].tx_khz) == (11_356_222, 14_156_222)
    assert profile.tdma_protocol is not None
    assert profile.tdma_protocol.inroute_number == 1
    assert profile.tdma_protocol.do_not_check_stations is True
    assert profile.tdma_acm is not None and profile.tdma_acm.enabled
    assert profile.tdma_acm.active_modcods == ["QPSK 1/2", "QPSK 2/3", "QPSK 3/4", "QPSK 5/6"]


async def test_hub_sees_every_station_on_its_page(group: dict[str, ModemView]):
    status = group[HUB_KEY].status
    assert status is not None and status.unit.station_number is None
    up = [(row.number, row.cn_db) for row in status.hub_stations if row.is_up]
    assert up == [(1, 7.8), (2, 7.4), (3, 7.7)]
    # Станции без связи — прочерк в BdRX, не ноль.
    assert next(row for row in status.hub_stations if row.number == 4).cn_db is None


async def test_hub_without_stations_page_still_reads():
    """Страницы нет (404) — состояние читается, станции на центре просто неизвестны."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ss24":
            return httpx.Response(404)
        return _page("rm3_hub", request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        snapshot = await UhpClient("http://10.215.17.31", http).read_snapshot()
    assert snapshot.status.hub_stations == []


def test_new_pages_are_view_only():
    assert {"/cd3?da=1", "/cp3?da=1", "/cg3?da=1", "/cl3?da=1", "/ss24"} <= READ_ONLY_PATHS
    # Формы с заглавной буквой и действия не открываются никогда.
    assert not {"/cD3", "/cP3", "/cG3", "/cL3", "/z", "/hy1", "/hz1"} & READ_ONLY_PATHS


# --- роли ----------------------------------------------------------------------------------------


def test_group_is_hub_and_three_stations():
    assert [role.mode for role in ROLES] == [
        "MF hub",
        "Star station",
        "Star station",
        "Star station",
    ]
    assert RM3_LAB in LAB_CATALOG
    assert (RM3_LAB.key, RM3_LAB.team_size, RM3_LAB.topology) == ("rm3", 4, "star")
    assert RM3_LAB.title == "РМ № 3. Звезда"
    assert modems_in_group("star") == 4
    assert modems_in_group("p2mp") == 4
    assert modems_in_group("r448tn") == 2


class _Slot:
    def __init__(self, position: int, role: str | None) -> None:
        self.position, self.role = position, role


def test_roles_come_from_slots_or_from_order():
    stored = [ST3, HUB_KEY, ST1, ST2]
    assert [role.key for role in roles_of(stored)] == stored
    assert [role.key for role in roles_of([HUB_KEY, HUB_KEY, None, None])] == ROLE_KEYS
    slots = [_Slot(index + 1, key) for index, key in enumerate(stored)]
    assert slot_roles(slots, "star") == {1: ST3, 2: HUB_KEY, 3: ST1, 4: ST2}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("seats", "expected"),
    [
        ((1, 2, 2, 2), None),
        ((1, 1, 1, 1), "разные курсанты"),
        ((1, 2, 3, 2), "все три станции"),
        ((1, 2, 2, None), "два курсанта"),
        ((None, 2, 2, 2), "два курсанта"),
    ],
)
def test_seating(seats: tuple[int | None, ...], expected: str | None):
    error = seating_error(dict(zip(ROLE_KEYS, seats, strict=True)))
    assert error is None if expected is None else expected in (error or "")


# --- эталон и нормы C/N --------------------------------------------------------------------------


def test_stage_weights_sum_to_hundred():
    assert sum(weight for _, _, weight in STAGES) == 100
    assert dict((key, weight) for key, _, weight in STAGES)["online"] == 0


async def test_reference_with_cn_in_norm_is_complete(ready: dict[str, ModemView]):
    progress = evaluate_rm3(ready)
    assert [stage.key for stage in progress.stages] == [key for key, _, _ in STAGES]
    assert failed(progress) == {}
    assert progress.link_up
    assert progress.percent == 100
    assert progress.stage == "done"


async def test_reference_as_captured_fails_only_station_cn(group: dict[str, ModemView]):
    """Снимок как есть: станции видели центр 19,7 / 18,2 / 16,8 дБ — это выше нормы 10–16."""
    assert [
        view.status.demodulator.cn_db
        for key, view in group.items()
        if key != HUB_KEY and view.status
    ] == [19.7, 18.2, 16.8]
    progress = evaluate_rm3(group)
    assert set(failed(progress)) == {f"cn_{ST1}", f"cn_{ST2}", f"cn_{ST3}"}
    assert progress.percent == 97
    assert progress.stage == "level"
    assert progress.link_up


@pytest.mark.parametrize(
    ("cn", "ok"),
    [
        (CN_ON_STATION_MIN_DB - 0.1, False),
        (CN_ON_STATION_MIN_DB, True),
        (CN_ON_STATION_MAX_DB, True),
        (CN_ON_STATION_MAX_DB + 0.1, False),
    ],
)
async def test_station_cn_norm(ready: dict[str, ModemView], cn: float, ok: bool):
    progress = evaluate_rm3({**ready, ST2: _with_cn(ready[ST2], cn)})
    item = all_items(progress)[f"cn_{ST2}"]
    assert item.ok is ok
    assert progress.percent == (100 if ok else 99)
    if not ok:
        assert progress.stage == "level"
        assert "10–16" in (item.hint or "")
        assert "Desired C/N" in (item.hint or "") and "TLC" in (item.hint or "")


def _stations(*numbers: tuple[int, float | None], state: str = "UP") -> list[UhpHubStation]:
    return [UhpHubStation(number=number, state=state, cn_db=cn) for number, cn in numbers]


@pytest.mark.parametrize(
    ("cn", "ok"),
    [
        (CN_ON_HUB_MIN_DB - 0.1, False),
        (CN_ON_HUB_MIN_DB, True),
        (CN_ON_HUB_MAX_DB, True),
        (CN_ON_HUB_MAX_DB + 0.1, False),
    ],
)
async def test_hub_cn_norm(ready: dict[str, ModemView], cn: float, ok: bool):
    rows = _stations((1, 7.0), (2, cn), (3, 7.0))
    progress = evaluate_rm3({**ready, HUB_KEY: _with_hub_stations(ready[HUB_KEY], *rows)})
    item = all_items(progress)[f"cn_hub_{ST2}"]
    assert item.ok is ok
    if not ok:
        assert "6–10" in (item.hint or "")
        assert "Desired C/N" in (item.hint or "")
    assert set(failed(progress)) == (set() if ok else {f"cn_hub_{ST2}"})


async def test_hub_demodulator_is_not_a_station_reading(ready: dict[str, ModemView]):
    """Demodulator-1 центра принимает собственный прямой канал: нормы к нему не относятся."""
    assert failed(evaluate_rm3({**ready, HUB_KEY: _with_cn(ready[HUB_KEY], 3.0)})) == {}


async def test_station_is_matched_by_its_own_number(ready: dict[str, ModemView]):
    """Строки идут в другом порядке с другими значениями: важен номер, сообщённый станцией."""
    rows = _stations((3, 12.0), (1, 7.0), (2, 7.5))
    items = all_items(evaluate_rm3({**ready, HUB_KEY: _with_hub_stations(ready[HUB_KEY], *rows)}))
    assert items[f"cn_hub_{ST1}"].ok is True
    assert items[f"cn_hub_{ST2}"].ok is True
    assert items[f"cn_hub_{ST3}"].ok is False


@pytest.mark.parametrize(
    "rows",
    [
        [],  # страницы не было или станции нет в таблице
        _stations((1, 7.0), (3, 7.0)),  # строки станции № 2 нет
        _stations((1, 7.0), (2, None), (3, 7.0)),  # прочерк
    ],
)
async def test_missing_station_row_is_not_invented(
    ready: dict[str, ModemView], rows: list[UhpHubStation]
):
    progress = evaluate_rm3({**ready, HUB_KEY: _with_hub_stations(ready[HUB_KEY], *rows)})
    item = all_items(progress)[f"cn_hub_{ST2}"]
    assert item.ok is False
    assert "не принимает" in (item.hint or "")
    assert progress.percent < 100


async def test_station_without_number_or_down_row_is_not_passed(ready: dict[str, ModemView]):
    station = ready[ST1]
    assert station.status
    unit = station.status.unit.model_copy(update={"station_number": None})
    no_number = _view(
        station.title, station.status.model_copy(update={"unit": unit}), station.config
    )
    assert not all_items(evaluate_rm3({**ready, ST1: no_number}))[f"cn_hub_{ST1}"].ok
    rows = [*_stations((1, 7.0), state="OFF"), *_stations((2, 7.0), (3, 7.0))]
    down = _with_hub_stations(ready[HUB_KEY], *rows)
    assert not all_items(evaluate_rm3({**ready, HUB_KEY: down}))[f"cn_hub_{ST1}"].ok


async def test_cn_of_a_lost_carrier_asks_for_link_first(ready: dict[str, ModemView]):
    station = _with_cn(ready[ST3], None)
    hint = failed(evaluate_rm3({**ready, ST3: station}))[f"cn_{ST3}"] or ""
    assert "Сначала связь" in hint


# --- отдельные поломки ---------------------------------------------------------------------------


def _with_site(view: ModemView, line: str, **update: object) -> ModemView:
    assert view.config
    tract = getattr(view.config.site, line).model_copy(update=update)
    site = view.config.site.model_copy(update={line: tract})
    return _view(view.title, view.status, view.config.model_copy(update={"site": site}))


async def test_site_breakages(ready: dict[str, ModemView]):
    cases = [
        (_with_site(ready[ST1], "rx1", lo_khz=9_750_000), f"rx1_{ST1}", "9750000"),
        (_with_site(ready[ST1], "rx1", spectral_inversion=True), f"rx1_{ST1}", "SpInv"),
        (_with_site(ready[ST1], "rx1", ref_10mhz=True), f"rx1_{ST1}", "10MHz"),
        (_with_site(ready[ST1], "transmit", lo_khz=1), f"tract_tx_{ST1}", "12800000"),
    ]
    for view, key, text in cases:
        bad = failed(evaluate_rm3({**ready, ST1: view}))
        assert set(bad) == {key}
        assert text in (bad[key] or "")
    assert ready[ST2].config
    site = ready[ST2].config.site.model_copy(update={"carrier_search_bw_khz": 800})
    view = _view(
        ready[ST2].title, ready[ST2].status, ready[ST2].config.model_copy(update={"site": site})
    )
    assert set(failed(evaluate_rm3({**ready, ST2: view}))) == {f"search_{ST2}"}


async def test_power_and_service_addresses_are_not_checked(ready: dict[str, ModemView]):
    """Power на эталонах разное, служебных адресов на части модемов нет — на проверку не влияют."""
    powered = _with_site(ready[HUB_KEY], "rx1", power=True)
    assert powered.config
    routes = [r for r in powered.config.routes if not r.network.startswith(("10.", "192.168.222"))]
    view = _view(
        powered.title, powered.status, powered.config.model_copy(update={"routes": routes})
    )
    assert failed(evaluate_rm3({**ready, HUB_KEY: view})) == {}


async def test_profile_breakages(ready: dict[str, ModemView]):
    wrong = _with_profile(ready[ST1], mode="DAMA station")
    assert "Star station" in (failed(evaluate_rm3({**ready, ST1: wrong}))[f"running_{ST1}"] or "")
    invalid = _with_profile(ready[HUB_KEY], autorun=False)
    assert "Autorun" in (
        failed(evaluate_rm3({**ready, HUB_KEY: invalid}))[f"running_{HUB_KEY}"] or ""
    )


async def test_radio_breakages(ready: dict[str, ModemView]):
    profile = ready[ST3].profile
    assert profile is not None
    rx = profile.rx.model_copy(update={"frequency_khz": 11_351_000})
    bad = failed(evaluate_rm3({**ready, ST3: _with_profile(ready[ST3], rx=rx)}))
    assert set(bad) == {f"rx_{ST3}"} and "11350000" in (bad[f"rx_{ST3}"] or "")

    hub = ready[HUB_KEY].profile
    assert hub is not None and hub.tx is not None
    for update, text in (
        ({"modcod": "SF QPSK 1/2"}, "SF QPSK 1/4"),
        ({"pilots": True}, "Pilots"),
        ({"rolloff_percent": 5}, "Rolloff"),
        ({"symbol_rate_ksps": 1000}, "8300"),
    ):
        view = _with_profile(ready[HUB_KEY], tx=hub.tx.model_copy(update=update))
        bad = failed(evaluate_rm3({**ready, HUB_KEY: view}))
        assert set(bad) == {f"tx_{HUB_KEY}"} and text in (bad[f"tx_{HUB_KEY}"] or "")


async def test_tdma_breakages(ready: dict[str, ModemView]):
    hub = ready[HUB_KEY].profile
    assert hub is not None and hub.tdma_rf and hub.tdma_protocol and hub.tdma_acm
    channels = list(hub.tdma_rf.channels)
    off = [channels[0], channels[1].model_copy(update={"enabled": False}), *channels[2:]]
    extra = [*channels[:4], channels[4].model_copy(update={"enabled": True}), *channels[5:]]
    moved = [channels[0], channels[1].model_copy(update={"tx_khz": 14_156_000}), *channels[2:]]
    cases: list[tuple[dict[str, object], str, str]] = [
        (
            {"tdma_rf": hub.tdma_rf.model_copy(update={"symbol_rate_ksps": 1000})},
            f"tdma_rf_{HUB_KEY}",
            "690",
        ),
        (
            {"tdma_rf": hub.tdma_rf.model_copy(update={"channels": off})},
            f"tdma_ch2_{HUB_KEY}",
            "On",
        ),
        (
            {"tdma_rf": hub.tdma_rf.model_copy(update={"channels": moved})},
            f"tdma_ch2_{HUB_KEY}",
            "14156222",
        ),
        (
            {"tdma_rf": hub.tdma_rf.model_copy(update={"channels": extra})},
            f"tdma_off_{HUB_KEY}",
            "строках 5",
        ),
        (
            {"tdma_protocol": hub.tdma_protocol.model_copy(update={"frame_length": 32})},
            f"tdma_prot_{HUB_KEY}",
            "64",
        ),
        (
            {
                "tdma_protocol": hub.tdma_protocol.model_copy(
                    update={"do_not_check_stations": False}
                )
            },
            f"tdma_prot_{HUB_KEY}",
            "Do not check",
        ),
        (
            {"tdma_acm": hub.tdma_acm.model_copy(update={"enabled": False})},
            f"tdma_acm_{HUB_KEY}",
            "ACM enable",
        ),
        (
            {"tdma_acm": hub.tdma_acm.model_copy(update={"active_modcods": ["QPSK 1/2"]})},
            f"tdma_acm_{HUB_KEY}",
            "QPSK 5/6",
        ),
    ]
    for update, key, text in cases:
        bad = failed(evaluate_rm3({**ready, HUB_KEY: _with_profile(ready[HUB_KEY], **update)}))
        assert set(bad) == {key}, key
        assert text in (bad[key] or "")


async def test_hub_without_tdma_tabs_is_reported_not_crashed(ready: dict[str, ModemView]):
    view = _with_profile(ready[HUB_KEY], tdma_rf=None, tdma_protocol=None, tdma_acm=None)
    progress = evaluate_rm3({**ready, HUB_KEY: view})
    assert {key for key in failed(progress)} == {
        f"tdma_rf_{HUB_KEY}",
        f"tdma_ch1_{HUB_KEY}",
        f"tdma_ch2_{HUB_KEY}",
        f"tdma_off_{HUB_KEY}",
        f"tdma_prot_{HUB_KEY}",
        f"tdma_acm_{HUB_KEY}",
    }


async def test_tlc_and_transmitter_breakages(ready: dict[str, ModemView]):
    view = _with_profile(ready[ST1], tlc_enabled=False)
    assert "TLC enable" in (failed(evaluate_rm3({**ready, ST1: view}))[f"tlc_{ST1}"] or "")
    view = _with_profile(ready[ST1], tlc_max_level_db=20)
    assert "15" in (failed(evaluate_rm3({**ready, ST1: view}))[f"tlc_{ST1}"] or "")
    profile = ready[ST2].profile
    assert profile is not None and profile.modulator is not None
    off = profile.modulator.model_copy(update={"tx_on": False})
    bad = failed(evaluate_rm3({**ready, ST2: _with_profile(ready[ST2], modulator=off)}))
    assert "TX on" in (bad[f"txon_{ST2}"] or "")
    level = profile.modulator.model_copy(update={"tx_level_dbm": -30.0})
    bad = failed(evaluate_rm3({**ready, ST2: _with_profile(ready[ST2], modulator=level)}))
    assert "25" in (bad[f"txon_{ST2}"] or "") and "30" in (bad[f"txon_{ST2}"] or "")


async def test_desired_cn_is_checked_by_norm_not_by_exact_value(ready: dict[str, ModemView]):
    """Курсант приводит C/N к норме полями Desired C/N: подстройка внутри нормы не ошибка."""
    view = _with_profile(ready[HUB_KEY], tlc_desired_cn_hub_db=9.0, tlc_desired_cn_stations_db=11.0)
    assert failed(evaluate_rm3({**ready, HUB_KEY: view})) == {}
    view = _with_profile(ready[HUB_KEY], tlc_desired_cn_hub_db=12.0)
    assert "local hub" in (failed(evaluate_rm3({**ready, HUB_KEY: view}))[f"tlc_{HUB_KEY}"] or "")
    view = _with_profile(ready[HUB_KEY], tlc_desired_cn_stations_db=18.0)
    assert "stations side" in (
        failed(evaluate_rm3({**ready, HUB_KEY: view}))[f"tlc_{HUB_KEY}"] or ""
    )


async def test_link_breakages(ready: dict[str, ModemView]):
    station = ready[ST2]
    assert station.status
    unit = station.status.unit.model_copy(update={"state": "No RX"})
    view = _view(station.title, station.status.model_copy(update={"unit": unit}), station.config)
    progress = evaluate_rm3({**ready, ST2: view})
    assert set(failed(progress)) == {f"operation_{ST2}"}
    assert not progress.link_up
    # Профиль при этом запущен: режим уже Star station.
    assert all_items(progress)[f"running_{ST2}"].ok

    modulator = station.status.modulator.model_copy(update={"is_up": False})
    view = _view(
        station.title, station.status.model_copy(update={"modulator": modulator}), station.config
    )
    assert set(failed(evaluate_rm3({**ready, ST2: view}))) == {f"mod_{ST2}"}


async def test_routing_breakages(ready: dict[str, ModemView]):
    hub = ready[HUB_KEY]
    assert hub.config
    routes = [
        route.model_copy(update={"svlan": 9}) if route.network.startswith("192.168.3.0") else route
        for route in hub.config.routes
        if route.network != "Svlan-33"
    ]
    view = _view(hub.title, hub.status, hub.config.model_copy(update={"routes": routes}))
    bad = failed(evaluate_rm3({**ready, HUB_KEY: view}))
    assert set(bad) == {f"txmap2_{HUB_KEY}", f"svlanrx33_{HUB_KEY}"}
    assert "SVLAN 1" in (bad[f"txmap2_{HUB_KEY}"] or "")


async def test_silent_modem_blocks_completion(ready: dict[str, ModemView]):
    silent = ModemView(title="Станция 3", online=False, status=None, config=None)
    progress = evaluate_rm3({**ready, ST3: silent})
    items = all_items(progress)
    assert items[f"online_{ST3}"].ok is False
    for key in (f"running_{ST3}", f"rx1_{ST3}", f"ip_{ST3}", f"cn_{ST3}", f"cn_hub_{ST3}"):
        assert items[key].ok is None
        assert "не отвечает" in (items[key].hint or "")
    assert progress.percent < 100


async def test_personal_percent_follows_owners(ready: dict[str, ModemView]):
    """Вкладки TDMA — работа центра; C/N зависит от TLC центра и приёмника станции."""
    hub = ready[HUB_KEY].profile
    assert hub is not None and hub.tdma_protocol
    protocol = hub.tdma_protocol.model_copy(update={"frame_length": 32})
    progress = evaluate_rm3(
        {**ready, HUB_KEY: _with_profile(ready[HUB_KEY], tdma_protocol=protocol)}
    )
    assert member_percent(progress, {HUB_KEY}) < 100
    assert member_percent(progress, {ST1, ST2, ST3}) == 100

    progress = evaluate_rm3({**ready, ST1: _with_cn(ready[ST1], 18.0)})
    items = all_items(progress)
    assert items[f"cn_{ST1}"].owners == [HUB_KEY, ST1]
    assert items[f"cn_hub_{ST1}"].owners == [HUB_KEY, ST1]
    assert items[f"rx_{ST1}"].owners == [ST1]
    assert member_percent(progress, {HUB_KEY}) < 100
    assert member_percent(progress, {ST1, ST2, ST3}) < 100


# --- задание курсанта ----------------------------------------------------------------------------


def _task_modems(*yours: str) -> list[TaskModem]:
    return [
        TaskModem(
            f"Стол {index}", key, is_yours=key in yours, serial_number=None, address=ADDRESSES[key]
        )
        for index, key in enumerate(ROLE_KEYS, start=1)
    ]


def _task_text(
    yours: str, frequency_plan: int | None = None, assignment: Rm3Assignment | None = None
) -> str:
    task = build_task("star", 1, _task_modems(yours), Link(), frequency_plan, assignment)
    assert task is not None
    (section,) = task.sections
    params = "\n".join(f"{param.name}: {param.value}" for param in section.params)
    return "\n".join([section.title, params, *section.steps])


def test_hub_task_has_every_value():
    text = _task_text(HUB_KEY)
    assert "MF hub" in text
    for value in (
        "LO (kHz) 10000000",
        "LO (kHz) 12800000",
        "SCPC mode: впишите 1800",
        "Frequency (kHz): впишите 11350000",
        "Frequency (kHz): впишите 14150000",
        "SymRate (kSps): впишите 8300",
        "MODCOD: выберите SF QPSK 1/4.",
        "Max TLC TX level (-dBm): впишите 10",
        "Строка 1: On отмечено, RX frq 11355394, TX frq 14155394.",
        "Строка 2: On отмечено, RX frq 11356222, TX frq 14156222.",
        "Строки с 3 по 16",
        "Frame length (slots): впишите 64",
        "Do not check for stations",
        "ACM enable",
        "Ссылка «Add IPv4 address»: 192.168.1.1",
        "сеть 192.168.2.0, маска 24, SVLAN 1",
        "сеть 192.168.33.0, маска 24, SVLAN 1",
        "Ссылка «Add SVLAN RX»: SVLAN 3",
        "Адрес 10.215.17.31 в таблице не удаляйте",
        "IP 192.168.1.2, маска 255.255.255.0, шлюз 192.168.1.1",
        "ping 192.168.2.2, ping 192.168.3.2, ping 192.168.33.2",
    ):
        assert value in text, value
    assert "управляющий адрес" not in text.lower()
    # Нормы C/N показаны обеим сторонам.
    assert "6–10 дБ" in text and "10–16 дБ" in text


@pytest.mark.parametrize(("key", "number"), [(ST1, 1), (ST2, 2), (ST3, 3)])
def test_station_task_has_its_own_values(key: str, number: int):
    text = _task_text(key)
    subnet = PLAN_SUBNETS[0][number]
    assert f"Star Station № {number}" in text and "Star station" in text
    for value in (
        "Frequency (kHz): впишите 11350000",
        "Max TLC TX level (-dBm): впишите 15",
        "в первом окошке 25",
        f"Ссылка «Add IPv4 address»: 192.168.{subnet}.1",
        f"сеть 192.168.1.0, маска 24, SVLAN {subnet}",
        "Ссылка «Add SVLAN RX»: SVLAN 1",
        f"IP 192.168.{subnet}.2, маска 255.255.255.0, шлюз 192.168.{subnet}.1",
        "ping 192.168.1.2",
        f"Адрес {ADDRESSES[key]} в таблице не удаляйте",
        "Сначала центр",
        "Do not check for stations",
    ):
        assert value in text, value
    assert "6–10 дБ" in text and "10–16 дБ" in text
    assert "Frame length" not in text and "14150000" not in text


def test_values_come_from_one_plan():
    values = role_values(STATIONS[2], REFERENCE_PLAN)
    assert (values.ip_address, values.svlan_rx) == ("192.168.33.1", (1,))
    assert values.tx_maps == (("192.168.1.0", 33),)
    assert role_values(HUB, REFERENCE_PLAN).svlan_rx == (2, 3, 33)


# --- пул планов ----------------------------------------------------------------------------------
# Непересечение с РМ № 1 и № 2 на общей шине ПЧ и общие сети — в test_lab_plans_bus.py.

# Значения планов числами, а не формулой: план нельзя сдвинуть случайно. TX каждой несущей — RX
# + 2 800 000 кГц (TX LO − RX LO). (план, RX прямого канала, RX каналов TDMA 1 и 2, сети/SVLAN)
PLAN_VALUES = [
    (1, 11_350_000, (11_355_394, 11_356_222), (1, 2, 3, 33)),
    (2, 11_305_000, (11_310_394, 11_311_222), (40, 41, 42, 43)),
    (3, 11_290_000, (11_295_394, 11_296_222), (50, 51, 52, 53)),
    (4, 11_275_000, (11_280_394, 11_281_222), (60, 61, 62, 63)),
    (5, 11_260_000, (11_265_394, 11_266_222), (70, 71, 72, 73)),
    (6, 11_245_000, (11_250_394, 11_251_222), (80, 81, 82, 83)),
]
# Занятый группой участок ПЧ, кГц: низ полосы прямого канала и верх полосы канала TDMA 2.
PLAN_IF_SPANS = {
    1: (1_345_020, 1_356_636),
    2: (1_300_020, 1_311_636),
    3: (1_285_020, 1_296_636),
    4: (1_270_020, 1_281_636),
    5: (1_255_020, 1_266_636),
    6: (1_240_020, 1_251_636),
}
PLAN_NUMBERS = list(PLAN_IF_SPANS)


def _plan_span(number: int) -> tuple[int, int]:
    bands = if_bands(assigned_plan(pool_assignment(number)))
    return min(low for low, _ in bands), max(high for _, high in bands)


def test_six_plans_and_default_goes_round_them():
    assert FREQUENCY_PLANS == 6
    assert [default_frequency_plan(n) for n in range(1, 14)] == [*PLAN_NUMBERS, *PLAN_NUMBERS, 1]


@pytest.mark.parametrize(("number", "forward_rx", "tdma_rx", "subnets"), PLAN_VALUES)
def test_plan_values(
    number: int, forward_rx: int, tdma_rx: tuple[int, int], subnets: tuple[int, int, int, int]
):
    plan = pool_assignment(number)
    # Значения из пула проходят ту же проверку, что и правки преподавателя.
    assert Rm3Assignment.model_validate(plan.model_dump()) == plan
    carriers = (plan.forward, plan.tdma1, plan.tdma2)
    assert tuple(carrier.rx_khz for carrier in carriers) == (forward_rx, *tdma_rx)
    for carrier in carriers:
        # Передача и приём несущей на ПЧ сходятся: Ku-тракты без SpInv.
        assert (
            carrier.tx_khz == carrier.rx_khz + 2_800_000 == carrier.rx_khz + TX_LO_KHZ - RX_LO_KHZ
        )
    nodes = (plan.hub, plan.station1, plan.station2, plan.station3)
    for node, net in zip(nodes, subnets, strict=True):
        # Правило плана № 1: модем 192.168.N.1, SVLAN N, ПК 192.168.N.2.
        assert (node.ip_address, node.svlan, node.pc_address) == (
            f"192.168.{net}.1",
            net,
            f"192.168.{net}.2",
        )


@pytest.mark.parametrize("number", PLAN_NUMBERS)
def test_plan_occupies_its_if_span_inside_the_modem_range(number: int):
    assert _plan_span(number) == PLAN_IF_SPANS[number]
    bands = if_bands(assigned_plan(pool_assignment(number)))
    assert all(IF_MIN_KHZ <= low and high <= IF_MAX_KHZ for low, high in bands)


def test_plan_one_is_the_reference_workplace():
    assert assigned_plan(pool_assignment(1)) == REFERENCE_PLAN
    assert group_assignment(None, None) == pool_assignment(1)


def test_groups_of_plans_keep_a_search_band_apart():
    spans = sorted(_plan_span(number) for number in PLAN_NUMBERS)
    gaps = [high_low - low_high for (_, low_high), (high_low, _) in pairwise(spans)]
    assert min(gaps) >= REFERENCE_PLAN.search_bw_khz
    assert gaps == [3_384, 3_384, 3_384, 3_384, 33_384]


def _edited() -> Rm3Assignment:
    """Преподаватель сдвинул прямой канал, сменил сеть и SVLAN станции № 2."""
    data = pool_assignment(1).model_dump()
    data["forward"].update(rx_khz=11_340_000, tx_khz=14_140_000)
    data["tdma2"].update(rx_khz=11_357_000, tx_khz=14_157_000)
    data["station2"].update(ip_address="192.168.44.1", svlan=44, pc_address="192.168.44.7")
    return Rm3Assignment.model_validate(data)


async def test_checks_follow_values_set_by_the_teacher(ready: dict[str, ModemView]):
    bad = failed(evaluate_rm3(ready, assigned_plan(_edited())))
    assert "11340000" in (bad[f"rx_{ST1}"] or "")
    assert "14140000" in (bad[f"tx_{HUB_KEY}"] or "")
    assert "11357000" in (bad[f"tdma_ch2_{HUB_KEY}"] or "")
    assert "192.168.44.1" in (bad[f"ip_{ST2}"] or "")
    assert "192.168.44.0" in (bad[f"txmap2_{HUB_KEY}"] or "")
    assert f"svlanrx44_{HUB_KEY}" in bad
    # Что не менялось, остаётся верным.
    assert f"tdma_ch1_{HUB_KEY}" not in bad and f"ip_{ST1}" not in bad
    # Эталон по своим значениям проходит: проверка смотрит только на задание.
    assert failed(evaluate_rm3(ready, assigned_plan(group_assignment(1, None)))) == {}


def test_task_follows_plan_and_values_set_by_the_teacher():
    text = _task_text(ST2, 2)
    assert "Frequency (kHz): впишите 11305000" in text
    assert "Ссылка «Add IPv4 address»: 192.168.42.1" in text
    assert "сеть 192.168.40.0, маска 24, SVLAN 42" in text
    hub = _task_text(HUB_KEY, 6)
    assert "Строка 2: On отмечено, RX frq 11251222, TX frq 14051222." in hub
    assert "ping 192.168.81.2, ping 192.168.82.2, ping 192.168.83.2" in hub

    edited = _task_text(ST2, 1, _edited())
    assert "IP 192.168.44.7, маска 255.255.255.0, шлюз 192.168.44.1" in edited
    assert "Frequency (kHz): впишите 11340000" in edited
    assert "192.168.3.1" not in edited


@pytest.mark.parametrize(
    ("part", "patch", "message"),
    [
        ("station1", {"ip_address": "192.168.1.7", "pc_address": "192.168.1.8"}, "разные сети"),
        ("station3", {"svlan": 2}, "разные SVLAN"),
        ("station2", {"pc_address": "192.168.9.2"}, "не в сети модема"),
        ("station2", {"pc_address": "192.168.3.1"}, "один адрес"),
        ("hub", {"ip_address": "192.168.1.0"}, "адрес сети"),
        ("hub", {"ip_address": "999.1.1.1"}, "Неверный IP"),
        ("hub", {"svlan": 4095}, "4094"),
        ("tdma2", {"rx_khz": 11_355_394, "tx_khz": 14_155_394}, "TDMA 1 и 2"),
        ("forward", {"tx_khz": 13_700_000}, "вне диапазона модема"),
        ("forward", {"rx_khz": 10_900_000}, "вне диапазона модема"),
    ],
)
def test_bad_assignment_is_rejected(part: str, patch: dict, message: str):
    data = pool_assignment(1).model_dump()
    data[part].update(patch)
    with pytest.raises(ValidationError, match=message):
        Rm3Assignment.model_validate(data)


def test_task_of_a_wrong_size_group_is_none():
    assert build_task("star", 1, _task_modems(HUB_KEY)[:2], Link()) is None


# --- каталог, запуск и компьютеры -----------------------------------------------------------------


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
            "/api/labs/modems", json={"title": f"Стол {index + 1}", "address": modem.management_ip}
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def _body(
    group_id: int,
    modem_ids: list[int],
    students: list[dict],
    seats: tuple[int | None, ...] = (0, 1, 1, 1),
) -> dict:
    return {
        "lab_key": "rm3",
        "group_id": group_id,
        "allow_without_admission": True,
        "modem_pairs": [
            {
                "modems": [
                    {
                        "modem_id": modem_id,
                        "student_id": None if seat is None else students[seat]["id"],
                        "role": key,
                    }
                    for modem_id, seat, key in zip(modem_ids, seats, ROLE_KEYS, strict=True)
                ]
            }
        ],
    }


async def _launched(
    app: FastAPI, teacher_client: AsyncClient, air: Air
) -> tuple[dict, list[dict], list[int]]:
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    response = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text
    return response.json(), students, modem_ids


def _device(device_id: str, name: str | None = None) -> dict[str, str]:
    headers = {"X-Heimdall-Device-Id": device_id}
    if name:
        # Как приложение: имя компьютера бывает кириллицей, а заголовки только ASCII.
        headers["X-Heimdall-Device-Name"] = quote(name, safe="%-")
    return headers


async def _command(client: AsyncClient, headers: dict, device: dict | None = None) -> dict:
    response = await client.get("/api/student/labs/command", headers={**headers, **(device or {})})
    assert response.status_code == 200, response.text
    return response.json()


async def _seat(client: AsyncClient, headers: dict, device: dict, position: int) -> httpx.Response:
    return await client.post(
        "/api/student/labs/seat", json={"position": position}, headers={**headers, **device}
    )


def _titles(command: dict) -> list[str]:
    return [section["title"] for section in command["task"]["sections"]]


async def test_catalog_offers_roles_and_plans(teacher_client: AsyncClient, air: Air):
    catalog = {
        entry["key"]: entry for entry in (await teacher_client.get("/api/labs/catalog")).json()
    }
    rm3 = catalog["rm3"]
    assert rm3["modem_roles"] == ROLE_KEYS
    assert rm3["team_size"] == 4 and rm3["topology"] == "star"
    assert rm3["frequency_plans"] == [] and rm3["rm2_plans"] == []
    assert [plan["number"] for plan in rm3["rm3_plans"]] == PLAN_NUMBERS
    assert rm3["rm3_plans"][0]["forward"] == {"rx_khz": 11_350_000, "tx_khz": 14_150_000}
    assert rm3["rm3_plans"][0]["station3"]["ip_address"] == "192.168.33.1"
    assert rm3["rm3_plans"][5]["tdma2"]["tx_khz"] == 14_051_222
    assert rm3["rm3_plans"][5]["hub"]["svlan"] == 80
    # У РМ № 2 всё как было, планов РМ № 3 у других занятий нет.
    assert [plan["number"] for plan in catalog["rm2"]["rm2_plans"]] == [1, 2, 3, 4, 5, 6]
    assert catalog["rm2"]["rm3_plans"] == [] and catalog["r448tn-c-band"]["rm3_plans"] == []


async def test_launch_shows_group_and_seating_rejected(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=3)
    modem_ids = await _register(teacher_client, air)
    for seats, text in (
        ((0, 0, 0, 0), "разные курсанты"),
        ((0, 1, 2, 1), "все три станции"),
        ((0, 1, 1, None), "два курсанта"),
    ):
        response = await teacher_client.post(
            "/api/labs/launches", json=_body(group_id, modem_ids, students, seats)
        )
        assert response.status_code == 400, seats
        assert text in response.json()["detail"]
    # Роли другого занятия не подходят.
    body = _body(group_id, modem_ids, students)
    body["modem_pairs"][0]["modems"][0]["role"] = "rm2_hub"
    response = await teacher_client.post("/api/labs/launches", json=body)
    assert response.status_code == 400 and "РМ № 3" in response.json()["detail"]

    response = await teacher_client.post(
        "/api/labs/launches", json=_body(group_id, modem_ids, students)
    )
    assert response.status_code == 201, response.text
    (pair,) = response.json()["pairs"]
    assert [modem["role"] for modem in pair["modems"]] == ROLE_KEYS
    # План по номеру группы, значения подставлены из пула.
    assert pair["frequency_plan"] == 1 and pair["plan_edited"] is False
    assert pair["rm3_assignment"] == pool_assignment(1).model_dump()
    assert pair["rm2_assignment"] is None and pair["assignment"] is None
    assert [stage["key"] for stage in pair["progress"]["stages"]] == [k for k, _, _ in STAGES]
    assert all(modem["device_name"] is None for modem in pair["modems"])
    assert len(pair["members"]) == 2


async def test_last_plan_launches_and_the_next_is_refused(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    body = _body(group_id, modem_ids, students)

    body["modem_pairs"][0]["frequency_plan"] = FREQUENCY_PLANS + 1
    too_big = await teacher_client.post("/api/labs/launches", json=body)
    assert too_big.status_code == 400
    assert "План РМ № 3 — от 1 до 6" in too_big.json()["detail"]
    body["modem_pairs"][0]["frequency_plan"] = 6
    response = await teacher_client.post("/api/labs/launches", json=body)
    assert response.status_code == 201, response.text
    (pair,) = response.json()["pairs"]
    assert pair["frequency_plan"] == 6
    assert pair["rm3_assignment"] == pool_assignment(6).model_dump()
    assert pair["plan_edited"] is False


async def test_teacher_sets_plan_and_values_of_a_group(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    body = _body(group_id, modem_ids, students)

    bad = pool_assignment(1).model_dump()
    bad["station3"]["svlan"] = bad["station1"]["svlan"]
    body["modem_pairs"][0]["rm3_assignment"] = bad
    rejected = await teacher_client.post("/api/labs/launches", json=body)
    assert rejected.status_code == 422

    edited = _edited().model_dump()
    body["modem_pairs"][0].update(frequency_plan=2, rm3_assignment=edited)
    response = await teacher_client.post("/api/labs/launches", json=body)
    assert response.status_code == 201, response.text
    launch_id = response.json()["id"]
    (pair,) = response.json()["pairs"]
    assert pair["frequency_plan"] == 2
    assert pair["rm3_assignment"] == edited
    assert pair["plan_edited"] is True
    routing = next(s for s in pair["progress"]["stages"] if s["key"] == "routing")
    assert any("192.168.44.1" in item["title"] for item in routing["items"])

    # Значения сохраняются и видны курсанту, «как в прошлый раз» их помнит.
    fetched = await teacher_client.get(f"/api/labs/launches/{launch_id}")
    assert fetched.json()["pairs"][0]["rm3_assignment"] == edited
    layout = (
        await teacher_client.get(
            "/api/labs/modem-layout", params={"group_id": group_id, "lab_key": "rm3"}
        )
    ).json()
    assert layout["pairs"][0]["frequency_plan"] == 2
    assert layout["pairs"][0]["rm3_assignment"] == edited
    assert layout["pairs"][0]["rm2_assignment"] is None
    headers = await _student_headers(client, students[1])
    command = await _command(client, headers)
    station2 = next(s for s in command["task"]["sections"] if "Star Station № 2" in s["title"])
    values = {p["name"]: p["value"] for p in station2["params"]}
    assert values["IP address модема"] == "192.168.44.1 /24"
    assert values["TX map"] == "192.168.1.0 /24 → SVLAN 44"
    assert values["ПК"] == "192.168.44.7 /24, шлюз 192.168.44.1"


async def test_computer_gets_first_free_station_and_keeps_it(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    launch, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])

    first = await _command(client, headers, _device("pc-a", "КЛАСС-1"))
    assert first["computer"]["pc_number"] == 1
    assert first["computer"]["modem_title"] == "Стол 2"
    assert first["computer"]["web_url"] == first["modems"][1]["web_url"]
    assert first["computer"]["message"] is None
    assert _titles(first) == ["Модем «Стол 2» — Star Station № 1, режим Star station"]
    # Задания других компьютеров нет, но место сменить можно.
    text = str(first["task"]["sections"])
    assert "192.168.2.1" in text and "192.168.3.1" not in text
    seats = first["computer"]["seats"]
    assert [seat["pc_number"] for seat in seats] == [1, 2, 3]
    assert [seat["is_current"] for seat in seats] == [True, False, False]

    again = await _command(client, headers, _device("pc-a", "КЛАСС-1"))
    assert again["computer"]["pc_number"] == 1
    assert _titles(again) == _titles(first)

    second = await _command(client, headers, _device("pc-b", "КЛАСС-2"))
    third = await _command(client, headers, _device("pc-c"))
    assert (second["computer"]["pc_number"], third["computer"]["pc_number"]) == (2, 3)
    assert _titles(third) == ["Модем «Стол 4» — Star Station № 3, режим Star station"]

    # Преподаватель видит компьютер у каждой станции; идентификатор наружу не уходит.
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert [modem["device_name"] for modem in pair["modems"]] == [None, "КЛАСС-1", "КЛАСС-2", None]
    assert "pc-a" not in str(pair) and "pc-a" not in str(first)


async def test_cyrillic_computer_name_arrives_percent_encoded(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    launch, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])
    await _command(client, headers, _device("pc-a", "%D0%9A%D0%9B%D0%90%D0%A1%D0%A1-1"))
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert pair["modems"][1]["device_name"] == "КЛАСС-1"


async def test_changing_seat_swaps_computers(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    _, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])
    first = await _command(client, headers, _device("pc-a", "A"))
    await _command(client, headers, _device("pc-b", "B"))
    position_of = {seat["pc_number"]: seat["position"] for seat in first["computer"]["seats"]}

    swapped = await _seat(client, headers, _device("pc-a", "A"), position_of[2])
    assert swapped.status_code == 200, swapped.text
    assert swapped.json()["computer"]["pc_number"] == 2
    assert _titles(swapped.json()) == ["Модем «Стол 3» — Star Station № 2, режим Star station"]
    other = await _command(client, headers, _device("pc-b", "B"))
    assert other["computer"]["pc_number"] == 1
    # Повторный выбор того же места ничего не ломает.
    same = await _seat(client, headers, _device("pc-a", "A"), position_of[2])
    assert same.json()["computer"]["pc_number"] == 2

    # Свободное место: прежнее остаётся свободным, его получит новый компьютер.
    moved = await _seat(client, headers, _device("pc-a", "A"), position_of[3])
    assert moved.json()["computer"]["pc_number"] == 3
    fresh = await _command(client, headers, _device("pc-c"))
    assert fresh["computer"]["pc_number"] == 2


async def test_extra_computer_is_told_and_can_pick_a_seat(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    _, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])
    first = await _command(client, headers, _device("pc-a", "A"))
    await _command(client, headers, _device("pc-b", "B"))
    await _command(client, headers, _device("pc-c", "C"))

    extra = await _command(client, headers, _device("pc-d", "D"))
    assert extra["computer"]["pc_number"] is None
    assert "больше, чем станций" in extra["computer"]["message"]
    assert extra["task"]["sections"] == []
    assert [seat["device_name"] for seat in extra["computer"]["seats"]] == ["A", "B", "C"]

    picked = await _seat(
        client, headers, _device("pc-d", "D"), first["computer"]["seats"][0]["position"]
    )
    assert picked.json()["computer"]["pc_number"] == 1
    # Вытесненный компьютер не застрял: видит сообщение и сам выбирает другое место.
    displaced = await _command(client, headers, _device("pc-a", "A"))
    assert displaced["computer"]["pc_number"] is None
    assert displaced["computer"]["seats"]


async def test_old_app_without_device_id_sees_all_stations(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    launch, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])
    command = await _command(client, headers)
    assert command["computer"] is None
    assert _titles(command) == [
        "Модем «Стол 2» — Star Station № 1, режим Star station",
        "Модем «Стол 3» — Star Station № 2, режим Star station",
        "Модем «Стол 4» — Star Station № 3, режим Star station",
    ]
    assert [modem["is_yours"] for modem in command["modems"]] == [False, True, True, True]
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert all(modem["device_name"] is None for modem in pair["modems"])
    # Без заголовка нечего выбирать.
    response = await client.post("/api/student/labs/seat", json={"position": 2}, headers=headers)
    assert response.status_code == 400


async def test_hub_student_is_not_affected_by_computers(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    launch, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[0])
    command = await _command(client, headers, _device("pc-hub", "ЦЕНТР"))
    assert command["computer"] is None
    assert _titles(command) == ["Модем «Стол 1» — HUB, режим MF hub"]
    response = await _seat(client, headers, _device("pc-hub"), 1)
    assert response.status_code == 409
    pair = (await teacher_client.get(f"/api/labs/launches/{launch['id']}")).json()["pairs"][0]
    assert pair["modems"][0]["device_name"] is None


async def test_seat_outside_own_stations_is_rejected(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    _, students, _ = await _launched(app, teacher_client, air)
    headers = await _student_headers(client, students[1])
    # Первое место в группе — центр другого курсанта.
    assert (await _seat(client, headers, _device("pc-a"), 1)).status_code == 400
    assert (await _seat(client, headers, _device("pc-a"), 99)).status_code == 400


async def test_seat_is_only_for_rm3(
    app: FastAPI, client: AsyncClient, teacher_client: AsyncClient, air: Air
):
    group_id, students = await _make_group(app, student_count=2)
    modem_ids = await _register(teacher_client, air)
    response = await teacher_client.post(
        "/api/labs/launches",
        json={
            "lab_key": "rm2",
            "group_id": group_id,
            "allow_without_admission": True,
            "modem_pairs": [
                {
                    "modems": [
                        {
                            "modem_id": modem_ids[0],
                            "student_id": students[0]["id"],
                            "role": "rm2_hub",
                        },
                        {
                            "modem_id": modem_ids[1],
                            "student_id": students[0]["id"],
                            "role": "rm2_inroute",
                        },
                        {
                            "modem_id": modem_ids[2],
                            "student_id": students[1]["id"],
                            "role": "rm2_station1",
                        },
                        {
                            "modem_id": modem_ids[3],
                            "student_id": students[1]["id"],
                            "role": "rm2_station2",
                        },
                    ]
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    headers = await _student_headers(client, students[1])
    # На РМ № 2 компьютер ни на что не влияет: оба раздела, как раньше.
    command = await _command(client, headers, _device("pc-a"))
    assert command["computer"] is None
    assert len(command["task"]["sections"]) == 2
    assert (await _seat(client, headers, _device("pc-a"), 3)).status_code == 409


async def test_layout_of_rm2_is_not_offered_for_rm3(
    app: FastAPI, teacher_client: AsyncClient, air: Air
):
    launch, _, _ = await _launched(app, teacher_client, air)
    group_id = launch["group_id"]

    async def layout(lab_key: str) -> dict:
        return (
            await teacher_client.get(
                "/api/labs/modem-layout", params={"group_id": group_id, "lab_key": lab_key}
            )
        ).json()

    own = await layout("rm3")
    assert own["source_launch_id"] == launch["id"]
    assert [slot["role"] for slot in own["pairs"][0]["modems"]] == ROLE_KEYS
    assert (await layout("rm2"))["source_launch_id"] is None


# --- опрос настоящего сервера по снимкам ----------------------------------------------------------


class _Classroom(httpx.AsyncBaseTransport):
    """Модемы аудитории: страницы со снимков эталона, по адресу из справочника."""

    def __init__(self) -> None:
        self.folders = {address: SNAPSHOTS[key] for key, address in ADDRESSES.items()}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        folder = self.folders.get(request.url.host)
        if folder is None:
            raise httpx.ConnectError("Нет маршрута до узла", request=request)
        return _page(folder, request)


async def test_poller_reads_reference_and_counts_stages(app: FastAPI, teacher_client: AsyncClient):
    poller: ModemPoller = app.state.modem_poller
    poller.transport = _Classroom()
    try:
        group_id, students = await _make_group(app, student_count=2)
        ids = []
        for index, key in enumerate(ROLE_KEYS, start=1):
            response = await teacher_client.post(
                "/api/labs/modems", json={"title": f"Стол {index}", "address": ADDRESSES[key]}
            )
            assert response.status_code == 201, response.text
            ids.append(response.json()["id"])
        await poller.poll_due()
        response = await teacher_client.post(
            "/api/labs/launches", json=_body(group_id, ids, students)
        )
        assert response.status_code == 201, response.text
        (pair,) = response.json()["pairs"]
        progress = PairProgress.model_validate(pair["progress"])
        # Снимок как есть: только C/N центра на станциях выше нормы.
        assert set(failed(progress)) == {f"cn_{ST1}", f"cn_{ST2}", f"cn_{ST3}"}
        assert pair["progress_percent"] == 97
        assert progress.link_up
        hub_status = pair["modems"][0]["status"]
        assert [row["cn_db"] for row in hub_status["hub_stations"][:3]] == [7.8, 7.4, 7.7]
    finally:
        poller.transport = None
