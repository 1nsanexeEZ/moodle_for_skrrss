"""Этапы и процент лабораторной SCPC на снимках эмулятора UHP-20X."""

import httpx
import pytest

from heimdall_server.services.scpc_progress import ModemView, PairProgress, evaluate_pair
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.emulator import Air, build_air, create_emulator_app
from heimdall_server.uhp.emulator.state import C_BAND_TRANSLATION_KHZ, Route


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
    )


async def evaluate(air: Air, baselines=(None, None), translation_khz: int = 0) -> PairProgress:
    a = await view(air, 0, baselines[0])
    b = await view(air, 1, baselines[1])
    return evaluate_pair(a, b, translation_khz)


def stage(progress: PairProgress, key: str):
    return next(s for s in progress.stages if s.key == key)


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
    from heimdall_server.uhp.emulator.state import configure_ready_pair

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
    plan = {item.key: item for item in stage(progress, "plan").items}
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


async def test_satellite_link_needs_translation_and_lnb_power():
    air = build_air(2, medium="satellite", ready_pairs=1)
    progress = await evaluate(air, translation_khz=C_BAND_TRANSLATION_KHZ)
    assert progress.link_up
    assert stage(progress, "plan").done
    assert stage(progress, "rf").done

    # Без учёта сдвига транспондера частоты не сходятся.
    shifted = await evaluate(air, translation_khz=0)
    assert not stage(shifted, "plan").done

    air.modems[1].config.site.rx1.power = False
    progress = await evaluate(air, translation_khz=C_BAND_TRANSLATION_KHZ)
    rf = {item.key: item for item in stage(progress, "rf").items}
    assert rf["rf_rx_b"].ok is False and "питание LNB" in (rf["rf_rx_b"].hint or "")
    assert not progress.link_up


async def test_offline_modem_gives_unknown_items():
    air = build_air(2, ready_pairs=1)
    a = await view(air, 0)
    b = ModemView(title="Стол 2", online=False, status=None, config=None)
    progress = evaluate_pair(a, b)
    assert stage(progress, "profile").items[1].ok is None
    assert stage(progress, "link").items[0].ok is None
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
