"""Разбор страниц UHP-20X на эталонах из захвата трафика реального модема (fixtures/uhp20x)."""

from pathlib import Path

import httpx
import pytest

from heimdall_server.uhp import parser
from heimdall_server.uhp.client import UhpClient, UhpUnavailableError, active_profile_number
from heimdall_server.uhp.pages import READ_ONLY_PATHS

FIXTURES = Path(__file__).parent / "fixtures" / "uhp20x"


@pytest.fixture(autouse=True)
def _clean_state():
    # Тестам парсера база не нужна: перекрываем общую фикстуру из conftest.
    yield


def page(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text("utf-8")


def test_overview():
    overview = parser.parse_overview(page("ss40"))
    assert overview.serial_number == "40336391"
    assert overview.model == "UHP-20X"
    assert overview.software_version == "3.5.0.43"
    assert overview.profile_state == "UP"
    demodulator = overview.interface("Demodulator-1")
    assert demodulator is not None and demodulator.state == "Down"
    assert demodulator.rx_errors == 52
    modulator = overview.interface("Modulator")
    assert modulator is not None and modulator.state == "Up"
    assert overview.interface("Ethernet").tx_rate_bps == 3564


def test_unit_state():
    unit = parser.parse_unit_state(page("ss37"))
    assert (unit.mode, unit.state, unit.inroute) == ("SCPC modem", "Operation", "0")


def test_demodulator_status():
    demodulator = parser.parse_demodulator_status(page("ss33"))
    assert not demodulator.is_up
    assert not demodulator.lnb_power
    assert demodulator.lo_khz == 5_150_000
    assert demodulator.if_frequency_khz == 1_360_634
    assert demodulator.symbol_rate_ksps == 700
    assert demodulator.spectral_inversion
    assert demodulator.search_bw_khz == 800
    assert demodulator.input_level_dbm == -53.6
    assert demodulator.cn_db == 0.0
    assert demodulator.modcod is None
    assert demodulator.rx_offset_khz == -661


def test_modulator_status():
    modulator = parser.parse_modulator_status(page("ss32"))
    assert modulator.is_up and modulator.tx_on
    assert not modulator.buc_power_24v
    assert modulator.if_frequency_khz == 1_361_762
    assert modulator.lo_khz == 4_750_000
    assert modulator.set_level_dbm == -18.0
    assert modulator.modcod == "SF QPSK 1/2"
    assert modulator.rolloff_percent == 20
    assert modulator.pilots is False


def test_site_setup():
    site = parser.parse_site_setup(page("cc2"))
    assert site.site_name == "UHP"
    assert (site.rx1.lo_khz, site.rx1.power, site.rx1.spectral_inversion) == (
        5_150_000,
        False,
        True,
    )
    assert site.rx2.lo_khz == 0
    assert (site.transmit.lo_khz, site.transmit.power) == (4_750_000, False)
    assert site.carrier_search_bw_khz == 800


def test_profile_table_and_active_profile():
    slots = parser.parse_profiles(page("cc3"))
    assert len(slots) == 8
    first = slots[0]
    assert (first.mode, first.valid, first.autorun, first.running) == (
        "SCPC modem",
        True,
        True,
        True,
    )
    assert all(slot.mode == "none" and not slot.valid for slot in slots[1:])
    assert active_profile_number(slots) == 1


def test_profile_tabs():
    profile = parser.parse_profile(page("cb3_1"), page("cr3_1"), page("ct3_1"), page("cm3_1"))
    assert profile.number == 1
    assert profile.mode == "SCPC modem"
    assert profile.timeout_s == 40
    assert profile.rx.frequency_khz == 3_789_366
    assert profile.rx.symbol_rate_ksps == 700
    assert profile.rx.lnb_voltage == 18
    assert profile.tx.frequency_khz == 6_111_762
    assert profile.tx.modcod == "SF QPSK 1/2"
    assert profile.tx.rolloff_percent == 20
    assert profile.modulator.tx_on
    assert profile.modulator.tx_level_dbm == -18.0
    # Согласованность с текущим состоянием: ПЧ = |RF − LO|.
    assert 5_150_000 - profile.rx.frequency_khz == 1_360_634
    assert profile.tx.frequency_khz - 4_750_000 == 1_361_762


def test_routes():
    routes = parser.parse_routes(page("cc4"))
    kinds = [route.kind for route in routes]
    assert kinds == ["ip_address"] * 4 + ["tx_map", "svlan_rx"]
    assert routes[2].network == "10.0.1.191 /24"
    tx_map = routes[4]
    assert (tx_map.network, tx_map.svlan, tx_map.priority) == ("192.168.200.0 /24", 100, "P1L")
    assert routes[5].svlan == 200


def test_config_banks_and_log():
    banks = parser.parse_config_banks(page("cc1"))
    assert banks[0].sequence == 14 and banks[0].save_time == "+03:19:11"
    assert banks[1].sequence is None
    log = parser.parse_log(page("ss52"))
    assert log[0].message == "Ethernet-1 UP"
    assert any(entry.message == "Demodulator-1 UP CN=17.9" for entry in log)


FIXTURE_BY_PATH = {
    "/ss40": "ss40",
    "/ss37": "ss37",
    "/ss33": "ss33",
    "/ss32": "ss32",
    "/cc2": "cc2",
    "/cc3": "cc3",
    "/cc4": "cc4",
    "/cc1": "cc1",
    "/cb3?da=1": "cb3_1",
    "/cr3?da=1": "cr3_1",
    "/ct3?da=1": "ct3_1",
    "/cm3?da=1": "cm3_1",
}


async def test_client_reads_snapshot_only_from_read_only_pages():
    requested: list[str] = []

    def modem(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode()
        requested.append(path)
        return httpx.Response(200, text=page(FIXTURE_BY_PATH[path]))

    async with httpx.AsyncClient(transport=httpx.MockTransport(modem)) as http:
        snapshot = await UhpClient("http://10.0.1.191", http).read_snapshot()

    assert snapshot.status.overview.serial_number == "40336391"
    assert snapshot.config is not None
    assert snapshot.config.active_profile is not None
    assert snapshot.config.active_profile.tx.frequency_khz == 6_111_762
    assert set(requested) <= READ_ONLY_PATHS
    assert "/z" not in requested


CEL_FIXTURES = Path(__file__).parent / "fixtures" / "cel20x"


async def test_cel20x_firmware_3_8_snapshot():
    """CEL-20X 3.8.1.40: другая модель, колонка RIP в маршрутах, скрытый флажок Demodulator 1."""

    def modem(request: httpx.Request) -> httpx.Response:
        name = request.url.raw_path.decode().lstrip("/").replace("?da=", "_")
        return httpx.Response(200, text=(CEL_FIXTURES / f"{name}.html").read_text("utf-8"))

    async with httpx.AsyncClient(transport=httpx.MockTransport(modem)) as http:
        snapshot = await UhpClient("http://10.215.17.103", http).read_snapshot()

    overview = snapshot.status.overview
    assert (overview.model, overview.software_version) == ("CEL-20X", "3.8.1.40")
    assert overview.serial_number == "20097360"
    assert snapshot.status.unit.mode == "Star station"
    assert snapshot.config is not None
    profile = snapshot.config.active_profile
    assert profile is not None and profile.number == 2 and profile.mode == "Star station"
    assert profile.rx.demodulator1_enabled is True
    tx_map = next(route for route in snapshot.config.routes if route.kind == "tx_map")
    assert (tx_map.network, tx_map.svlan, tx_map.priority) == ("192.168.2.0 /24", 14, "P1L")
    assert tx_map.title == ""


def fixture_modem(folder: str) -> httpx.MockTransport:
    """Модем из фикстур: `/cr3?da=1` → cr3_1.html, `/cq3?da=1&dA=0` → cq3_1_rc0.html."""
    root = Path(__file__).parent / "fixtures" / folder
    requested: list[str] = []

    def modem(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode()
        requested.append(path)
        name = path.lstrip("/").replace("?da=", "_").replace("&dA=", "_rc")
        return httpx.Response(200, text=(root / f"{name}.html").read_text("utf-8"))

    transport = httpx.MockTransport(modem)
    transport.requested = requested  # type: ignore[attr-defined]
    return transport


async def test_cel20x_dama_hub_tabs_with_return_channels():
    transport = fixture_modem("cel20x_dama_hub")
    async with httpx.AsyncClient(transport=transport) as http:
        client = UhpClient("http://10.215.17.104", http)
        status = await client.read_status()
        profile = await client._profile(http, 1)

    assert status.demodulator.lnb_power is True  # «LNB-pwr: 18V»
    assert (profile.mode, profile.valid, profile.autorun) == ("DAMA hub", False, False)
    assert profile.tx is not None and profile.tx.frequency_khz == 950_000
    assert profile.modulator is not None and profile.modulator.tx_on is False
    first, second = profile.return_channels
    assert (first.index, second.index) == (0, 1)
    assert (first.station_number, first.serial_number, first.tx_mode_on) == (0, 0, False)
    assert (second.frequency_khz, second.symbol_rate_ksps) == (950_300, 300)
    assert "/cq3?da=1&dA=1" in transport.requested  # type: ignore[attr-defined]
    assert set(transport.requested) <= READ_ONLY_PATHS  # type: ignore[attr-defined]


async def test_cel20x_dama_station_has_no_tx_tabs():
    transport = fixture_modem("cel20x_dama_station")
    async with httpx.AsyncClient(transport=transport) as http:
        snapshot = await UhpClient("http://10.215.17.104", http).read_snapshot()

    assert snapshot.status.unit.state == "No RX"
    assert snapshot.config is not None
    profile = snapshot.config.active_profile
    assert profile is not None and profile.mode == "DAMA station"
    assert (profile.rx.frequency_khz, profile.rx.symbol_rate_ksps) == (3_769_000, 9000)
    assert profile.tx is None and profile.modulator is None and profile.return_channels == []
    # Станции не открывают вкладки передачи: у DAMA station их нет.
    assert not any(path.startswith(("/ct3", "/cm3", "/cq3")) for path in transport.requested)  # type: ignore[attr-defined]


async def test_client_refuses_pages_outside_allowlist():
    client = UhpClient("http://10.0.1.191", httpx.AsyncClient())
    with pytest.raises(ValueError):
        await client._get(httpx.AsyncClient(), "/z")


async def test_client_reports_unavailable_modem():
    def broken(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(broken)) as http:
        with pytest.raises(UhpUnavailableError):
            await UhpClient("http://10.0.1.191", http).read_status()
