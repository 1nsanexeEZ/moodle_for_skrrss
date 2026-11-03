"""Эмулятор UHP-20X: тот же клиент читает его страницы, а настройки меняются через формы."""

from collections.abc import AsyncIterator

import httpx
import pytest

from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.emulator import Air, build_air, create_emulator_app


@pytest.fixture(autouse=True)
def _clean_state():
    # Эмулятору база не нужна: перекрываем общую фикстуру из conftest.
    yield


class Bench:
    """Модемы эмулятора и HTTP-клиенты к ним — как браузеры студентов."""

    def __init__(self, air: Air) -> None:
        self.air = air
        self.http = [
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_emulator_app(modem)),
                base_url=f"http://modem{index + 1}",
            )
            for index, modem in enumerate(air.modems)
        ]

    def client(self, index: int) -> UhpClient:
        return UhpClient(str(self.http[index].base_url), self.http[index])

    async def submit(self, index: int, action: str, **params: object) -> None:
        response = await self.http[index].get(f"/{action}", params=params)
        assert response.status_code == 303, response.text

    async def close(self) -> None:
        for http in self.http:
            await http.aclose()


@pytest.fixture
async def make_bench() -> AsyncIterator:
    benches: list[Bench] = []

    def make(**kwargs: object) -> Bench:
        bench = Bench(build_air(**kwargs))
        benches.append(bench)
        return bench

    yield make
    for bench in benches:
        await bench.close()


async def configure_scpc(bench: Bench, index: int, tx: int, rx: int, symbol_rate: int = 1000):
    """Шаги студента по пособию (п. 2.3): Basic → RX → TX → Modulator."""
    await bench.submit(index, "cB3", da=1, db=1, dc=1, dd=1, de=40, ta="", tf="Apply")
    await bench.submit(index, "cR3", da=1, df=1, dj=0, db=rx, dc=symbol_rate, dm=0, dl=0)
    await bench.submit(index, "cT3", da=1, db=tx, dc=symbol_rate, de=4, df=0)
    await bench.submit(index, "cM3", da=1, dd=1, db=10, dc=0)


async def test_factory_modem_has_no_profile(make_bench):
    bench = make_bench(count=2)
    snapshot = await bench.client(0).read_snapshot()
    assert snapshot.status.overview.serial_number == "49900001"
    assert snapshot.status.unit.mode == "none"
    assert not snapshot.status.demodulator.is_up
    assert not snapshot.status.modulator.is_up
    assert snapshot.config is not None
    assert snapshot.config.active_profile is None
    assert [route.kind for route in snapshot.config.routes] == ["ip_address", "ip_address"]


async def test_ready_cable_pair_has_link(make_bench):
    bench = make_bench(count=2, ready_pairs=1)
    for index in (0, 1):
        status = await bench.client(index).read_status()
        assert status.unit.mode == "SCPC modem"
        assert status.demodulator.is_up
        assert status.modulator.is_up
        assert status.demodulator.cn_db == 18.0
    first = await bench.client(0).read_status()
    assert first.demodulator.modcod == "SF QPSK 5/6"  # MODCOD второго модема


async def test_students_set_up_link_through_forms(make_bench):
    bench = make_bench(count=2)
    await configure_scpc(bench, 0, tx=1_410_000, rx=1_400_000)
    assert not (await bench.client(0).read_status()).demodulator.is_up  # второй ещё молчит

    await configure_scpc(bench, 1, tx=1_400_000, rx=1_410_000)
    first = await bench.client(0).read_snapshot()
    second = await bench.client(1).read_snapshot()
    assert first.status.demodulator.is_up and second.status.demodulator.is_up
    assert first.config.active_profile.tx.frequency_khz == 1_410_000
    assert first.config.active_profile.modulator.tx_level_dbm == -10.0

    # Студент второго модема ошибся в скорости приёма — связь в одну сторону пропала.
    await bench.submit(1, "cR3", da=1, df=1, dj=0, db=1_410_000, dc=1500, dm=0, dl=0)
    assert not (await bench.client(1).read_status()).demodulator.is_up
    assert (await bench.client(0).read_status()).demodulator.is_up


async def test_tlc_and_acm_tabs_are_read_and_submitted(make_bench):
    bench = make_bench(count=2, ready_pairs=1)
    profile = (await bench.client(0).read_snapshot()).config.active_profile
    assert (profile.tlc_enabled, profile.acm_enabled) == (False, False)

    # Формы вкладок: TLC — на cL3, TDM ACM — на cA3 с номером профиля (без него cA3 — Autorun).
    await bench.submit(0, "cL3", da=1, dh=1, di=10, dd=7, de=5, tf="Apply")
    await bench.submit(0, "cA3", da=1, db=1, dg=9, dj=1, dk=0, tf="Apply")
    profile = (await bench.client(0).read_config()).active_profile
    assert (profile.tlc_enabled, profile.acm_enabled) == (True, True)
    assert bench.air.modems[0].config.profile(1).autorun  # Autorun профиля не сброшен

    await bench.submit(0, "cA3", da=1, dg=9, dj=1, dk=0, tf="Apply")
    assert (await bench.client(0).read_config()).active_profile.acm_enabled is False


async def test_save_config_increments_sequence(make_bench):
    bench = make_bench(count=1)
    before = (await bench.client(0).read_config()).config_banks[0].sequence
    response = await bench.http[0].get("/z")
    assert response.status_code == 200
    after = (await bench.client(0).read_config()).config_banks[0].sequence
    assert after == before + 1


async def test_satellite_pair_needs_lnb_power(make_bench):
    bench = make_bench(count=2, medium="satellite", ready_pairs=1)
    status = await bench.client(0).read_status()
    assert status.demodulator.is_up
    assert status.demodulator.lo_khz == 5_150_000

    site = bench.air.modems[0].config.site
    site.rx1.power = False
    assert not (await bench.client(0).read_status()).demodulator.is_up


async def test_bus_carriers_on_one_frequency_jam_each_other(make_bench):
    bench = make_bench(count=4, medium="bus")
    await configure_scpc(bench, 0, tx=1_410_000, rx=1_400_000)
    await configure_scpc(bench, 1, tx=1_400_000, rx=1_410_000)
    assert (await bench.client(1).read_status()).demodulator.is_up

    # Модем другой пары передаёт на той же частоте, что и модем 1: помеха на приёме модема 2.
    await configure_scpc(bench, 2, tx=1_410_000, rx=1_420_000)
    assert not (await bench.client(1).read_status()).demodulator.is_up
    assert (await bench.client(0).read_status()).demodulator.is_up  # 1 400 000 свободна

    await configure_scpc(bench, 2, tx=1_460_000, rx=1_450_000)
    assert (await bench.client(1).read_status()).demodulator.is_up


async def test_routes_can_be_added_and_deleted(make_bench):
    bench = make_bench(count=1)
    await bench.submit(0, "cM4", ia="192.168.2.0", ib=24, dc=22, dd=2, de=7, ta="")
    await bench.submit(0, "cX4", dc=1, ta="")
    routes = (await bench.client(0).read_config()).routes
    assert [(route.kind, route.svlan) for route in routes[-2:]] == [("tx_map", 22), ("svlan_rx", 1)]

    await bench.submit(0, "cD4", da=len(routes) - 1)
    routes = (await bench.client(0).read_config()).routes
    assert routes[-1].kind == "tx_map"
