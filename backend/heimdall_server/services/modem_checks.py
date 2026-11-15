"""Общие проверки лабораторных с модемами: из них собраны этапы SCPC и DAMA.

Всё здесь — чистые функции от снимков модемов: модели прогресса, частоты в точке встречи
передатчика и приёмника, несущие в эфире и помехи, тракты Site setup, SVLAN и сохранение.

Как сравниваются частоты, зависит от того, как соединены модемы (`Link.medium`):
- `bus` — общая шина ПЧ (сумматор/делитель): каждый модем слышит всех, включая себя, частоты
  сравниваются на шине — в ПЧ (|частота − LO|);
- `cable` — кабель ПЧ внутри пары: то же, но модем слышит только напарника;
- `satellite` — через BUC, транспондер и LNB: частоты RF, транспондер сдвигает их на
  `translation_khz`, все слышат всех.
"""

import math
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from heimdall_server.uhp.models import UhpConfig, UhpProfileConfig, UhpRfInterface, UhpStatus
from heimdall_server.uhp.variants import UhpVariant, variant_by_key

IF_MIN_KHZ = 950_000
IF_MAX_KHZ = 2_150_000
DEFAULT_ROLLOFF_PERCENT = 20

LinkMedium = Literal["bus", "cable", "satellite"]
# Среды, где модем слышит не только напарника: там частоты пар не должны пересекаться.
SHARED_MEDIA: frozenset[str] = frozenset({"bus", "satellite"})


@dataclass(frozen=True)
class Link:
    """Как соединены модемы и на сколько транспондер сдвигает частоту (только у спутника)."""

    medium: LinkMedium = "bus"
    translation_khz: int = 0


class ProgressItem(BaseModel):
    key: str
    title: str
    # None — нет данных с модема, чтобы проверить (модем не отвечает).
    ok: bool | None
    hint: str | None = None
    # Чьих модемов касается проверка: роли в паре (a/b у SCPC, hub/station у DAMA). По ним
    # считается процент каждого студента — по проверкам его модемов.
    owners: list[str] = []


class ProgressStage(BaseModel):
    key: str
    title: str
    weight: int
    passed: int
    total: int
    items: list[ProgressItem]
    # Когда этап впервые оказался выполнен целиком (заполняет services/lab_progress).
    reached_at: datetime | None = None

    @property
    def done(self) -> bool:
        return self.passed == self.total


# Что за связь у пары Р-448ТН: task — по заданию; off_task — рабочая, настройки станций сходятся
# между собой, но не с заданием; carrier — несущие приняты, а IP routing станций не сходится.
LinkState = Literal["task", "off_task", "carrier"]


class PairProgress(BaseModel):
    percent: int
    stage: str  # первый невыполненный этап или done
    stage_title: str
    link_up: bool  # связь в обе стороны
    stages: list[ProgressStage]
    # None — связи нет или занятие не сверяет её с заданием (SCPC, DAMA).
    link_state: LinkState | None = None


@dataclass(frozen=True)
class ModemView:
    """Что известно о модеме пары: название и последний снимок, если модем отвечает."""

    title: str
    online: bool
    status: UhpStatus | None
    config: UhpConfig | None
    baseline_sequence: int | None = None
    modem_id: int | None = None

    @property
    def has_data(self) -> bool:
        return self.online and self.status is not None and self.config is not None

    @property
    def variant(self) -> UhpVariant:
        """Вариант веб-интерфейса модема: как подписаны поля и что у прошивки есть."""
        return variant_by_key(self.status.overview.variant if self.status else None)

    @property
    def profile(self) -> UhpProfileConfig | None:
        return self.config.active_profile if self.config else None

    @property
    def search_bw_khz(self) -> int:
        assert self.config is not None
        return self.config.site.carrier_search_bw_khz


def fmt_khz(value: int) -> str:
    return f"{value:,} кГц".replace(",", " ")


def no_data(modem: ModemView) -> str:
    return f"Нет данных с модема «{modem.title}»: он не отвечает"


def if_khz(rf_khz: int, lo_khz: int) -> int:
    return abs(rf_khz - lo_khz) if lo_khz else rf_khz


def bandwidth_khz(symbol_rate_ksps: int, rolloff_percent: int | None) -> int:
    """Полоса несущей DVB-S2: SR × (1 + rolloff)."""
    rolloff = DEFAULT_ROLLOFF_PERCENT if rolloff_percent is None else rolloff_percent
    return round(symbol_rate_ksps * (1 + rolloff / 100))


# --- частоты в точке встречи передатчика и приёмника ---------------------------------------


def rx_interface(m: ModemView) -> UhpRfInterface:
    """Тракт Site setup, с которого принимает профиль. Без выбора входа (прошивка 3.0: один вход
    Receive, input None) и без Rx2 в Site setup — Rx1."""
    assert m.config is not None and m.profile is not None
    site = m.config.site
    if m.profile.rx.input == "RX-2" and site.rx2 is not None:
        return site.rx2
    return site.rx1


def transmit_point(m: ModemView, frequency_khz: int, link: Link) -> int:
    """Где передача модема на частоте `frequency_khz` оказывается на входе приёмников: ПЧ в
    кабеле или на шине, а через спутник — RF после сдвига транспондера."""
    assert m.config is not None
    if link.medium == "satellite":
        return frequency_khz - link.translation_khz
    return if_khz(frequency_khz, m.config.site.transmit.lo_khz)


def rx_point(m: ModemView, link: Link) -> int:
    """Частота, на которую настроен приём, в тех же единицах, что и `transmit_point`."""
    assert m.profile is not None
    frequency = m.profile.rx.frequency_khz
    if link.medium == "satellite":
        return frequency
    return if_khz(frequency, rx_interface(m).lo_khz)


def frequency_hint(
    sender: ModemView,
    sent_khz: int,
    receiver: ModemView,
    link: Link,
    what: str = "TX",
) -> str | None:
    """None, если передача `sender` на частоте `sent_khz` попадает в полосу поиска приёмника."""
    expected = transmit_point(sender, sent_khz, link)
    received = rx_point(receiver, link)
    search_bw = receiver.search_bw_khz
    if abs(expected - received) <= search_bw:
        return None
    assert receiver.profile is not None
    if link.medium == "satellite":
        shift = (
            f" (с учётом сдвига {fmt_khz(link.translation_khz)})" if link.translation_khz else ""
        )
        return (
            f"{what} «{sender.title}» {fmt_khz(sent_khz)}{shift} ожидается на приёме "
            f"{fmt_khz(expected)} ± {search_bw} кГц, а RX «{receiver.title}» {fmt_khz(received)}"
        )
    # По ПЧ сравниваются частоты в кабеле: |частота − LO| у передатчика и приёмника.
    return (
        f"{what} «{sender.title}» {fmt_khz(sent_khz)} — на ПЧ {fmt_khz(expected)}, а приём "
        f"«{receiver.title}» {fmt_khz(receiver.profile.rx.frequency_khz)} — на ПЧ "
        f"{fmt_khz(received)}; нужно совпадение ± {search_bw} кГц"
    )


# --- несущие в эфире и помехи ---------------------------------------------------------------


@dataclass(frozen=True)
class Carrier:
    """Несущая, которая сейчас реально идёт в эфир: в кабель, на шину или на транспондер."""

    modem_id: int | None
    title: str
    pair_position: int | None  # None — модем не участвует в этой лабораторной
    point_khz: int
    bandwidth_khz: int

    @property
    def label(self) -> str:
        where = f"пара {self.pair_position}" if self.pair_position else "не на занятии"
        return f"«{self.title}» ({where})"


def carrier_of(m: ModemView, link: Link, pair_position: int | None = None) -> Carrier | None:
    """Несущая модема, если модулятор поднялся, иначе None.

    Частота — из профиля (TDM/SCPC TX). У DAMA station вкладки передачи нет, её частоту задаёт
    центр, поэтому берётся то, на чём модулятор реально работает (System → Modulator).
    """
    profile = m.profile
    if not m.has_data or profile is None:
        return None
    assert m.status is not None
    modulator = m.status.modulator
    if not modulator.is_up:
        return None
    if profile.tx is not None and profile.modulator is not None:
        if not profile.modulator.tx_on:
            return None
        point = transmit_point(m, profile.tx.frequency_khz, link)
        width = bandwidth_khz(profile.tx.symbol_rate_ksps, profile.tx.rolloff_percent)
    else:
        # На странице модулятора — ПЧ; RF = ПЧ + LO (BUC с нижним гетеродином).
        frequency = modulator.if_frequency_khz
        if frequency is None or modulator.symbol_rate_ksps is None:
            return None  # строки настроек на странице модулятора нет
        if link.medium == "satellite":
            rf = frequency + modulator.lo_khz if modulator.lo_khz else frequency
            point = rf - link.translation_khz
        else:
            point = frequency
        width = bandwidth_khz(modulator.symbol_rate_ksps, modulator.rolloff_percent)
    return Carrier(m.modem_id, m.title, pair_position, point, width)


def min_gap_khz(search_bw_khz: int, wanted_sr_ksps: int, carrier: Carrier) -> int:
    """Ближе этого чужая несущая попадает в полосу поиска приёмника или перекрывает нужную."""
    wanted = bandwidth_khz(wanted_sr_ksps, None)
    return math.ceil(search_bw_khz + (carrier.bandwidth_khz + wanted) / 2)


def foreign_carriers(
    receiver: ModemView, sender_id: int | None, carriers: Sequence[Carrier], link: Link
) -> list[Carrier]:
    """Несущие у частоты приёма, кроме несущей отправителя: на общей среде они мешают и могут
    быть захвачены вместо нужной. Собственная передача приёмника тоже считается."""
    if link.medium not in SHARED_MEDIA:
        return []
    assert receiver.profile is not None
    tuned = rx_point(receiver, link)
    wanted = receiver.profile.rx.symbol_rate_ksps
    return [
        carrier
        for carrier in carriers
        if carrier.modem_id != sender_id
        and abs(carrier.point_khz - tuned) < min_gap_khz(receiver.search_bw_khz, wanted, carrier)
    ]


def describe_carriers(receiver: ModemView, carriers: list[Carrier]) -> str:
    return ", ".join(
        f"сам «{carrier.title}» (собственная передача)"
        if carrier.modem_id == receiver.modem_id
        else carrier.label
        for carrier in carriers
    )


def conflict_hint(receiver: ModemView, carriers: list[Carrier], link: Link) -> str:
    assert receiver.profile is not None
    tuned = rx_point(receiver, link)
    wanted = receiver.profile.rx.symbol_rate_ksps
    gap = max(min_gap_khz(receiver.search_bw_khz, wanted, carrier) for carrier in carriers)
    where = "на общей шине" if link.medium == "bus" else "на транспондере"
    return (
        f"На частоте приёма «{receiver.title}» ({fmt_khz(tuned)}) передаёт "
        f"{describe_carriers(receiver, carriers)}. {where.capitalize()} у каждой пары свои "
        f"частоты: разнесите несущие не меньше чем на {fmt_khz(gap)}"
    )


def free_item(
    key: str,
    receiver: ModemView,
    sender_id: int | None,
    carriers: Sequence[Carrier],
    link: Link,
) -> ProgressItem:
    title = f"Частота приёма «{receiver.title}» свободна"
    conflicts = foreign_carriers(receiver, sender_id, carriers, link)
    if conflicts:
        hint = conflict_hint(receiver, conflicts, link)
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def reception_item(
    key: str,
    title: str,
    sender: ModemView,
    sent_khz: int,
    receiver: ModemView,
    carriers: Sequence[Carrier],
    link: Link,
) -> ProgressItem:
    """Демодулятор приёмника захватил несущую, и это несущая отправителя, а не чужая."""
    assert receiver.status is not None and receiver.profile is not None
    if not receiver.profile.rx.demodulator1_enabled:
        hint = f"У «{receiver.title}» в TDM/SCPC RX не включён Demodulator 1"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    demodulator = receiver.status.demodulator
    if not demodulator.is_up:
        cn = demodulator.cn_db if demodulator.cn_db is not None else 0.0
        hint = f"Демодулятор «{receiver.title}» не захватил несущую (C/N {cn:.1f} дБ)"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    if frequency_hint(sender, sent_khz, receiver, link) is not None:
        hint = f"«{receiver.title}» принимает несущую, но не от «{sender.title}»"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    if conflicts := foreign_carriers(receiver, sender.modem_id, carriers, link):
        hint = (
            f"«{receiver.title}» принимает несущую, но рядом передаёт ещё "
            f"{describe_carriers(receiver, conflicts)}: неясно, чью несущую он поймал"
        )
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


# --- тракты Site setup ----------------------------------------------------------------------


def tract_hint(rf: UhpRfInterface, frequency_khz: int, link: Link, receive: bool) -> str | None:
    """Подсказка, если LO, SpInv или питание LNB в Site setup не сходятся с частотой, иначе None.

    Питание проверяется только у LNB при связи через спутник: BUC часто питается отдельно (на
    эталонном модеме аудитории питание BUC выключено, а 10 MHz включено), а на шине ПЧ питание
    зависит от того, что стоит в тракте.
    """
    interface = "приёма" if receive else "передачи"
    if rf.lo_khz:
        if receive and link.medium == "satellite" and not rf.power:
            return f"LO приёма = {fmt_khz(rf.lo_khz)}, но питание LNB выключено (Site setup)"
        inverted = rf.lo_khz > frequency_khz
        if inverted != rf.spectral_inversion:
            where, need = ("выше", "включите") if inverted else ("ниже", "выключите")
            return f"LO {interface} {where} рабочей частоты — {need} SpInv (Site setup)"
    elif rf.spectral_inversion:
        return f"Снимите SpInv {interface} (Site setup): при LO = 0 спектр не инвертируется"
    frequency_if = if_khz(frequency_khz, rf.lo_khz)
    if not IF_MIN_KHZ <= frequency_if <= IF_MAX_KHZ:
        return f"ПЧ {interface} {fmt_khz(frequency_if)} вне 950–2150 МГц: проверьте LO и частоту"
    return None


def rx_tract_item(m: ModemView, key: str, link: Link) -> ProgressItem:
    title = f"«{m.title}»: тракт приёма (LO, SpInv, питание LNB)"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    if m.profile is None:
        return ProgressItem(key=key, title=title, ok=False, hint="Сначала запустите профиль")
    hint = tract_hint(rx_interface(m), m.profile.rx.frequency_khz, link, receive=True)
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def tx_tract_item(m: ModemView, key: str, frequency_khz: int | None, link: Link) -> ProgressItem:
    """Тракт передачи на частоте `frequency_khz` (None — частота передачи ещё не задана)."""
    title = f"«{m.title}»: тракт передачи (LO, SpInv)"
    if not m.has_data or m.config is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    if frequency_khz is None:
        return ProgressItem(key=key, title=title, ok=False, hint="Частота передачи не задана")
    hint = tract_hint(m.config.site.transmit, frequency_khz, link, receive=False)
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


# --- маршрутизация и сохранение -------------------------------------------------------------


def routing_item(key: str, sender: ModemView, receiver: ModemView) -> ProgressItem:
    title = f"SVLAN «{sender.title}» → «{receiver.title}»: TX map = SVLAN RX"
    for modem in (sender, receiver):
        if not modem.has_data or modem.config is None:
            return ProgressItem(key=key, title=title, ok=None, hint=no_data(modem))
    assert sender.config and receiver.config
    sent = {r.svlan for r in sender.config.routes if r.kind == "tx_map" and r.svlan}
    accepted = {r.svlan for r in receiver.config.routes if r.kind == "svlan_rx" and r.svlan}
    if sent & accepted:
        return ProgressItem(key=key, title=title, ok=True)

    def listed(values: set[int]) -> str:
        return ", ".join(str(v) for v in sorted(values)) or "нет"

    hint = (
        f"Add TX map у «{sender.title}»: SVLAN {listed(sent)}; "
        f"Add SVLAN RX у «{receiver.title}»: {listed(accepted)} — нужен общий номер"
    )
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


def saved_item(m: ModemView, key: str) -> ProgressItem:
    title = f"«{m.title}»: конфигурация сохранена"
    if not m.has_data or m.config is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    bank = next((b for b in m.config.config_banks if b.bank == 0), None)
    sequence = bank.sequence if bank else None
    if sequence is not None and m.baseline_sequence is not None and sequence > m.baseline_sequence:
        return ProgressItem(key=key, title=title, ok=True)
    return ProgressItem(
        key=key, title=title, ok=False, hint="После настройки нажмите Save config в меню модема"
    )


# --- итог ------------------------------------------------------------------------------------


def build_progress(
    stages: Sequence[tuple[str, str, int]],
    items: dict[str, list[ProgressItem]],
    owners_of: Callable[[str], list[str]],
    link_stage: str = "link",
) -> PairProgress:
    """Процент — сумма по весам доли выполненных проверок каждого этапа.

    `owners_of(key)` — роли модемов, которых касается проверка (для процента студента).
    """
    for stage_items in items.values():
        for item in stage_items:
            item.owners = owners_of(item.key)
    built = [
        ProgressStage(
            key=key,
            title=title,
            weight=weight,
            passed=sum(1 for item in items[key] if item.ok),
            total=len(items[key]),
            items=items[key],
        )
        for key, title, weight in stages
    ]
    percent = round(sum(stage.weight * stage.passed / stage.total for stage in built))
    current = next((stage for stage in built if not stage.done), None)
    return PairProgress(
        percent=percent,
        stage=current.key if current else "done",
        stage_title=current.title if current else "Занятие выполнено",
        link_up=all(item.ok for item in items[link_stage]),
        stages=built,
    )


class MemberTodo(BaseModel):
    """Проверка модема студента, которая ещё не пройдена: что именно он не доделал."""

    stage: str  # название этапа
    title: str
    hint: str | None = None
    # True — модем не отвечает, проверить нечем; False — проверено, и значение не то.
    no_data: bool = False


def member_todo(progress: PairProgress, roles: Collection[str]) -> list[MemberTodo]:
    """Непройденные проверки модемов студента (те же, по которым считается его процент)."""
    return [
        MemberTodo(stage=stage.title, title=item.title, hint=item.hint, no_data=item.ok is None)
        for stage in progress.stages
        for item in stage.items
        if not item.ok and set(item.owners) & set(roles)
    ]


def member_percent(progress: PairProgress, roles: Collection[str]) -> int:
    """Процент студента: те же этапы и веса, но только проверки его модемов.

    Этапы, где у студента нет своих проверок, не учитываются, остальные веса растягиваются
    до 100 %. Общие проверки (связь, частоты пары, SVLAN) идут в зачёт обоим.
    """
    earned = weight = 0.0
    for stage in progress.stages:
        own = [item for item in stage.items if set(item.owners) & set(roles)]
        if own:
            earned += stage.weight * sum(1 for item in own if item.ok) / len(own)
            weight += stage.weight
    return round(100 * earned / weight) if weight else 0
