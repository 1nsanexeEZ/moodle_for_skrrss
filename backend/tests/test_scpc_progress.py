"""Этапы и процент лабораторной SCPC на снимках эмулятора UHP-20X."""

import httpx
import pytest

from heimdall_server.services.scpc_progress import (
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
    carrier_of,
    evaluate_pair,
)
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.emulator import Air, build_air, create_emulator_app
from heimdall_server.uhp.emulator.state import C_BAND_TRANSLATION_KHZ, Route, configure_ready_pair

BUS = Link("bus")


@pytest.fixture(autouse=True)
def _clean_state():
    # Правилам база не нужна: перекрываем общую фикстуру из conftest.
    yield


async def view(air: Air, index: int, baseline: int | None = None) -> ModemView:
    modem = air.modems[index]
    transport = httpx.ASGITransport(app=create_emulator_app(modem))
    async with httpx.AsyncClient(transport=transport) as http:
        snapshot = await UhpClient("http://modem", http).read_snapshot()
    return ModemView(
        title=f"Стол {index + 1}",
        online=True,
        status=snapshot.status,
        config=snapshot.config,
        baseline_sequence=modem.save_sequence if baseline is None else baseline,
        modem_id=index + 1,
    )


async def evaluate(air: Air, baselines=(None, None), link: Link = BUS) -> PairProgress:
    """Пара из первых двух модемов; несущие в эфире — от всех модемов эмулятора."""
    views = [await view(air, index) for index in range(len(air.modems))]
    carriers = [
        carrier
        for index, modem in enumerate(views)
        if (carrier := carrier_of(modem, link, pair_position=index // 2 + 1)) is not None
    ]
    a = await view(air, 0, baselines[0])
    b = await view(air, 1, baselines[1])
    return evaluate_pair(a, b, link, carriers)


def stage(progress: PairProgress, key: str):
    return next(s for s in progress.stages if s.key == key)


def items(progress: PairProgress, key: str) -> dict[str, ProgressItem]:
    return {item.key: item for item in stage(progress, key).items}


def add_routes(air: Air) -> None:
    """SVLAN по пособию: модем 1 шлёт в SVLAN 22, модем 2 — в SVLAN 1."""
    first, second = (modem.config.routes for modem in air.modems[:2])
    first += [
        Route("M", "192.168.2.0 /24", "Station - 2", svlan=22),
        Route("V", "Svlan-1", svlan=1),
    ]
    second += [
        Route("M", "192.168.1.0 /24", "Station - 1", svlan=1),
        Route("V", "Svlan-22", svlan=22),
    ]


async def test_factory_modems_are_zero_percent():
    progress = await evaluate(build_air(2))
    assert progress.percent == 0
    assert progress.stage == "profile"
    assert not progress.link_up
    hint = stage(progress, "profile").items[0].hint
    assert hint is not None and "SCPC modem" in hint


async def test_ready_pair_reaches_hundred_percent_with_routing():
    air = build_air(2)
    baselines = (air.modems[0].save_sequence, air.modems[1].save_sequence)
    configure_ready_pair(air.modems[0], air.modems[1], air)  # настраивает и сохраняет конфиг
    progress = await evaluate(air, baselines)
    assert progress.link_up
    assert stage(progress, "routing").passed == 0
    assert progress.stage == "routing"
    assert progress.percent == 90

    add_routes(air)
    progress = await evaluate(air, baselines)
    assert progress.percent == 100
    assert progress.stage == "done"
    assert all(s.done for s in progress.stages)


async def test_symbol_rate_mismatch_breaks_one_direction():
    air = build_air(2, ready_pairs=1)
    air.modems[1].config.profile(1).rx_symbol_rate = 1000  # а модем 1 передаёт 1500
    progress = await evaluate(air)
    plan = items(progress, "plan")
    assert plan["freq_ab"].ok and not plan["symrate_ab"].ok
    assert "1500" in (plan["symrate_ab"].hint or "")
    assert plan["symrate_ba"].ok
    link = {item.key: item.ok for item in stage(progress, "link").items}
    assert link == {"link_ab": False, "link_ba": True}
    assert progress.stage == "plan"
    assert 0 < progress.percent < 90


async def test_transmitter_off_shows_hint():
    air = build_air(2, ready_pairs=1)
    air.modems[0].config.profile(1).tx_on = False
    progress = await evaluate(air)
    tx = stage(progress, "tx").items
    assert tx[0].ok is False and "TX on" in (tx[0].hint or "")
    assert stage(progress, "link").items[0].ok is False  # A → B пропала


async def test_disabled_demodulator_is_named_in_hint():
    air = build_air(2, ready_pairs=1)
    air.modems[1].config.profile(1).dem1_enabled = False
    link = items(await evaluate(air), "link")
    assert link["link_ab"].ok is False
    assert "Demodulator 1" in (link["link_ab"].hint or "")


async def test_tracts_follow_lo_and_spectral_inversion():
    air = build_air(2, ready_pairs=1)
    assert stage(await evaluate(air), "rf").done  # LO = 0, без SpInv

    # LNB C-диапазона, как на эталонном модеме аудитории: LO выше частоты приёма — нужен SpInv.
    site = air.modems[1].config.site
    site.rx1.lo_khz = 5_150_000
    air.modems[1].config.profile(1).rx_frequency_khz = 3_769_000
    rf = items(await evaluate(air), "rf")
    assert rf["rf_rx_b"].ok is False and "включите SpInv" in (rf["rf_rx_b"].hint or "")
    site.rx1.spectral_inversion = True
    site.rx1.power = True
    assert items(await evaluate(air), "rf")["rf_rx_b"].ok

    # BUC с отдельным питанием: LO задан, питание модема выключено — это не ошибка.
    transmit = air.modems[0].config.site.transmit
    transmit.lo_khz = 4_750_000
    air.modems[0].config.profile(1).tx_frequency_khz = 6_160_000
    assert items(await evaluate(air), "rf")["rf_tx_a"].ok

    # При LO = 0 спектр не инвертируется.
    transmit.lo_khz = 0
    air.modems[0].config.profile(1).tx_frequency_khz = 1_410_000
    transmit.spectral_inversion = True
    rf = items(await evaluate(air), "rf")
    assert rf["rf_tx_a"].ok is False and "SpInv" in (rf["rf_tx_a"].hint or "")


async def test_pairs_on_one_bus_need_own_frequencies():
    air = build_air(4, medium="bus", ready_pairs=2)  # готовые пары разнесены на 50 МГц
    progress = await evaluate(air)
    assert progress.link_up
    assert stage(progress, "plan").done

    # Пара 2 взяла те же частоты из примера пособия, что и пара 1.
    configure_ready_pair(air.modems[2], air.modems[3], air)
    progress = await evaluate(air)
    plan = items(progress, "plan")
    assert plan["freq_ab"].ok  # между собой пара 1 по-прежнему согласована
    assert plan["free_ab"].ok is False
    assert "«Стол 3» (пара 2)" in (plan["free_ab"].hint or "")
    assert "кГц" in (plan["free_ab"].hint or "")
    assert not progress.link_up  # на эмуляторе две несущие на одной частоте — помеха

    configure_ready_pair(air.modems[2], air.modems[3], air, offset_khz=50_000)
    progress = await evaluate(air)
    assert stage(progress, "plan").done
    assert progress.link_up


async def test_own_transmission_on_receive_frequency_is_a_conflict():
    air = build_air(2, medium="bus", ready_pairs=1)
    air.modems[1].config.profile(1).rx_frequency_khz = 1_400_000  # своя же частота передачи
    plan = items(await evaluate(air), "plan")
    assert plan["free_ab"].ok is False
    assert "собственная передача" in (plan["free_ab"].hint or "")


async def test_isolated_cable_pairs_do_not_check_foreign_carriers():
    air = build_air(2, ready_pairs=1)
    progress = await evaluate(air, link=Link("cable"))
    assert not any(key.startswith("free_") for key in items(progress, "plan"))
    assert progress.link_up


async def test_satellite_link_needs_translation_and_lnb_power():
    air = build_air(2, medium="satellite", ready_pairs=1)
    progress = await evaluate(air, link=Link("satellite", C_BAND_TRANSLATION_KHZ))
    assert progress.link_up
    assert stage(progress, "plan").done
    assert stage(progress, "rf").done

    # Без учёта сдвига транспондера частоты не сходятся.
    shifted = await evaluate(air, link=Link("satellite", 0))
    assert not stage(shifted, "plan").done

    air.modems[1].config.site.rx1.power = False
    progress = await evaluate(air, link=Link("satellite", C_BAND_TRANSLATION_KHZ))
    rf = items(progress, "rf")
    assert rf["rf_rx_b"].ok is False and "питание LNB" in (rf["rf_rx_b"].hint or "")
    assert not progress.link_up


async def test_offline_modem_gives_unknown_items():
    air = build_air(2, ready_pairs=1)
    a = await view(air, 0)
    b = ModemView(title="Стол 2", online=False, status=None, config=None)
    progress = evaluate_pair(a, b, BUS)
    assert stage(progress, "profile").items[1].ok is None
    assert stage(progress, "link").items[0].ok is None
    assert all(item.ok is None for item in stage(progress, "plan").items)
    assert not progress.link_up
    assert progress.percent < 50


async def test_save_after_start_is_required():
    air = build_air(2, ready_pairs=1)
    progress = await evaluate(air)  # базовая линия — текущий номер сохранения
    assert not stage(progress, "saved").done
    air.modems[0].save_config()
    air.modems[1].save_config()
    baselines = (air.modems[0].save_sequence - 1, air.modems[1].save_sequence - 1)
    assert stage(await evaluate(air, baselines), "saved").done
