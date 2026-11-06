"""Варианты веб-интерфейса модемов (uhp/variants.py) и прошивка 3.0.28 «UHP ACM S2 SCPC/Hub SW3».

Модемы РМ № 1 (fixtures/uhp_sw3_0_28_a — SN 21623985, _b — SN 20621012) сняты ненастроенными:
частоты, LO и маршруты у них заводские. «Настроенная пара» — те же страницы, в которых поля
форм выставлены по заданию Р-448ТН (как их выставил бы студент), а состояние демодулятора и
маршруты подставлены в снимок.
"""

import re
from pathlib import Path

import httpx
import pytest

from heimdall_server.services.modem_checks import ModemView, PairProgress, ProgressItem
from heimdall_server.services.r448tn_progress import STATIONS, evaluate_r448tn
from heimdall_server.uhp import parser
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.models import UhpRoute, UhpSnapshot
from heimdall_server.uhp.pages import READ_ONLY_PATHS
from heimdall_server.uhp.variants import (
    DEFAULT_VARIANT,
    UHP_20X,
    UHP_SW3_0,
    detect_variant,
    modcod_setting,
    normalize_s2_modcod,
)

FIXTURES = Path(__file__).parent / "fixtures"
SW3 = {"uhp_sw3_0_28_a": "21623985", "uhp_sw3_0_28_b": "20621012"}


@pytest.fixture(autouse=True)
def _clean_state():
    # Базе здесь делать нечего: перекрываем общую фикстуру из conftest.
    yield


def html(folder: str, name: str) -> str:
    return (FIXTURES / folder / f"{name}.html").read_text("utf-8")


def modem(folder: str, patches: dict[str, dict[str, str]] | None = None) -> httpx.MockTransport:
    """Модем из папки фикстур; `patches` — страница → {поле формы: значение} (см. `set_field`)."""
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode()
        requested.append(path)
        name = path.lstrip("/").replace("?da=", "_")
        file = FIXTURES / folder / f"{name}.html"
        if not file.is_file():
            return httpx.Response(404, text="Not found")
        text = file.read_text("utf-8")
        for field, value in (patches or {}).get(name, {}).items():
            text = set_field(text, field, value)
        return httpx.Response(200, text=text)

    transport = httpx.MockTransport(handler)
    transport.requested = requested  # type: ignore[attr-defined]
    return transport


def set_field(page: str, name: str, value: str) -> str:
    """Выставить поле формы, как это сделал бы студент: текст — значение, флажок — "on"/"off",
    список — подпись варианта."""
    checkbox = re.compile(rf"(<INPUT name={name} type=checkbox value=1 )\s*(checked)?>")
    if checkbox.search(page):
        return checkbox.sub(rf"\1{'checked' if value == 'on' else ''}>", page, count=1)
    text = re.compile(rf"(<INPUT name={name} type=text [^>]*value=)\S+")
    if text.search(page):
        return text.sub(rf"\g<1>{value} ", page, count=1)
    select = re.search(rf"<SELECT name={name}\s*>.*?</SELECT>", page, re.S)
    assert select is not None, name
    options = select.group(0).replace(" selected>", ">")
    options, found = re.subn(
        rf"(<OPTION value=\d+)>({re.escape(value)}\s*</OPTION>)", r"\1 selected>\2", options
    )
    assert found == 1, (name, value)
    return page.replace(select.group(0), options)


async def snapshot(transport: httpx.MockTransport) -> UhpSnapshot:
    async with httpx.AsyncClient(transport=transport) as http:
        return await UhpClient("http://10.215.17.101", http).read_snapshot()


# --- вариант по Overview --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("folder", "variant"),
    [
        ("uhp20x", UHP_20X),
        ("cel20x", UHP_20X),
        ("cel20x_dama_hub", UHP_20X),
        ("r448tn_c_station1", UHP_20X),
        ("uhp_sw3_0_28_a", UHP_SW3_0),
        ("uhp_sw3_0_28_b", UHP_SW3_0),
    ],
)
def test_variant_detected_from_overview(folder: str, variant: object):
    assert parser.overview_variant(html(folder, "ss40")) is variant
    assert parser.parse_overview(html(folder, "ss40")).variant == variant.key  # type: ignore[attr-defined]


def test_unknown_firmware_falls_back_to_uhp20x_layout():
    assert detect_variant("UHP-1000 Software", "4.1.2.3") is DEFAULT_VARIANT
    assert detect_variant("Something else", "2.0") is DEFAULT_VARIANT
    # SW3 узнаётся только вместе с версией 3.0.
    assert detect_variant("UHP ACM S2 SCPC/Hub SW3", "3.0.28-D2") is UHP_SW3_0
    assert detect_variant("UHP ACM S2 SCPC/Hub SW3", "3.1.0") is DEFAULT_VARIANT


@pytest.mark.parametrize(
    ("s2_mode", "fec", "modcod"),
    [
        ("ACM-SF", "S2-QP-5/6 ", "SF QPSK 5/6"),
        ("ACM-LF", "S2-8P-3/4", "LF 8PSK 3/4"),
        ("CCM", "S2-16AP-2/3", "LF 16APSK 2/3"),  # допущение: CCM — нормальный (длинный) кадр
        ("ACM-SF", "DVB 3/4", "DVB-S QPSK 3/4"),
        (None, "S2-QP-1/2", "QPSK 1/2"),
        ("ACM-SF", "что-то новое", "что-то новое"),
        ("ACM-SF", None, None),
    ],
)
def test_normalize_s2_modcod(s2_mode: str | None, fec: str | None, modcod: str | None):
    assert normalize_s2_modcod(s2_mode, fec) == modcod


def test_modcod_setting_names_fields_of_the_firmware():
    assert modcod_setting(UHP_20X, "SF QPSK 5/6") == "MODCOD SF QPSK 5/6"
    assert modcod_setting(UHP_SW3_0, "SF QPSK 5/6") == ("S2-mode ACM-SF, FEC/MODCOD S2-QP-5/6")
    assert modcod_setting(UHP_SW3_0, "LF 8PSK 3/4") == "S2-mode ACM-LF, FEC/MODCOD S2-8P-3/4"


# --- страницы прошивки 3.0.28 -----------------------------------------------------------------


def test_sw3_overview():
    overview = parser.parse_overview(html("uhp_sw3_0_28_a", "ss40"))
    assert overview.serial_number == "21623985"
    assert overview.model == "UHP ACM S2 SCPC/Hub SW3"
    assert overview.software_version == "3.0.28-D2"
    assert overview.variant == "uhp-sw3.0"
    assert (overview.profile_state, overview.profile_uptime) == ("UP", "+00:11:01")
    assert [item.name for item in overview.interfaces] == [
        "Ethernet",
        "Demodulator-1",  # на странице — «Demodulator»
        "Modulator",
    ]
    demodulator = overview.interface("Demodulator-1")
    assert demodulator is not None and demodulator.state == "Down"


def test_sw3_demodulator_status():
    a = parser.parse_demodulator_status(html("uhp_sw3_0_28_a", "ss33"))
    assert not a.is_up and not a.lnb_power and not a.ref_10mhz
    assert (a.lo_khz, a.if_frequency_khz, a.symbol_rate_ksps) == (10_000_000, 1_440_000, 1100)
    assert a.input is None  # вход один, строки «Input:» нет
    assert not a.spectral_inversion
    assert a.search_bw_khz == 1800
    assert (a.input_level_dbm, a.cn_db, a.rx_offset_khz, a.modcod) == (-61.2, 0.0, -549, None)

    b = parser.parse_demodulator_status(html("uhp_sw3_0_28_b", "ss33"))
    assert b.spectral_inversion and b.lo_khz == 5_150_000
    assert (b.input_level_dbm, b.rx_offset_khz) == (None, -711)  # «NoSig»


def test_sw3_demodulator_locked_columns_by_header():
    """Колонки демодулятора 3.0 берутся по заголовкам: State, Mod., LDPC, SRoff, C/N."""
    page = html("uhp_sw3_0_28_a", "ss33").replace(
        "| -61.2 | OFF | ------ | ---- | ---- | ----- | 0.0  | -549  KHz |",
        "| -48.0 | OFF | Lock   | QPSK | 5/6  | 0     | 7.4  | 12    KHz |",
    )
    demodulator = parser.parse_demodulator_status(page.replace("is DOWN", "is UP"))
    assert demodulator.is_up
    assert (demodulator.input_level_dbm, demodulator.cn_db) == (-48.0, 7.4)
    assert (demodulator.modcod, demodulator.rx_offset_khz) == ("QPSK 5/6", 12)


def test_sw3_modulator_status():
    modulator = parser.parse_modulator_status(html("uhp_sw3_0_28_a", "ss32"))
    assert modulator.is_up and modulator.tx_on and not modulator.buc_power_24v
    assert (modulator.if_frequency_khz, modulator.lo_khz) == (1_450_000, 13_050_000)
    assert (modulator.symbol_rate_ksps, modulator.set_level_dbm) == (1000, -1.0)
    assert (modulator.mode, modulator.modcod) == ("DVB-S2", "8PSK 3/4")  # кадр не показан
    assert (modulator.rolloff_percent, modulator.pilots) == (None, None)


@pytest.mark.parametrize("folder", list(SW3))
async def test_sw3_snapshot_through_client(folder: str):
    transport = modem(folder)
    snap = await snapshot(transport)

    assert snap.status.overview.serial_number == SW3[folder]
    assert (snap.status.unit.mode, snap.status.unit.state) == ("SCPC modem", "Operation")
    config = snap.config
    assert config is not None
    site = config.site
    assert site.rx2 is None  # строки Rx2 нет, а `dq` — подстройка TDMA
    assert (site.rx1.power, site.rx1.ref_10mhz, site.transmit.power) == (False, False, False)
    assert site.carrier_search_bw_khz == 1800

    slots = config.profiles
    assert len(slots) == 8
    first = slots[0]
    # Autorun у 3.0 — «+» текстом, а после него лишняя колонка Check.
    assert (first.mode, first.valid, first.autorun, first.running, first.runs) == (
        "SCPC modem",
        True,
        True,
        True,
        1,
    )
    profile = config.active_profile
    assert profile is not None and profile.number == 1 and profile.timeout_s == 40
    assert profile.rx.demodulator1_enabled
    assert (profile.rx.input, profile.rx.lnb_voltage) == (None, None)
    assert profile.tx is not None and profile.modulator is not None
    assert (profile.tx.pilots, profile.tx.rolloff_percent) == (None, None)
    assert (profile.tlc_enabled, profile.acm_enabled) == (False, False)
    assert profile.modulator.tx_on

    assert config.config_banks[0].software_version == "00030028"
    kinds = {route.kind for route in config.routes}
    assert kinds == {"ip_address", "tx_map", "svlan_rx"}

    requested = transport.requested  # type: ignore[attr-defined]
    assert set(requested) <= READ_ONLY_PATHS
    assert requested.count("/ss40") == 1  # вариант запомнен со статуса


async def test_sw3_values_differ_between_modems():
    a, b = await snapshot(modem("uhp_sw3_0_28_a")), await snapshot(modem("uhp_sw3_0_28_b"))
    assert a.config and b.config and a.config.active_profile and b.config.active_profile
    assert a.config.active_profile.tx and b.config.active_profile.tx
    assert a.config.active_profile.tx.modcod == "SF 8PSK 3/4"  # ACM-SF + S2-8P-3/4
    assert b.config.active_profile.tx.modcod == "SF QPSK 1/2"  # ACM-SF + S2-QP-1/2
    assert (a.config.site.rx1.lo_khz, a.config.site.rx1.spectral_inversion) == (10_000_000, False)
    assert (b.config.site.rx1.lo_khz, b.config.site.rx1.spectral_inversion) == (5_150_000, True)
    assert [slot.title for slot in b.config.profiles[1:3]] == ["222", "213213"]
    tx_map = next(route for route in b.config.routes if route.kind == "tx_map")
    assert (tx_map.network, tx_map.svlan) == ("192.168.2.0 /24", 1)
    log = parser.parse_log(html("uhp_sw3_0_28_a", "ss52"))
    assert log[0].message == "Ethernet UP"


async def test_config_alone_detects_variant_from_overview():
    transport = modem("uhp_sw3_0_28_a")
    async with httpx.AsyncClient(transport=transport) as http:
        client = UhpClient("http://10.215.17.101", http)
        config = await client.read_config()
    assert client.variant is UHP_SW3_0
    assert config.site.rx2 is None
    assert transport.requested[0] == "/ss40"  # type: ignore[attr-defined]


# --- РМ № 1 (Р-448ТН) на модемах 3.0.28 --------------------------------------------------------


def all_items(progress: PairProgress) -> dict[str, ProgressItem]:
    return {item.key: item for stage in progress.stages for item in stage.items}


def failed(progress: PairProgress) -> set[str]:
    return {key for key, item in all_items(progress).items() if not item.ok}


def view(title: str, snap: UhpSnapshot) -> ModemView:
    return ModemView(title=title, online=True, status=snap.status, config=snap.config)


def task_patches(number: int, s2_mode: str = "ACM-SF") -> dict[str, dict[str, str]]:
    """Поля форм, выставленные по заданию станции `number`."""
    plan = STATIONS[number]
    return {
        "cc2": {
            "df": "5150000",  # Receive LO
            "dn": "on",  # питание LNB
            "do": "off",
            "dp": "on",  # SpInv приёма
            "dd": "4750000",  # Transmit LO
            "dg": "off",
            "dh": "on",  # 10 МГц на BUC
            "di": "off",
            "dt": "800",
        },
        "cr3_1": {"db": str(plan.rx_khz), "dc": "690"},
        "ct3_1": {"db": str(plan.tx_khz), "dc": "690", "dd": s2_mode, "de": "S2-QP-5/6"},
    }


def configured(m: ModemView, number: int, cn_db: float = 7.0) -> ModemView:
    """Снимок после занятия: демодулятор принял корреспондента, IP routing по заданию."""
    assert m.status and m.config
    plan = STATIONS[number]
    routes = [
        UhpRoute(
            kind="ip_address",
            type_code="A",
            vlan=None,
            network=f"{plan.ip_address} /24",
            destination="LAN, LOCAL",
            svlan=None,
            priority=None,
            title="",
        ),
        UhpRoute(
            kind="tx_map",
            type_code="M",
            vlan=None,
            network=f"{plan.tx_map_network} /24",
            destination="Station - 0",
            svlan=plan.tx_map_svlan,
            priority="Pol-0",
            title="",
        ),
        UhpRoute(
            kind="svlan_rx",
            type_code="V",
            vlan=None,
            network=f"Svlan-{plan.svlan_rx}",
            destination=None,
            svlan=plan.svlan_rx,
            priority=None,
            title="",
        ),
    ]
    demodulator = m.status.demodulator.model_copy(update={"is_up": True, "cn_db": cn_db})
    return ModemView(
        title=m.title,
        online=True,
        status=m.status.model_copy(update={"demodulator": demodulator}),
        config=m.config.model_copy(update={"routes": routes}),
    )


async def sw3_pair(**patches: dict[str, dict[str, str]]) -> tuple[ModemView, ModemView]:
    return (
        view("Станция 1", await snapshot(modem("uhp_sw3_0_28_a", patches.get("a")))),
        view("Станция 2", await snapshot(modem("uhp_sw3_0_28_b", patches.get("b")))),
    )


async def test_r448tn_on_unconfigured_sw3_modems():
    s1, s2 = await sw3_pair()
    progress = evaluate_r448tn(s1, s2)
    items = all_items(progress)
    # У модема B LO уже С-диапазона; профили запущены, TLC/ACM выключены, TX on.
    passed = {key for key, item in items.items() if item.ok}
    assert passed == {
        "tx_lo_b",
        "rx_lo_b",
        *(f"{check}_{side}" for check in ("running", "adaptive", "txon") for side in "ab"),
    }
    assert progress.percent == 22  # site 20·2/10 + профиль 30·6/10
    # Подсказки называют поля так, как они подписаны у прошивки 3.0.
    assert items["rx_lo_a"].hint == "Site setup → Receive: LO 5150000 (сейчас 10000000)"
    assert items["power_b"].hint == "Site setup → Receive: отметьте Power (питание LNB)"
    assert items["adaptive_a"].title == "«Станция 1»: TLC и ACM не включены"


async def test_r448tn_configured_sw3_pair_is_hundred_percent():
    s1, s2 = await sw3_pair(a=task_patches(1), b=task_patches(2))
    assert s1.profile and s1.profile.tx and s1.profile.tx.modcod == "SF QPSK 5/6"
    progress = evaluate_r448tn(configured(s1, 1), configured(s2, 2))
    assert failed(progress) == set()
    assert progress.percent == 100


async def test_r448tn_sw3_ccm_is_not_short_frame():
    """S2-mode CCM с S2-QP-5/6 — не «SF QPSK 5/6»: подсказка называет оба списка 3.0."""
    s1, s2 = await sw3_pair(a=task_patches(1, s2_mode="CCM"), b=task_patches(2))
    progress = evaluate_r448tn(configured(s1, 1), configured(s2, 2))
    assert failed(progress) == {"tx_a"}
    assert all_items(progress)["tx_a"].hint == (
        "Profiles → TDM/SCPC TX: S2-mode ACM-SF, FEC/MODCOD S2-QP-5/6 (сейчас LF QPSK 5/6)"
    )


async def test_r448tn_sw3_weakest_tx_level_is_36():
    """C/N выше нормы при TX level 36 (−dBm) — у 3.0 это самый слабый уровень."""
    s1, s2 = await sw3_pair(
        a={**task_patches(1), "cm3_1": {"db": "36", "dc": "0"}}, b=task_patches(2)
    )
    progress = evaluate_r448tn(configured(s1, 1), configured(s2, 2, cn_db=12.0))
    assert failed(progress) == {"cn_a"}
    assert "(TX level 36)" in (all_items(progress)["cn_a"].hint or "")


async def test_r448tn_sw3_demodulator_disabled_hint():
    patches = task_patches(1)
    patches["cr3_1"] |= {"df": "off"}
    s1, s2 = await sw3_pair(a=patches, b=task_patches(2))
    progress = evaluate_r448tn(configured(s1, 1), configured(s2, 2))
    assert failed(progress) == {"rx_a"}
    assert all_items(progress)["rx_a"].hint == (
        "Profiles → TDM/SCPC RX: включите Demodulator enable"
    )
