"""Этапы лабораторной «связь SCPC точка-точка» и процент выполнения пары.

Правила взяты из учебного пособия (гл. 2, профиль SCPC modem): профиль запущен, тракты приёма
и передачи настроены, частоты и скорости одного модема совпадают с приёмом другого и не заняты
чужими несущими, передатчики включены, демодуляторы приняли несущие друг друга, маршрутизация
SVLAN согласована, конфигурация сохранена. Общие проверки — в services/modem_checks.

Модем A — первый в паре, B — второй; проверки «A → B» и «B → A» описывают каждое направление.
"""

from collections.abc import Sequence
from typing import Literal

from heimdall_server.services.modem_checks import (
    SHARED_MEDIA,
    Carrier,
    Link,
    LinkMedium,
    ModemView,
    PairProgress,
    ProgressItem,
    ProgressStage,
    build_progress,
    carrier_of,
    fmt_khz,
    free_item,
    frequency_hint,
    no_data,
    reception_item,
    routing_item,
    rx_tract_item,
    saved_item,
    tx_tract_item,
)

__all__ = [
    "SCPC_MODE",
    "STAGES",
    "Carrier",
    "Link",
    "LinkMedium",
    "ModemView",
    "PairProgress",
    "ProgressItem",
    "ProgressStage",
    "carrier_of",
    "evaluate_pair",
    "fmt_khz",
]

SCPC_MODE = "SCPC modem"

StageKey = Literal["profile", "rf", "plan", "tx", "link", "routing", "saved"]

STAGES: tuple[tuple[StageKey, str, int], ...] = (
    ("profile", "Профиль SCPC modem запущен", 15),
    ("rf", "Тракты приёма и передачи настроены", 10),
    ("plan", "Частоты и скорости согласованы", 25),
    ("tx", "Передатчики включены", 10),
    ("link", "Связь поднялась в обе стороны", 25),
    ("routing", "Маршрутизация SVLAN согласована", 10),
    ("saved", "Конфигурация сохранена", 5),
)


def _profile_item(m: ModemView, side: str) -> ProgressItem:
    key, title = f"profile_{side}", f"«{m.title}»: профиль SCPC modem в работе"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    assert m.status is not None
    profile = m.profile
    unit = m.status.unit
    if profile is None or profile.mode == "none":
        hint = "Profiles → Basic: выберите режим SCPC modem, отметьте Valid и Autorun"
    elif profile.mode != SCPC_MODE:
        hint = f"Режим профиля «{profile.mode}», для связи точка-точка нужен SCPC modem"
    elif not (profile.valid and profile.autorun):
        hint = "Отметьте у профиля Valid и Autorun, иначе он не запустится"
    elif unit.mode != SCPC_MODE or unit.state != "Operation":
        hint = f"Профиль не в работе: {unit.mode}, State {unit.state}"
    else:
        return ProgressItem(key=key, title=title, ok=True)
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


def _tx_frequency(m: ModemView) -> int | None:
    profile = m.profile
    return profile.tx.frequency_khz if profile and profile.tx else None


def _rf_items(m: ModemView, side: str, link: Link) -> list[ProgressItem]:
    rx = rx_tract_item(m, f"rf_rx_{side}", link)
    tx = tx_tract_item(m, f"rf_tx_{side}", _tx_frequency(m), link)
    if m.has_data and m.profile is None:
        tx = tx.model_copy(update={"hint": "Сначала запустите профиль SCPC modem"})
    return [rx, tx]


def _tx_item(m: ModemView, side: str) -> ProgressItem:
    key, title = f"tx_{side}", f"«{m.title}»: передатчик включён"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    assert m.status is not None
    profile = m.profile
    if profile is None or profile.modulator is None or not profile.modulator.tx_on:
        return ProgressItem(key=key, title=title, ok=False, hint="Profiles → Modulator: TX on")
    if not m.status.modulator.is_up:
        hint = "TX on отмечен, но модулятор не поднялся: проверьте частоту передачи и LO"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def _missing(sender: ModemView, receiver: ModemView) -> str | None:
    for modem in (sender, receiver):
        if not modem.has_data:
            return no_data(modem)
        if modem.profile is None:
            return f"У «{modem.title}» нет запущенного профиля"
    assert sender.profile is not None
    if sender.profile.tx is None:
        return f"У «{sender.title}» в профиле нет передачи: режим «{sender.profile.mode}»"
    return None


def _label(sender: ModemView, receiver: ModemView) -> str:
    return f"«{sender.title}» → «{receiver.title}»"


def _plan_items(
    sender: ModemView, receiver: ModemView, key: str, link: Link, carriers: Sequence[Carrier]
) -> list[ProgressItem]:
    label = _label(sender, receiver)
    keys = [(f"freq_{key}", f"Частота {label}"), (f"symrate_{key}", f"Скорость {label}")]
    if link.medium in SHARED_MEDIA:
        keys.append((f"free_{key}", f"Частота приёма «{receiver.title}» свободна"))
    if missing := _missing(sender, receiver):
        ok = None if not (sender.has_data and receiver.has_data) else False
        return [ProgressItem(key=k, title=title, ok=ok, hint=missing) for k, title in keys]
    assert sender.profile and sender.profile.tx and receiver.profile
    freq_hint = frequency_hint(sender, sender.profile.tx.frequency_khz, receiver, link)
    tx_sr = sender.profile.tx.symbol_rate_ksps
    rx_sr = receiver.profile.rx.symbol_rate_ksps
    sr_hint = (
        None
        if tx_sr == rx_sr
        else f"SymRate TX «{sender.title}» {tx_sr}, RX «{receiver.title}» {rx_sr} кСимв/с"
    )
    items = [
        ProgressItem(key=keys[0][0], title=keys[0][1], ok=freq_hint is None, hint=freq_hint),
        ProgressItem(key=keys[1][0], title=keys[1][1], ok=sr_hint is None, hint=sr_hint),
    ]
    if link.medium in SHARED_MEDIA:
        items.append(free_item(f"free_{key}", receiver, sender.modem_id, carriers, link))
    return items


def _link_item(
    sender: ModemView, receiver: ModemView, key: str, link: Link, carriers: Sequence[Carrier]
) -> ProgressItem:
    item_key, title = f"link_{key}", f"Несущая {_label(sender, receiver)} принята"
    if missing := _missing(sender, receiver):
        ok = None if not (sender.has_data and receiver.has_data) else False
        return ProgressItem(key=item_key, title=title, ok=ok, hint=missing)
    assert sender.profile and sender.profile.tx
    sent = sender.profile.tx.frequency_khz
    return reception_item(item_key, title, sender, sent, receiver, carriers, link)


# Ключ проверки кончается тем, чьих модемов она касается: _a, _b или направление _ab/_ba —
# тогда обоих (частоты, связь и SVLAN направления настраивают оба конца).
_SUFFIX_OWNERS = {"a": ["a"], "b": ["b"], "ab": ["a", "b"], "ba": ["a", "b"]}


def scpc_owners(key: str) -> list[str]:
    return _SUFFIX_OWNERS[key.rsplit("_", 1)[-1]]


def evaluate_pair(
    a: ModemView, b: ModemView, link: Link, carriers: Sequence[Carrier] = ()
) -> PairProgress:
    """Разбор пары по этапам. `carriers` — все несущие в эфире, включая несущие самой пары:
    на общей среде по ним видно, не занята ли частота приёма."""
    items: dict[str, list[ProgressItem]] = {
        "profile": [_profile_item(a, "a"), _profile_item(b, "b")],
        "rf": [*_rf_items(a, "a", link), *_rf_items(b, "b", link)],
        "plan": [
            *_plan_items(a, b, "ab", link, carriers),
            *_plan_items(b, a, "ba", link, carriers),
        ],
        "tx": [_tx_item(a, "a"), _tx_item(b, "b")],
        "link": [
            _link_item(a, b, "ab", link, carriers),
            _link_item(b, a, "ba", link, carriers),
        ],
        "routing": [routing_item("svlan_ab", a, b), routing_item("svlan_ba", b, a)],
        "saved": [saved_item(a, "saved_a"), saved_item(b, "saved_b")],
    }
    return build_progress(STAGES, items, scpc_owners)
