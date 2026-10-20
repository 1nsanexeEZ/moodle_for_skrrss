"""Этапы лабораторной DAMA на реальных страницах CEL-20X 3.8 (fixtures/cel20x_dama_*).

Страницы сняты с модема 10.215.17.104: сначала он был DAMA station, потом его профиль 1
переключили в DAMA hub. Связь центра со станцией в аудитории ещё не поднимали, поэтому
«настроенная пара» — те же снимки, где поля профиля и состояния заменены на рабочие значения.

Тракты как на эталоне аудитории: LNB 5 150 000 кГц (SpInv ON), BUC 4 750 000 кГц. По шине ПЧ
частоты сравниваются в ПЧ: прямой канал 1 381 000 кГц, обратный 1 390 000 кГц.
"""

from pathlib import Path

import httpx
import pytest

from heimdall_server.services.dama_progress import evaluate_dama
from heimdall_server.services.modem_checks import (
    Carrier,
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
    carrier_of,
    member_percent,
)
from heimdall_server.uhp.client import UhpClient
from heimdall_server.uhp.models import UhpConfig, UhpReturnChannel, UhpStatus

FIXTURES = Path(__file__).parent / "fixtures"
BUS = Link("bus")
STATION_SERIAL = 97516  # SN 20097516 — тот же модем .104

HUB_TX_KHZ = 6_131_000  # ПЧ 6 131 000 − 4 750 000 = 1 381 000
STATION_RX_KHZ = 3_769_000  # ПЧ 5 150 000 − 3 769 000 = 1 381 000
RETURN_KHZ = 6_140_000  # передача станции: ПЧ 1 390 000
HUB_RX_KHZ = 3_760_000  # ПЧ 5 150 000 − 3 760 000 = 1 390 000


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
        client = UhpClient("http://10.215.17.104", http)
        snapshot = await client.read_snapshot()
        assert snapshot.config is not None
        config = snapshot.config
        if config.active_profile is None:
            # Центр ещё не запущен (нет Valid/Autorun): профиль 1 читаем явно.
            config = config.model_copy(update={"active_profile": await client._profile(http, 1)})
    return snapshot.status, config


def _view(title: str, modem_id: int, status: UhpStatus, config: UhpConfig) -> ModemView:
    banks = config.config_banks
    return ModemView(
        title=title,
        online=True,
        status=status,
        config=config,
        baseline_sequence=banks[0].sequence if banks else None,
        modem_id=modem_id,
    )


async def real_pair() -> tuple[ModemView, ModemView]:
    """Как сейчас в аудитории: центр не запущен, станция без приёма."""
    hub = _view("Место 1 — A", 1, *await _snapshot("cel20x_dama_hub"))
    status, config = await _snapshot("cel20x_dama_station")
    status = status.model_copy(
        update={"overview": status.overview.model_copy(update={"serial_number": "20097516"})}
    )
    return hub, _view("Место 1 — B", 2, status, config)


def configured(hub: ModemView, station: ModemView, **rc_changes: object) -> tuple[ModemView, ...]:
    """Пара, настроенная по пособию (п. 2.5, 2.7): центр запущен, станция записана в Return
    channel 1, оба демодулятора приняли несущие, модулятор станции поднялся."""
    assert hub.config and hub.status and station.config and station.status
    profile = hub.config.active_profile
    assert profile is not None and profile.tx is not None and profile.modulator is not None
    rc = UhpReturnChannel(
        index=0,
        station_number=1,
        serial_number=STATION_SERIAL,
        frequency_khz=RETURN_KHZ,
        symbol_rate_ksps=1000,
        rolloff_percent=20,
        tx_level_dbm=-5.0,
        tx_mode_on=True,
    ).model_copy(update=rc_changes)
    profile = profile.model_copy(
        update={
            "valid": True,
            "autorun": True,
            "rx": profile.rx.model_copy(
                update={"frequency_khz": HUB_RX_KHZ, "symbol_rate_ksps": 1000}
            ),
            "tx": profile.tx.model_copy(
                update={"frequency_khz": HUB_TX_KHZ, "symbol_rate_ksps": 9000}
            ),
            "modulator": profile.modulator.model_copy(update={"tx_on": True}),
            "return_channels": [rc, *profile.return_channels[1:]],
        }
    )
    slots = [
        s.model_copy(update={"running": s.number == 1, "valid": s.number == 1})
        for s in hub.config.profiles
    ]
    # Сайт центра — с эталона аудитории (тот же модем .104).
    hub_config = hub.config.model_copy(
        update={"active_profile": profile, "profiles": slots, "site": station.config.site}
    )
    station_permitted = rc.serial_number == STATION_SERIAL and rc.tx_mode_on
    hub_status = hub.status.model_copy(
        update={
            "unit": hub.status.unit.model_copy(update={"mode": "DAMA hub", "state": "Operation"}),
            "demodulator": hub.status.demodulator.model_copy(
                update={"is_up": station_permitted, "cn_db": 15.0}
            ),
            "modulator": hub.status.modulator.model_copy(
                update={"is_up": True, "if_frequency_khz": 1_381_000, "symbol_rate_ksps": 9000}
            ),
        }
    )
    station_status = station.status.model_copy(
        update={
            "unit": station.status.unit.model_copy(update={"state": "Operation"}),
            "demodulator": station.status.demodulator.model_copy(
                update={"is_up": True, "cn_db": 14.0}
            ),
            "modulator": station.status.modulator.model_copy(
                update={
                    "is_up": station_permitted,
                    "if_frequency_khz": 1_390_000,
                    "lo_khz": 4_750_000,
                    "symbol_rate_ksps": 1000,
                }
            ),
        }
    )
    return (
        _view(hub.title, 1, hub_status, hub_config),
        _view(station.title, 2, station_status, station.config),
    )


def evaluate(hub: ModemView, station: ModemView, *others: Carrier) -> PairProgress:
    carriers = [c for v in (hub, station) if (c := carrier_of(v, BUS, 1)) is not None]
    return evaluate_dama(hub, station, BUS, [*carriers, *others])


def items(progress: PairProgress, key: str) -> dict[str, ProgressItem]:
    stage = next(s for s in progress.stages if s.key == key)
    return {item.key: item for item in stage.items}


async def test_as_in_the_classroom_now():
    hub, station = await real_pair()
    progress = evaluate(hub, station)
    profile = items(progress, "profile")
    # Профиль 1 центра — DAMA hub, но без Valid и Autorun.
    assert profile["profile_hub"].ok is False and "Valid" in (profile["profile_hub"].hint or "")
    # Станция: профиль 1 DAMA station запущен, тракт приёма как на эталоне.
    assert profile["profile_station"].ok
    assert items(progress, "rf")["rf_rx_station"].ok
    assert not progress.link_up
    assert progress.stage == "profile"


async def test_configured_pair_links_both_ways():
    hub, station = configured(*await real_pair())
    progress = evaluate(hub, station)
    failed = [item for stage in progress.stages for item in stage.items if not item.ok]
    assert progress.link_up, failed
    for stage in ("profile", "rf", "forward", "return", "tx", "link"):
        assert all(item.ok for item in items(progress, stage).values()), stage


async def test_station_is_not_in_return_channel():
    hub, station = configured(*await real_pair(), serial_number=12345)
    progress = evaluate(hub, station)
    rc = items(progress, "return")["rc_station"]
    assert rc.ok is False and "97516" in (rc.hint or "")
    link = items(progress, "link")
    assert link["link_fwd"].ok  # станция слышит центр
    assert link["link_permit"].ok is False and link["link_ret"].ok is False


async def test_tx_mode_off():
    hub, station = configured(*await real_pair(), tx_mode_on=False)
    progress = evaluate(hub, station)
    ret = items(progress, "return")
    assert ret["rc_station"].ok and ret["rc_tx_mode"].ok is False
    assert "TX mode" in (ret["rc_tx_mode"].hint or "")
    assert items(progress, "link")["link_permit"].ok is False


async def test_return_channel_not_on_hub_receive_frequency():
    hub, station = configured(*await real_pair(), frequency_khz=6_150_000)
    ret = items(evaluate(hub, station), "return")
    assert ret["freq_ret"].ok is False
    assert "1 400 000" in (ret["freq_ret"].hint or "")  # ПЧ обратного канала


async def test_forward_frequency_mismatch():
    hub, station = configured(*await real_pair())
    assert station.config and station.config.active_profile
    profile = station.config.active_profile
    rx = profile.rx.model_copy(update={"frequency_khz": 3_700_000})
    config = station.config.model_copy(
        update={"active_profile": profile.model_copy(update={"rx": rx})}
    )
    station = _view(station.title, 2, station.status, config)  # type: ignore[arg-type]
    forward = items(evaluate(hub, station), "forward")
    assert forward["freq_fwd"].ok is False
    assert "1 381 000" in (forward["freq_fwd"].hint or "")


async def test_another_hub_on_the_forward_channel():
    hub, station = configured(*await real_pair())
    other = Carrier(
        modem_id=3, title="Место 2 — A", pair_position=2, point_khz=1_381_000, bandwidth_khz=10_800
    )
    progress = evaluate(hub, station, other)
    forward = items(progress, "forward")
    assert forward["free_fwd"].ok is False
    assert "«Место 2 — A» (пара 2)" in (forward["free_fwd"].hint or "")
    assert items(progress, "link")["link_fwd"].ok is False


async def test_each_student_gets_own_percent():
    """Центр не записал станцию в Return channel: это его недоработка — у него процент ниже.

    Связь не поднялась ни у кого, поэтому «связь» не засчитана обоим. Вместе их проверки —
    это все проверки пары, и процент совпадает с процентом пары.
    """
    hub, station = configured(*await real_pair(), serial_number=12345)
    progress = evaluate(hub, station)
    hub_percent = member_percent(progress, ["hub"])
    station_percent = member_percent(progress, ["station"])
    assert hub_percent < station_percent < 100
    assert member_percent(progress, ["hub", "station"]) == progress.percent
    rc = items(progress, "return")["rc_station"]
    assert rc.owners == ["hub"]
    assert items(progress, "link")["link_permit"].owners == ["hub", "station"]
