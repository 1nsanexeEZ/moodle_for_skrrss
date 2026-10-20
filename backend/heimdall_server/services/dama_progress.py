"""Этапы лабораторной DAMA: центр (DAMA hub) и станция (DAMA station) и процент выполнения.

По пособию (гл. 2, «точка-многоточка», п. 2.5 и 2.7):
- прямой канал: TDM TX центра попадает в TDM/SCPC RX станции, SymRate совпадает;
- обратный канал: своей вкладки передачи у станции нет — частоту, скорость, уровень и
  разрешение передавать задаёт центр во вкладке Return channel: Serial number — последние
  5 цифр SN станции, TX mode = ON; центр принимает станцию своим TDM/SCPC RX;
- связь: станция приняла центр, получила разрешение (модулятор поднялся), центр принял станцию;
- SVLAN: TX map одной стороны = SVLAN RX другой, в обе стороны.

Проверяется профиль 1 у обоих модемов, как в аудитории. Общие проверки — services/modem_checks.
"""

from collections.abc import Sequence

from heimdall_server.services.modem_checks import (
    SHARED_MEDIA,
    Carrier,
    Link,
    ModemView,
    PairProgress,
    ProgressItem,
    build_progress,
    free_item,
    frequency_hint,
    no_data,
    reception_item,
    routing_item,
    rx_tract_item,
    saved_item,
    tx_tract_item,
)
from heimdall_server.uhp.models import UhpReturnChannel

HUB_MODE = "DAMA hub"
STATION_MODE = "DAMA station"
PROFILE_NUMBER = 1

STAGES: tuple[tuple[str, str, int], ...] = (
    ("profile", "Профили DAMA hub и DAMA station запущены", 15),
    ("rf", "Тракты приёма и передачи настроены", 10),
    ("forward", "Прямой канал: центр → станция", 20),
    ("return", "Обратный канал: станция → центр", 20),
    ("tx", "Передатчик центра включён", 5),
    ("link", "Связь поднялась", 20),
    ("routing", "Маршрутизация SVLAN согласована", 5),
    ("saved", "Конфигурация сохранена", 5),
)


_HUB, _STATION, _BOTH = ["hub"], ["station"], ["hub", "station"]
# Чьих модемов касается проверка. Return channel, приём обратного канала и передатчик центра
# настраивает центр; частоты прямого канала, связь и SVLAN — оба конца.
DAMA_OWNERS: dict[str, list[str]] = {
    "profile_hub": _HUB,
    "profile_station": _STATION,
    "rf_rx_hub": _HUB,
    "rf_tx_hub": _HUB,
    "rf_rx_station": _STATION,
    "rf_tx_station": _STATION,
    "freq_fwd": _BOTH,
    "symrate_fwd": _BOTH,
    "free_fwd": _BOTH,
    "rc_station": _HUB,
    "rc_tx_mode": _HUB,
    "freq_ret": _HUB,
    "symrate_ret": _HUB,
    "free_ret": _HUB,
    "tx_hub": _HUB,
    "link_fwd": _BOTH,
    "link_permit": _BOTH,
    "link_ret": _BOTH,
    "svlan_fwd": _BOTH,
    "svlan_ret": _BOTH,
    "saved_hub": _HUB,
    "saved_station": _STATION,
}


def dama_owners(key: str) -> list[str]:
    return DAMA_OWNERS[key]


def station_serial(station: ModemView) -> int | None:
    """Последние 5 цифр SN станции — их центр пишет в Return channel → Serial number."""
    if station.status is None:
        return None
    digits = station.status.overview.serial_number
    return int(digits[-5:]) if digits.isdigit() else None


def return_channel(hub: ModemView, station: ModemView) -> UhpReturnChannel | None:
    """Return channel центра, в котором записана эта станция (по последним 5 цифрам SN)."""
    serial = station_serial(station)
    if hub.profile is None or serial is None:
        return None
    return next((rc for rc in hub.profile.return_channels if rc.serial_number == serial), None)


def _profile_item(m: ModemView, key: str, mode: str, role: str) -> ProgressItem:
    title = f"«{m.title}»: профиль {PROFILE_NUMBER} — {mode} в работе"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    assert m.config is not None
    profile = m.profile
    slot = next((s for s in m.config.profiles if s.number == PROFILE_NUMBER), None)
    if profile is None:
        hint = (
            f"Profiles → профиль {PROFILE_NUMBER} → Basic: режим {mode}, отметьте Valid и Autorun"
        )
    elif profile.number != PROFILE_NUMBER:
        hint = f"Настраивайте профиль {PROFILE_NUMBER}, а сейчас в работе профиль {profile.number}"
    elif profile.mode != mode:
        hint = f"Режим профиля «{profile.mode}», для {role} нужен {mode}"
    elif not (profile.valid and profile.autorun):
        hint = "Отметьте у профиля Valid и Autorun, иначе он не запустится"
    elif slot is None or not slot.running:
        hint = "Профиль не запущен: в Profiles у него нет отметки Run"
    else:
        return ProgressItem(key=key, title=title, ok=True)
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


def _missing(hub: ModemView, station: ModemView) -> str | None:
    for modem in (hub, station):
        if not modem.has_data:
            return no_data(modem)
        if modem.profile is None:
            return f"У «{modem.title}» нет запущенного профиля"
    assert hub.profile is not None
    if hub.profile.tx is None:
        return f"У «{hub.title}» в профиле нет TDM TX: режим «{hub.profile.mode}», нужен {HUB_MODE}"
    return None


def _unknown(keys: Sequence[tuple[str, str]], hub: ModemView, station: ModemView, hint: str):
    ok = None if not (hub.has_data and station.has_data) else False
    return [ProgressItem(key=key, title=title, ok=ok, hint=hint) for key, title in keys]


def _forward_items(
    hub: ModemView, station: ModemView, link: Link, carriers: Sequence[Carrier]
) -> list[ProgressItem]:
    keys = [
        ("freq_fwd", f"Частота TDM TX «{hub.title}» = приём «{station.title}»"),
        ("symrate_fwd", f"SymRate TDM TX «{hub.title}» = приём «{station.title}»"),
    ]
    if link.medium in SHARED_MEDIA:
        keys.append(("free_fwd", f"Частота приёма «{station.title}» свободна"))
    if missing := _missing(hub, station):
        return _unknown(keys, hub, station, missing)
    assert hub.profile and hub.profile.tx and station.profile
    tx = hub.profile.tx
    freq_hint = frequency_hint(hub, tx.frequency_khz, station, link, what="TDM TX")
    rx_sr = station.profile.rx.symbol_rate_ksps
    sr_hint = (
        None
        if tx.symbol_rate_ksps == rx_sr
        else f"SymRate TDM TX «{hub.title}» {tx.symbol_rate_ksps}, "
        f"RX «{station.title}» {rx_sr} кСимв/с"
    )
    items = [
        ProgressItem(key=keys[0][0], title=keys[0][1], ok=freq_hint is None, hint=freq_hint),
        ProgressItem(key=keys[1][0], title=keys[1][1], ok=sr_hint is None, hint=sr_hint),
    ]
    if link.medium in SHARED_MEDIA:
        items.append(free_item("free_fwd", station, hub.modem_id, carriers, link))
    return items


def _return_items(
    hub: ModemView, station: ModemView, link: Link, carriers: Sequence[Carrier]
) -> list[ProgressItem]:
    keys = [
        ("rc_station", f"Return channel «{hub.title}»: записана станция «{station.title}»"),
        ("rc_tx_mode", "Return channel: TX mode = ON"),
        ("freq_ret", f"Частота Return channel = приём «{hub.title}»"),
        ("symrate_ret", f"SymRate Return channel = приём «{hub.title}»"),
    ]
    if link.medium in SHARED_MEDIA:
        keys.append(("free_ret", f"Частота приёма «{hub.title}» свободна"))
    if missing := _missing(hub, station):
        return _unknown(keys, hub, station, missing)
    assert hub.profile is not None
    rc = return_channel(hub, station)
    serial = station_serial(station)
    if rc is None:
        hint = (
            f"Return channel 1 центра: Serial number {serial} — последние 5 цифр SN "
            f"«{station.title}», Station number от 1"
        )
        items = [ProgressItem(key=keys[0][0], title=keys[0][1], ok=False, hint=hint)]
        later = "Сначала запишите станцию в Return channel центра"
        items += [ProgressItem(key=k, title=t, ok=False, hint=later) for k, t in keys[1:]]
        return items
    station_hint = (
        None
        if rc.station_number >= 1
        else f"Return channel {rc.index + 1}: Station number от 1 до 2040"
    )
    mode_hint = (
        None
        if rc.tx_mode_on
        else f"Return channel {rc.index + 1}: TX mode = ON, иначе центр не разрешит станции "
        "передавать"
    )
    freq_hint = frequency_hint(station, rc.frequency_khz, hub, link, what="Return channel")
    rx_sr = hub.profile.rx.symbol_rate_ksps
    sr_hint = (
        None
        if rc.symbol_rate_ksps == rx_sr
        else f"SymRate Return channel {rc.symbol_rate_ksps}, RX «{hub.title}» {rx_sr} кСимв/с"
    )
    items = [
        ProgressItem(key=k, title=t, ok=hint is None, hint=hint)
        for (k, t), hint in zip(
            keys[:4], (station_hint, mode_hint, freq_hint, sr_hint), strict=True
        )
    ]
    if link.medium in SHARED_MEDIA:
        items.append(free_item("free_ret", hub, station.modem_id, carriers, link))
    return items


def _rf_items(hub: ModemView, station: ModemView, link: Link) -> list[ProgressItem]:
    hub_tx = hub.profile.tx.frequency_khz if hub.profile and hub.profile.tx else None
    rc = return_channel(hub, station) if hub.has_data and station.has_data else None
    return [
        rx_tract_item(hub, "rf_rx_hub", link),
        tx_tract_item(hub, "rf_tx_hub", hub_tx, link),
        rx_tract_item(station, "rf_rx_station", link),
        # Станция передаёт на частоте из Return channel центра.
        tx_tract_item(station, "rf_tx_station", rc.frequency_khz if rc else None, link),
    ]


def _hub_tx_item(hub: ModemView) -> ProgressItem:
    key, title = "tx_hub", f"«{hub.title}»: передатчик центра включён"
    if not hub.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(hub))
    assert hub.status is not None
    profile = hub.profile
    if profile is None or profile.modulator is None or not profile.modulator.tx_on:
        return ProgressItem(key=key, title=title, ok=False, hint="Profiles → Modulator: TX on")
    if not hub.status.modulator.is_up:
        hint = "TX on отмечен, но модулятор не поднялся: проверьте TDM TX и LO"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def _link_items(
    hub: ModemView, station: ModemView, link: Link, carriers: Sequence[Carrier]
) -> list[ProgressItem]:
    keys = [
        ("link_fwd", f"Станция «{station.title}» приняла центр"),
        ("link_permit", f"Центр разрешил «{station.title}» передавать"),
        ("link_ret", f"Центр «{hub.title}» принял станцию"),
    ]
    if missing := _missing(hub, station):
        return _unknown(keys, hub, station, missing)
    assert hub.profile and hub.profile.tx and station.status
    forward = reception_item(
        keys[0][0], keys[0][1], hub, hub.profile.tx.frequency_khz, station, carriers, link
    )
    if station.status.modulator.is_up:
        permit = ProgressItem(key=keys[1][0], title=keys[1][1], ok=True)
    else:
        hint = (
            "Модулятор станции не поднялся: станция не принимает центр или центр не разрешил "
            "передачу (Return channel: Serial number, TX mode = ON)"
        )
        permit = ProgressItem(key=keys[1][0], title=keys[1][1], ok=False, hint=hint)
    rc = return_channel(hub, station)
    if rc is None:
        hint = "Центр не знает станцию: запишите её в Return channel"
        back = ProgressItem(key=keys[2][0], title=keys[2][1], ok=False, hint=hint)
    else:
        back = reception_item(
            keys[2][0], keys[2][1], station, rc.frequency_khz, hub, carriers, link
        )
    return [forward, permit, back]


def evaluate_dama(
    hub: ModemView, station: ModemView, link: Link, carriers: Sequence[Carrier] = ()
) -> PairProgress:
    """Разбор пары «центр — станция» по этапам. `carriers` — все несущие в эфире."""
    items: dict[str, list[ProgressItem]] = {
        "profile": [
            _profile_item(hub, "profile_hub", HUB_MODE, "центра"),
            _profile_item(station, "profile_station", STATION_MODE, "станции"),
        ],
        "rf": _rf_items(hub, station, link),
        "forward": _forward_items(hub, station, link, carriers),
        "return": _return_items(hub, station, link, carriers),
        "tx": [_hub_tx_item(hub)],
        "link": _link_items(hub, station, link, carriers),
        "routing": [
            routing_item("svlan_fwd", hub, station),
            routing_item("svlan_ret", station, hub),
        ],
        "saved": [saved_item(hub, "saved_hub"), saved_item(station, "saved_station")],
    }
    return build_progress(STAGES, items, dama_owners)
