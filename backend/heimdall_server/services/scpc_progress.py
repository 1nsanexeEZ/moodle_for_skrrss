"""Этапы лабораторной «связь SCPC точка-точка» и процент выполнения пары.

Правила взяты из учебного пособия (гл. 2, профиль SCPC modem) и сверены с выпиской по модему:
профиль запущен, тракты приёма и передачи настроены, частоты и скорости одного модема совпадают
с приёмом другого и не заняты чужими несущими, передатчики включены, демодуляторы приняли
несущие друг друга, маршрутизация SVLAN согласована, конфигурация сохранена.

Как сравниваются частоты, зависит от того, как соединены модемы (`Link.medium`):
- `bus` — общая шина ПЧ (сумматор/делитель) без LNB и BUC: каждый модем слышит всех, включая
  себя, поэтому у пар должны быть свои частоты;
- `cable` — кабель ПЧ внутри пары: тоже без LNB и BUC, но модем слышит только напарника;
- `satellite` — через BUC, транспондер и LNB: частоты RF, транспондер сдвигает их на
  `translation_khz`, все слышат всех.

Функция чистая: на вход — последние снимки двух модемов и несущие в эфире, на выход — разбор по
этапам. Модем A — первый в паре, B — второй; проверки «A → B» и «B → A» описывают каждое
направление связи.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from heimdall_server.uhp.models import UhpConfig, UhpProfileConfig, UhpRfInterface, UhpStatus

SCPC_MODE = "SCPC modem"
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


StageKey = Literal["profile", "rf", "plan", "tx", "link", "routing", "saved", "done"]


class PairProgress(BaseModel):
    percent: int
    stage: StageKey  # первый невыполненный этап или done
    stage_title: str
    link_up: bool  # связь в обе стороны
    stages: list[ProgressStage]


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
    def profile(self) -> UhpProfileConfig | None:
        return self.config.active_profile if self.config else None


STAGES: tuple[tuple[StageKey, str, int], ...] = (
    ("profile", "Профиль SCPC modem запущен", 15),
    ("rf", "Тракты приёма и передачи настроены", 10),
    ("plan", "Частоты и скорости согласованы", 25),
    ("tx", "Передатчики включены", 10),
    ("link", "Связь поднялась в обе стороны", 25),
    ("routing", "Маршрутизация SVLAN согласована", 10),
    ("saved", "Конфигурация сохранена", 5),
)
STAGE_TITLES: dict[str, str] = {key: title for key, title, _ in STAGES} | {
    "done": "Лабораторная выполнена"
}


def fmt_khz(value: int) -> str:
    return f"{value:,} кГц".replace(",", " ")


def _no_data(modem: ModemView) -> str:
    return f"Нет данных с модема «{modem.title}»: он не отвечает"


def _if_khz(rf_khz: int, lo_khz: int) -> int:
    return abs(rf_khz - lo_khz) if lo_khz else rf_khz


def _bandwidth_khz(symbol_rate_ksps: int, rolloff_percent: int | None) -> int:
    """Полоса несущей DVB-S2: SR × (1 + rolloff)."""
    rolloff = DEFAULT_ROLLOFF_PERCENT if rolloff_percent is None else rolloff_percent
    return round(symbol_rate_ksps * (1 + rolloff / 100))


# --- частоты в точке встречи передатчика и приёмника ---------------------------------------


def _rx_interface(m: ModemView) -> UhpRfInterface:
    assert m.config is not None and m.profile is not None
    site = m.config.site
    return site.rx2 if m.profile.rx.input == "RX-2" else site.rx1


def tx_point(m: ModemView, link: Link) -> int:
    """Где несущая модема оказывается на входе приёмников: ПЧ в кабеле или на шине, а через
    спутник — RF после сдвига транспондера."""
    assert m.config is not None and m.profile is not None
    frequency = m.profile.tx.frequency_khz
    if link.medium == "satellite":
        return frequency - link.translation_khz
    return _if_khz(frequency, m.config.site.transmit.lo_khz)


def rx_point(m: ModemView, link: Link) -> int:
    """Частота, на которую настроен приём, в тех же единицах, что и `tx_point`."""
    assert m.profile is not None
    frequency = m.profile.rx.frequency_khz
    if link.medium == "satellite":
        return frequency
    return _if_khz(frequency, _rx_interface(m).lo_khz)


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
        where = f"пара {self.pair_position}" if self.pair_position else "не в лабораторной"
        return f"«{self.title}» ({where})"


def carrier_of(m: ModemView, link: Link, pair_position: int | None = None) -> Carrier | None:
    """Несущая модема, если передатчик включён и модулятор поднялся, иначе None."""
    profile = m.profile
    if not m.has_data or profile is None or not profile.modulator.tx_on:
        return None
    assert m.status is not None
    if not m.status.modulator.is_up:
        return None
    return Carrier(
        modem_id=m.modem_id,
        title=m.title,
        pair_position=pair_position,
        point_khz=tx_point(m, link),
        bandwidth_khz=_bandwidth_khz(profile.tx.symbol_rate_ksps, profile.tx.rolloff_percent),
    )


# --- проверки одного модема ----------------------------------------------------------------


def _profile_item(m: ModemView, side: str) -> ProgressItem:
    key, title = f"profile_{side}", f"«{m.title}»: профиль SCPC modem в работе"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=_no_data(m))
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


def _rf_check(
    rf: UhpRfInterface, frequency_khz: int, power_name: str, interface: str
) -> str | None:
    """Через спутник: подсказка, если тракт не согласован с LNB или BUC, иначе None."""
    if rf.lo_khz:
        if not rf.power:
            return f"LO {interface} = {fmt_khz(rf.lo_khz)}, но {power_name} выключено (Site setup)"
        inverted = rf.lo_khz > frequency_khz
        if inverted != rf.spectral_inversion:
            where, need = ("выше", "включите") if inverted else ("ниже", "выключите")
            return f"LO {interface} {where} рабочей частоты — {need} SpInv"
    if_khz = _if_khz(frequency_khz, rf.lo_khz)
    if not IF_MIN_KHZ <= if_khz <= IF_MAX_KHZ:
        return f"ПЧ {interface} {fmt_khz(if_khz)} вне 950–2150 МГц: проверьте LO и частоту"
    return None


def _if_rf_check(
    rf: UhpRfInterface, frequency_khz: int, power_name: str, interface: str
) -> str | None:
    """По ПЧ (шина или кабель): LNB и BUC нет — LO = 0, без питания и без инверсии спектра."""
    if rf.lo_khz:
        return (
            f"LO {interface} = {fmt_khz(rf.lo_khz)}: при связи по ПЧ LNB и BUC нет, "
            "задайте LO = 0 (Site setup)"
        )
    if rf.power:
        return (
            f"Выключите {power_name} (Site setup): при связи по ПЧ его некому питать, "
            "а напряжение уходит в кабель"
        )
    if rf.spectral_inversion:
        return f"Снимите SpInv {interface} (Site setup): при LO = 0 спектр не инвертируется"
    if not IF_MIN_KHZ <= frequency_khz <= IF_MAX_KHZ:
        return f"Частота {interface} {fmt_khz(frequency_khz)} вне ПЧ 950–2150 МГц"
    return None


def _rf_items(m: ModemView, side: str, link: Link) -> list[ProgressItem]:
    rx_key, rx_title = f"rf_rx_{side}", f"«{m.title}»: тракт приёма (LO, питание LNB, SpInv)"
    tx_key, tx_title = f"rf_tx_{side}", f"«{m.title}»: тракт передачи (LO, питание BUC, SpInv)"
    profile = m.profile
    if not m.has_data or profile is None or m.config is None:
        hint = _no_data(m) if not m.has_data else "Сначала запустите профиль SCPC modem"
        ok = None if not m.has_data else False
        return [
            ProgressItem(key=rx_key, title=rx_title, ok=ok, hint=hint),
            ProgressItem(key=tx_key, title=tx_title, ok=ok, hint=hint),
        ]
    check = _rf_check if link.medium == "satellite" else _if_rf_check
    rx_hint = check(_rx_interface(m), profile.rx.frequency_khz, "питание LNB", "приёма")
    tx_hint = check(
        m.config.site.transmit, profile.tx.frequency_khz, "питание BUC 24 В", "передачи"
    )
    return [
        ProgressItem(key=rx_key, title=rx_title, ok=rx_hint is None, hint=rx_hint),
        ProgressItem(key=tx_key, title=tx_title, ok=tx_hint is None, hint=tx_hint),
    ]


def _tx_item(m: ModemView, side: str) -> ProgressItem:
    key, title = f"tx_{side}", f"«{m.title}»: передатчик включён"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=_no_data(m))
    assert m.status is not None
    profile = m.profile
    if profile is None or not profile.modulator.tx_on:
        return ProgressItem(key=key, title=title, ok=False, hint="Profiles → Modulator: TX on")
    if not m.status.modulator.is_up:
        hint = "TX on отмечен, но модулятор не поднялся: проверьте частоту передачи и LO"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def _saved_item(m: ModemView, side: str) -> ProgressItem:
    key, title = f"saved_{side}", f"«{m.title}»: конфигурация сохранена"
    if not m.has_data or m.config is None:
        return ProgressItem(key=key, title=title, ok=None, hint=_no_data(m))
    bank = next((b for b in m.config.config_banks if b.bank == 0), None)
    sequence = bank.sequence if bank else None
    if sequence is not None and m.baseline_sequence is not None and sequence > m.baseline_sequence:
        return ProgressItem(key=key, title=title, ok=True)
    return ProgressItem(
        key=key, title=title, ok=False, hint="После настройки нажмите Save config в меню модема"
    )


# --- проверки направления A → B --------------------------------------------------------------


@dataclass(frozen=True)
class Direction:
    sender: ModemView
    receiver: ModemView
    key: str  # ab / ba
    link: Link
    carriers: Sequence[Carrier] = ()

    @property
    def label(self) -> str:
        return f"«{self.sender.title}» → «{self.receiver.title}»"

    def missing(self) -> str | None:
        for modem in (self.sender, self.receiver):
            if not modem.has_data:
                return _no_data(modem)
            if modem.profile is None:
                return f"У «{modem.title}» нет запущенного профиля"
        return None

    def _search_bw(self) -> int:
        assert self.receiver.config is not None
        return self.receiver.config.site.carrier_search_bw_khz

    def frequency_hint(self) -> str | None:
        """None, если передача отправителя попадает в полосу поиска приёмника."""
        assert self.sender.profile and self.receiver.profile
        expected = tx_point(self.sender, self.link)
        received = rx_point(self.receiver, self.link)
        search_bw = self._search_bw()
        if abs(expected - received) <= search_bw:
            return None
        if self.link.medium == "satellite":
            shift = (
                f" (с учётом сдвига {fmt_khz(self.link.translation_khz)})"
                if self.link.translation_khz
                else ""
            )
            return (
                f"TX «{self.sender.title}» {fmt_khz(self.sender.profile.tx.frequency_khz)}{shift} "
                f"ожидается на приёме {fmt_khz(expected)} ± {search_bw} кГц, "
                f"а RX «{self.receiver.title}» {fmt_khz(received)}"
            )
        # По ПЧ сравниваются частоты в кабеле: при LO = 0 это частоты из профиля.
        return (
            f"TX «{self.sender.title}» {fmt_khz(expected)} ожидается на приёме "
            f"± {search_bw} кГц, а RX «{self.receiver.title}» {fmt_khz(received)}"
        )

    def _min_gap_khz(self, carrier: Carrier) -> int:
        """Ближе этого чужая несущая попадает в полосу поиска или перекрывает нужную."""
        assert self.receiver.profile is not None
        wanted = _bandwidth_khz(self.receiver.profile.rx.symbol_rate_ksps, None)
        return math.ceil(self._search_bw() + (carrier.bandwidth_khz + wanted) / 2)

    def conflicts(self) -> list[Carrier]:
        """Чужие несущие у частоты приёма: на общей среде они мешают и могут быть захвачены
        вместо несущей напарника. Собственная передача приёмника тоже считается."""
        if self.link.medium not in SHARED_MEDIA:
            return []
        tuned = rx_point(self.receiver, self.link)
        return [
            carrier
            for carrier in self.carriers
            if carrier.modem_id != self.sender.modem_id
            and abs(carrier.point_khz - tuned) < self._min_gap_khz(carrier)
        ]

    def describe(self, carriers: list[Carrier]) -> str:
        return ", ".join(
            f"сам «{carrier.title}» (собственная передача)"
            if carrier.modem_id == self.receiver.modem_id
            else carrier.label
            for carrier in carriers
        )

    def conflict_hint(self, carriers: list[Carrier]) -> str:
        tuned = rx_point(self.receiver, self.link)
        gap = max(self._min_gap_khz(carrier) for carrier in carriers)
        where = "на общей шине" if self.link.medium == "bus" else "на транспондере"
        return (
            f"На частоте приёма «{self.receiver.title}» ({fmt_khz(tuned)}) передаёт "
            f"{self.describe(carriers)}. {where.capitalize()} у каждой пары свои частоты: "
            f"разнесите несущие не меньше чем на {fmt_khz(gap)}"
        )


def _plan_items(d: Direction) -> list[ProgressItem]:
    freq_key, freq_title = f"freq_{d.key}", f"Частота {d.label}"
    sr_key, sr_title = f"symrate_{d.key}", f"Скорость {d.label}"
    free_key, free_title = f"free_{d.key}", f"Частота приёма «{d.receiver.title}» свободна"
    shared = d.link.medium in SHARED_MEDIA
    keys = [(freq_key, freq_title), (sr_key, sr_title)]
    if shared:
        keys.append((free_key, free_title))
    if missing := d.missing():
        ok = None if not (d.sender.has_data and d.receiver.has_data) else False
        return [ProgressItem(key=key, title=title, ok=ok, hint=missing) for key, title in keys]
    assert d.sender.profile and d.receiver.profile
    freq_hint = d.frequency_hint()
    tx_sr = d.sender.profile.tx.symbol_rate_ksps
    rx_sr = d.receiver.profile.rx.symbol_rate_ksps
    sr_hint = (
        None
        if tx_sr == rx_sr
        else f"SymRate TX «{d.sender.title}» {tx_sr}, RX «{d.receiver.title}» {rx_sr} кСимв/с"
    )
    items = [
        ProgressItem(key=freq_key, title=freq_title, ok=freq_hint is None, hint=freq_hint),
        ProgressItem(key=sr_key, title=sr_title, ok=sr_hint is None, hint=sr_hint),
    ]
    if shared:
        conflicts = d.conflicts()
        free_hint = d.conflict_hint(conflicts) if conflicts else None
        items.append(ProgressItem(key=free_key, title=free_title, ok=not conflicts, hint=free_hint))
    return items


def _link_item(d: Direction) -> ProgressItem:
    key, title = f"link_{d.key}", f"Несущая {d.label} принята"
    if missing := d.missing():
        ok = None if not (d.sender.has_data and d.receiver.has_data) else False
        return ProgressItem(key=key, title=title, ok=ok, hint=missing)
    assert d.receiver.status is not None and d.receiver.profile is not None
    if not d.receiver.profile.rx.demodulator1_enabled:
        hint = f"У «{d.receiver.title}» в TDM/SCPC RX не включён Demodulator 1"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    demodulator = d.receiver.status.demodulator
    if not demodulator.is_up:
        cn = demodulator.cn_db if demodulator.cn_db is not None else 0.0
        hint = f"Демодулятор «{d.receiver.title}» не захватил несущую (C/N {cn:.1f} дБ)"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    if d.frequency_hint() is not None:
        hint = f"«{d.receiver.title}» принимает несущую, но не от «{d.sender.title}»"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    if conflicts := d.conflicts():
        hint = (
            f"«{d.receiver.title}» принимает несущую, но рядом передаёт ещё "
            f"{d.describe(conflicts)}: неясно, чью несущую он поймал"
        )
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def _routing_item(d: Direction) -> ProgressItem:
    key, title = f"svlan_{d.key}", f"SVLAN {d.label}: TX map = SVLAN RX"
    for modem in (d.sender, d.receiver):
        if not modem.has_data or modem.config is None:
            return ProgressItem(key=key, title=title, ok=None, hint=_no_data(modem))
    assert d.sender.config and d.receiver.config
    sent = {r.svlan for r in d.sender.config.routes if r.kind == "tx_map" and r.svlan}
    accepted = {r.svlan for r in d.receiver.config.routes if r.kind == "svlan_rx" and r.svlan}
    if sent & accepted:
        return ProgressItem(key=key, title=title, ok=True)

    def listed(values: set[int]) -> str:
        return ", ".join(str(v) for v in sorted(values)) or "нет"

    hint = (
        f"Add TX map у «{d.sender.title}»: SVLAN {listed(sent)}; "
        f"Add SVLAN RX у «{d.receiver.title}»: {listed(accepted)} — нужен общий номер"
    )
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


# --- итог ------------------------------------------------------------------------------------


def evaluate_pair(
    a: ModemView, b: ModemView, link: Link, carriers: Sequence[Carrier] = ()
) -> PairProgress:
    """Разбор пары по этапам. `carriers` — все несущие в эфире, включая несущие самой пары:
    на общей среде по ним видно, не занята ли частота приёма."""
    ab = Direction(a, b, "ab", link, carriers)
    ba = Direction(b, a, "ba", link, carriers)
    items: dict[StageKey, list[ProgressItem]] = {
        "profile": [_profile_item(a, "a"), _profile_item(b, "b")],
        "rf": [*_rf_items(a, "a", link), *_rf_items(b, "b", link)],
        "plan": [*_plan_items(ab), *_plan_items(ba)],
        "tx": [_tx_item(a, "a"), _tx_item(b, "b")],
        "link": [_link_item(ab), _link_item(ba)],
        "routing": [_routing_item(ab), _routing_item(ba)],
        "saved": [_saved_item(a, "a"), _saved_item(b, "b")],
    }
    stages = [
        ProgressStage(
            key=key,
            title=title,
            weight=weight,
            passed=sum(1 for item in items[key] if item.ok),
            total=len(items[key]),
            items=items[key],
        )
        for key, title, weight in STAGES
    ]
    percent = round(sum(stage.weight * stage.passed / stage.total for stage in stages))
    current = next((stage for stage in stages if not stage.done), None)
    stage_key: StageKey = current.key if current else "done"  # type: ignore[assignment]
    return PairProgress(
        percent=percent,
        stage=stage_key,
        stage_title=STAGE_TITLES[stage_key],
        link_up=all(item.ok for item in items["link"]),
        stages=stages,
    )
