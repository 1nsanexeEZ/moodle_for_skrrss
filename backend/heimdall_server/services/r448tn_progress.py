"""Этапы лабораторной «РМ № 1. Настройка Р-448ТН: С-диапазон, без КА» и процент выполнения пары.

Станции № 1 и № 2 соединены кабелем через сумматор, частоты, адреса и SVLAN каждой станции заданы
заданием пары (PairAssignment: пул по частотному плану, значения правит преподаватель), поэтому
здесь не сравниваются частоты пары и не ищутся несущие в эфире, как у SCPC: каждое поле сверяется
с заданием своей станции. Состояние линка (link_state) показывает ещё, настроена ли рабочая связь
по заданию или на других значениях.

Ключ проверки кончается тем, чьих модемов она касается: _a — станция № 1, _b — станция № 2,
_ab/_ba — направление связи, его настраивают оба (как scpc_owners). C/N сигнала станции
измеряет корреспондент, но регулирует его уровнем передачи сама станция — проверка её.

Значения задания взяты с модемов UHP-20X 3.5 аудитории (tests/fixtures/r448tn_c_station*).
С ноября 2026 на РМ № 1 стоят модемы «UHP ACM S2 SCPC/Hub SW3» с ПО 3.0.28
(tests/fixtures/uhp_sw3_0_28_*). Подсказки называют поля так, как они подписаны в веб-интерфейсе
прошивки модема (`ModemView.variant`), а то, чего у прошивки нет, не проверяется:
- выбор входа RX-1/RX-2 — у 3.0 вход приёма один (Receive), проверяется только у 3.5;
- MODCOD у 3.0 задаётся двумя списками: S2-mode ACM-SF и FEC/MODCOD S2-QP-5/6 — разбор
  приводит их к «SF QPSK 5/6», так что проверка та же;
- самый слабый TX level у 3.0 — 36 (−dBm), у 3.5 — 46: от него зависит подсказка про C/N.
"""

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Annotated, Any, Final

from pydantic import BaseModel, Field, field_validator, model_validator

from heimdall_server.services.modem_checks import (
    LinkState,
    ModemView,
    PairProgress,
    ProgressItem,
    build_progress,
    fmt_khz,
    no_data,
)
from heimdall_server.services.scpc_progress import SCPC_MODE, scpc_owners
from heimdall_server.uhp.models import UhpRoute
from heimdall_server.uhp.variants import modcod_setting

# Общие для обеих станций значения задания.
TX_LO_KHZ: Final = 4_750_000
RX_LO_KHZ: Final = 5_150_000
SEARCH_BW_KHZ: Final = 800
SYMBOL_RATE_KSPS: Final = 690
TX_MODCOD: Final = "SF QPSK 5/6"
RX_INPUT: Final = "RX-1"
CN_MIN_DB: Final = 6.0
CN_MAX_DB: Final = 10.0
# TX level (-dBm) на вкладке Modulator: от 1.0 до UhpVariant.tx_level_max_db (46 у 3.5, 36 у 3.0).
PREFIX: Final = 24


@dataclass(frozen=True)
class StationPlan:
    """Что задано станции: частоты профиля (RF, кГц) и IP routing."""

    number: int
    rx_khz: int
    tx_khz: int
    ip_address: str  # адрес модема в сети станции, /24
    tx_map_network: str  # сеть корреспондента, /24
    tx_map_svlan: int  # свой SVLAN: в него уходят данные корреспонденту
    svlan_rx: int  # SVLAN корреспондента
    pc_address: str  # ПК курсанта, /24; шлюз — адрес модема
    # Адрес модема станции в управляющей сети аудитории: по нему сервер опрашивает модем. Станция
    # № 1 — левый модем РМ № 1, № 2 — правый (миграция 0029).
    server_address: str


STATIONS: Final[dict[int, StationPlan]] = {
    1: StationPlan(
        number=1,
        rx_khz=3_789_366,
        tx_khz=6_111_762,
        ip_address="192.168.29.1",
        tx_map_network="192.168.34.0",
        tx_map_svlan=29,
        svlan_rx=34,
        pc_address="192.168.29.229",
        server_address="10.10.10.101",
    ),
    2: StationPlan(
        number=2,
        rx_khz=3_788_238,
        tx_khz=6_110_634,
        ip_address="192.168.34.1",
        tx_map_network="192.168.29.0",
        tx_map_svlan=34,
        svlan_rx=29,
        pc_address="192.168.34.234",
        server_address="10.10.10.102",
    ),
}

# Частотный план — пул значений по умолчанию. В аудитории может быть несколько рабочих мест РМ № 1
# на общем сумматоре и коммутаторе, поэтому у каждого плана свои частоты и свои подсети. Выбор плана
# подставляет значения пары, а преподаватель может поправить их руками (PairAssignment).
#
# Частоты: обе несущие пары на ПЧ сдвигаются целиком на шаг плана (передача выше, приём ниже — у
# приёма LO выше несущей). План № 1 — исходное задание (STATIONS). Несущие пары на ПЧ: 1 361 762
# (№ 1 → № 2) и 1 360 634 кГц (№ 2 → № 1), разнос 1 128 кГц при полосе ~830 кГц (690 кСимв/с,
# rolloff 20 %); шаг 3 МГц оставляет между парами ~1,9 МГц — больше полосы поиска несущей
# (±800 кГц), так что демодулятор чужую пару не захватит.
FREQUENCY_PLAN_STEP_KHZ: Final = 3_000
# Адреса: третий октет сети станций № 1 и № 2 в каждом плане. От него по правилу исходного задания
# идут адрес модема 192.168.N.1, свой SVLAN N и ПК 192.168.N.(200+N), поэтому N — не больше 54.
PLAN_SUBNETS: Final[tuple[tuple[int, int], ...]] = (
    (29, 34),
    (7, 8),
    (9, 10),
    (11, 12),
    (13, 14),
    (15, 16),
)
FREQUENCY_PLANS: Final = len(PLAN_SUBNETS)


def _ipv4(value: str) -> str:
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ValueError as error:
        raise ValueError(f"Неверный IP-адрес: {value}") from error
    if address.packed[-1] in (0, 255):
        raise ValueError(f"Адрес {address} нельзя назначить узлу: это адрес сети или рассылки")
    return str(address)


def _network_of(address: str) -> ipaddress.IPv4Network:
    return ipaddress.IPv4Network(f"{address}/{PREFIX}", strict=False)


class StationAssignment(BaseModel):
    """Что задано одной станции пары. Частоты — RF из профиля, кГц (в поле модема до 8 цифр)."""

    rx_khz: Annotated[int, Field(ge=1, le=99_999_999)]
    tx_khz: Annotated[int, Field(ge=1, le=99_999_999)]
    ip_address: str  # адрес модема в сети станции, /24
    svlan: Annotated[int, Field(ge=1, le=4094)]  # свой SVLAN: в него уходят данные корреспонденту
    pc_address: str  # ПК курсанта, /24; шлюз — адрес модема

    _valid_ip = field_validator("ip_address", "pc_address")(_ipv4)

    @model_validator(mode="after")
    def _pc_next_to_modem(self) -> "StationAssignment":
        if ipaddress.IPv4Address(self.pc_address) not in _network_of(self.ip_address):
            raise ValueError(f"ПК {self.pc_address} не в сети модема {self.ip_address}/{PREFIX}")
        if self.pc_address == self.ip_address:
            raise ValueError(f"У ПК и модема один адрес: {self.ip_address}")
        return self


class PairAssignment(BaseModel):
    """Задание пары: значения из пула или введённые преподавателем. Сеть TX map и SVLAN RX станции
    не задаются отдельно — это сеть и SVLAN корреспондента, поэтому задание всегда согласовано."""

    station1: StationAssignment
    station2: StationAssignment

    @model_validator(mode="after")
    def _different_networks(self) -> "PairAssignment":
        one, two = self.station1.ip_address, self.station2.ip_address
        if _network_of(one) == _network_of(two):
            raise ValueError(f"У станций пары одна сеть: {one} и {two}")
        return self


def pool_assignment(frequency_plan: int = 1) -> PairAssignment:
    """Значения плана `frequency_plan` (1…FREQUENCY_PLANS) из пула."""
    shift = (frequency_plan - 1) * FREQUENCY_PLAN_STEP_KHZ

    def station(number: int, subnet: int) -> StationAssignment:
        base = STATIONS[number]
        return StationAssignment(
            rx_khz=base.rx_khz - shift,
            tx_khz=base.tx_khz + shift,
            ip_address=f"192.168.{subnet}.1",
            svlan=subnet,
            pc_address=f"192.168.{subnet}.{200 + subnet}",
        )

    first, second = PLAN_SUBNETS[frequency_plan - 1]
    return PairAssignment(station1=station(1, first), station2=station(2, second))


def pair_assignment(frequency_plan: int | None, stored: Mapping[str, Any] | None) -> PairAssignment:
    """Задание пары из базы. Пары, запущенные до ручного ввода, идут по своему плану из пула."""
    if stored:
        return PairAssignment.model_validate(stored)
    return pool_assignment(frequency_plan or 1)


def station_plan(number: int, assignment: PairAssignment | None = None) -> StationPlan:
    """Задание станции `number` (1 или 2) в задании пары; без него — план № 1."""
    assigned = assignment or pool_assignment()
    own, other = (
        (assigned.station1, assigned.station2)
        if number == 1
        else (assigned.station2, assigned.station1)
    )
    return replace(
        STATIONS[number],
        rx_khz=own.rx_khz,
        tx_khz=own.tx_khz,
        ip_address=own.ip_address,
        tx_map_network=str(_network_of(other.ip_address).network_address),
        tx_map_svlan=own.svlan,
        svlan_rx=other.svlan,
        pc_address=own.pc_address,
    )


def default_frequency_plan(pair_position: int) -> int:
    """План по умолчанию: по номеру пары, дальше по кругу."""
    return (pair_position - 1) % FREQUENCY_PLANS + 1


STAGES: tuple[tuple[str, str, int], ...] = (
    ("site", "Site setup: тракты С-диапазона", 20),
    ("profile", "Профиль SCPC modem по радиоданным", 30),
    ("link", "Связь поднялась в обе стороны", 20),
    ("level", f"C/N у корреспондента {CN_MIN_DB:.0f}–{CN_MAX_DB:.0f} дБ", 10),
    ("routing", "IP routing по схеме", 20),
)

NO_PROFILE = "Нет запущенного профиля: Profiles → профиль 1 → Basic: SCPC modem, Valid, Autorun"


def _digits(value: int) -> str:
    """Как вписывать в поле модема: одними цифрами."""
    return str(value)


def _item(key: str, title: str, hint: str | None) -> ProgressItem:
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _first(*hints: str | None) -> str | None:
    return next((hint for hint in hints if hint is not None), None)


# --- Site setup ------------------------------------------------------------------------------


def site_items(m: ModemView, side: str) -> list[ProgressItem]:
    # Строка приёма в Site setup: «Rx1» у 3.5, «Receive» у 3.0 (вход один).
    rx_row = m.variant.site_rx_row
    keys = [
        (f"tx_lo_{side}", f"«{m.title}»: Transmit LO {fmt_khz(TX_LO_KHZ)}, без SpInv"),
        (f"rx_lo_{side}", f"«{m.title}»: {rx_row} LO {fmt_khz(RX_LO_KHZ)}, SpInv"),
        (f"power_{side}", f"«{m.title}»: питание LNB включено, BUC выключено"),
        (f"ref10_{side}", f"«{m.title}»: опорная 10 МГц на Transmit, на {rx_row} нет"),
        (f"search_{side}", f"«{m.title}»: Carrier search bw {SEARCH_BW_KHZ} кГц"),
    ]
    if not m.has_data or m.config is None:
        return [ProgressItem(key=key, title=title, ok=None, hint=no_data(m)) for key, title in keys]
    site = m.config.site
    rx1, transmit = site.rx1, site.transmit
    tx_lo = _first(
        None
        if transmit.lo_khz == TX_LO_KHZ
        else f"Site setup → Transmit: LO {_digits(TX_LO_KHZ)} (сейчас {_digits(transmit.lo_khz)})",
        "Site setup → Transmit: снимите SpInv" if transmit.spectral_inversion else None,
    )
    rx_lo = _first(
        None
        if rx1.lo_khz == RX_LO_KHZ
        else f"Site setup → {rx_row}: LO {_digits(RX_LO_KHZ)} (сейчас {_digits(rx1.lo_khz)})",
        None if rx1.spectral_inversion else f"Site setup → {rx_row}: отметьте SpInv",
    )
    # Питание LNB по заданию подаётся, BUC — нет.
    power = _first(
        None if rx1.power else f"Site setup → {rx_row}: отметьте Power (питание LNB)",
        "Site setup → Transmit: снимите Power (питание BUC)" if transmit.power else None,
    )
    # Опорная 10 МГц — как на эталонных модемах аудитории: на BUC (Transmit) подаётся, на LNB — нет.
    ref10 = _first(
        f"Site setup → {rx_row}: снимите 10MHz" if rx1.ref_10mhz else None,
        None if transmit.ref_10mhz else "Site setup → Transmit: отметьте 10MHz",
    )
    search = (
        None
        if site.carrier_search_bw_khz == SEARCH_BW_KHZ
        else (
            f"Site setup → Carrier search bw: {SEARCH_BW_KHZ} (сейчас {site.carrier_search_bw_khz})"
        )
    )
    return [
        _item(key, title, hint)
        for (key, title), hint in zip(keys, (tx_lo, rx_lo, power, ref10, search), strict=True)
    ]


# --- профиль ---------------------------------------------------------------------------------


def _running_hint(m: ModemView) -> str | None:
    assert m.status is not None
    profile, unit = m.profile, m.status.unit
    if profile is None or profile.mode == "none":
        return NO_PROFILE
    if profile.mode != SCPC_MODE:
        return f"Profiles → Basic: режим «{profile.mode}», нужен SCPC modem"
    if not (profile.valid and profile.autorun):
        return "Profiles → Basic: отметьте Valid и Autorun, иначе профиль не запустится"
    if unit.mode != SCPC_MODE or unit.state != "Operation":
        return f"Профиль не в работе: {unit.mode}, State {unit.state} — запустите профиль"
    return None


def _rx_hint(m: ModemView, plan: StationPlan) -> str | None:
    assert m.profile is not None
    rx = m.profile.rx
    where = "Profiles → TDM/SCPC RX"
    # input None — выбора входа у прошивки нет (3.0: один вход Receive), проверять нечего.
    wrong_input = rx.input is not None and rx.input != RX_INPUT
    return _first(
        None if rx.demodulator1_enabled else f"{where}: включите {m.variant.rx_enable_label}",
        f"{where}: Input select {RX_INPUT} (сейчас {rx.input})" if wrong_input else None,
        None
        if rx.frequency_khz == plan.rx_khz
        else (f"{where}: Frequency {_digits(plan.rx_khz)} (сейчас {_digits(rx.frequency_khz)})"),
        None
        if rx.symbol_rate_ksps == SYMBOL_RATE_KSPS
        else f"{where}: SymRate {SYMBOL_RATE_KSPS} (сейчас {rx.symbol_rate_ksps})",
    )


def _tx_hint(m: ModemView, plan: StationPlan) -> str | None:
    assert m.profile is not None
    tx = m.profile.tx
    if tx is None:
        return f"В профиле нет передачи: режим «{m.profile.mode}», нужен SCPC modem"
    where = "Profiles → TDM/SCPC TX"
    return _first(
        None
        if tx.frequency_khz == plan.tx_khz
        else (f"{where}: Frequency {_digits(plan.tx_khz)} (сейчас {_digits(tx.frequency_khz)})"),
        None
        if tx.symbol_rate_ksps == SYMBOL_RATE_KSPS
        else f"{where}: SymRate {SYMBOL_RATE_KSPS} (сейчас {tx.symbol_rate_ksps})",
        None
        if tx.modcod == TX_MODCOD
        else f"{where}: {modcod_setting(m.variant, TX_MODCOD)} (сейчас {tx.modcod})",
    )


def _adaptive_hint(m: ModemView) -> str | None:
    """TLC и ACM не включены. None в снимке — вкладку не читали: не штрафуем."""
    assert m.profile is not None
    acm_tab = m.variant.acm_tab
    return _first(
        "Profiles → TLC: снимите галку TLC enable" if m.profile.tlc_enabled else None,
        f"Profiles → {acm_tab}: снимите галку ACM enable" if m.profile.acm_enabled else None,
    )


def _txon_hint(m: ModemView) -> str | None:
    assert m.profile is not None and m.status is not None
    modulator = m.profile.modulator
    if modulator is None or not modulator.tx_on:
        return "Profiles → Modulator: отметьте TX on"
    if not m.status.modulator.is_up:
        return "TX on отмечен, но модулятор не поднялся: проверьте TDM/SCPC TX и Transmit LO"
    return None


def _profile_items(m: ModemView, side: str, plan: StationPlan) -> list[ProgressItem]:
    keys = [
        (f"running_{side}", f"«{m.title}»: профиль SCPC modem в работе"),
        (f"rx_{side}", f"«{m.title}»: приём {fmt_khz(plan.rx_khz)}, {SYMBOL_RATE_KSPS} кСимв/с"),
        (f"tx_{side}", f"«{m.title}»: передача {fmt_khz(plan.tx_khz)}, {TX_MODCOD}"),
        (f"adaptive_{side}", f"«{m.title}»: TLC и {m.variant.acm_tab} не включены"),
        (f"txon_{side}", f"«{m.title}»: передатчик включён (TX on)"),
    ]
    if not m.has_data:
        return [ProgressItem(key=key, title=title, ok=None, hint=no_data(m)) for key, title in keys]
    running = _running_hint(m)
    if m.profile is None:
        return [_item(key, title, running or NO_PROFILE) for key, title in keys]
    hints = (running, _rx_hint(m, plan), _tx_hint(m, plan), _adaptive_hint(m), _txon_hint(m))
    return [_item(key, title, hint) for (key, title), hint in zip(keys, hints, strict=True)]


# --- связь и уровень -------------------------------------------------------------------------


def _link_item(sender: ModemView, receiver: ModemView, key: str) -> ProgressItem:
    title = f"Несущая «{sender.title}» → «{receiver.title}» принята"
    for modem in (sender, receiver):
        if not modem.has_data:
            return ProgressItem(key=key, title=title, ok=None, hint=no_data(modem))
    assert sender.status is not None and receiver.status is not None
    if not sender.status.modulator.is_up:
        hint = f"Модулятор «{sender.title}» не передаёт: Profiles → Modulator: TX on"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    demodulator = receiver.status.demodulator
    if not demodulator.is_up:
        cn = demodulator.cn_db if demodulator.cn_db is not None else 0.0
        hint = (
            f"Демодулятор «{receiver.title}» не захватил несущую (C/N {cn:.1f} дБ): сверьте "
            f"TX «{sender.title}» и RX «{receiver.title}» с заданием, LO в Site setup"
        )
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    return ProgressItem(key=key, title=title, ok=True)


def _level_item(sender: ModemView, receiver: ModemView, key: str) -> ProgressItem:
    """C/N сигнала `sender` на демодуляторе `receiver`: регулирует его TX level отправителя."""
    title = f"C/N «{sender.title}» у «{receiver.title}» {CN_MIN_DB:.0f}–{CN_MAX_DB:.0f} дБ"
    for modem in (sender, receiver):
        if not modem.has_data:
            return ProgressItem(key=key, title=title, ok=None, hint=no_data(modem))
    assert sender.status is not None and receiver.status is not None
    demodulator = receiver.status.demodulator
    if not demodulator.is_up or demodulator.cn_db is None:
        hint = f"Сначала связь: демодулятор «{receiver.title}» не принимает «{sender.title}»"
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    cn = demodulator.cn_db
    if CN_MIN_DB <= cn <= CN_MAX_DB:
        return ProgressItem(key=key, title=title, ok=True)
    modulator = sender.profile.modulator if sender.profile else None
    now = f", сейчас {-modulator.tx_level_dbm:g}" if modulator is not None else ""
    weakest = sender.variant.tx_level_max_db
    if cn > CN_MAX_DB and modulator is not None and -modulator.tx_level_dbm >= weakest:
        hint = (
            f"C/N у «{receiver.title}» {cn:.1f} дБ при самом малом уровне «{sender.title}» "
            f"(TX level {weakest:g}): ниже не опустить — обратитесь к преподавателю"
        )
        return ProgressItem(key=key, title=title, ok=False, hint=hint)
    if cn > CN_MAX_DB:
        turn = "уменьшите уровень передачи — увеличьте число в TX level (-dBm)"
    else:
        turn = "увеличьте уровень передачи — уменьшите число в TX level (-dBm)"
    hint = (
        f"C/N у «{receiver.title}» {cn:.1f} дБ, нужно {CN_MIN_DB:.0f}–{CN_MAX_DB:.0f}: "
        f"у «{sender.title}» Profiles → Modulator: {turn}{now}"
    )
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


# --- IP routing ------------------------------------------------------------------------------


def _network(value: str) -> str:
    """«192.168.29.1 /24» → «192.168.29.1/24»: в таблице маршрутов маска через пробел."""
    return "".join(value.split())


def _routes(m: ModemView, kind: str) -> list[UhpRoute]:
    assert m.config is not None
    return [route for route in m.config.routes if route.kind == kind]


def _ip_hint(m: ModemView, plan: StationPlan) -> str | None:
    want = f"{plan.ip_address}/{PREFIX}"
    present = [_network(route.network) for route in _routes(m, "ip_address")]
    if want in present:
        return None
    return (
        f"IP routing → Add IP address: {plan.ip_address} /{PREFIX} "
        f"(сейчас: {', '.join(present) or 'нет адресов'})"
    )


def _txmap_hint(m: ModemView, plan: StationPlan) -> str | None:
    want = f"{plan.tx_map_network}/{PREFIX}"
    maps = [route for route in _routes(m, "tx_map") if _network(route.network) == want]
    if any(route.svlan == plan.tx_map_svlan for route in maps):
        return None
    if maps:
        svlans = ", ".join(str(route.svlan) for route in maps)
        return f"IP routing: TX map {want} идёт в SVLAN {svlans}, нужен SVLAN {plan.tx_map_svlan}"
    return (
        f"IP routing → Add TX map: сеть {plan.tx_map_network} /{PREFIX}, SVLAN {plan.tx_map_svlan}"
    )


def _svlan_rx_hint(m: ModemView, plan: StationPlan) -> str | None:
    present = sorted({route.svlan for route in _routes(m, "svlan_rx") if route.svlan})
    if plan.svlan_rx in present:
        return None
    listed = ", ".join(str(svlan) for svlan in present) or "нет"
    return f"IP routing → Add SVLAN RX: {plan.svlan_rx} (сейчас: {listed})"


def _routing_items(m: ModemView, side: str, plan: StationPlan) -> list[ProgressItem]:
    keys = [
        (f"ip_{side}", f"«{m.title}»: IP address {plan.ip_address} /{PREFIX}"),
        (
            f"txmap_{side}",
            f"«{m.title}»: TX map {plan.tx_map_network} /{PREFIX} → SVLAN {plan.tx_map_svlan}",
        ),
        (f"svlanrx_{side}", f"«{m.title}»: SVLAN RX {plan.svlan_rx}"),
    ]
    if not m.has_data or m.config is None:
        return [ProgressItem(key=key, title=title, ok=None, hint=no_data(m)) for key, title in keys]
    hints = (_ip_hint(m, plan), _txmap_hint(m, plan), _svlan_rx_hint(m, plan))
    return [_item(key, title, hint) for (key, title), hint in zip(keys, hints, strict=True)]


# --- состояние линка -------------------------------------------------------------------------


def _tx_map_reaches(sender: ModemView, receiver: ModemView) -> bool:
    """TX map `sender` ведёт в сеть `receiver`, и `receiver` принимает этот SVLAN."""
    addresses = []
    for route in _routes(receiver, "ip_address"):
        try:
            addresses.append(ipaddress.IPv4Interface(_network(route.network)).ip)
        except ValueError:
            continue
    accepted = {route.svlan for route in _routes(receiver, "svlan_rx") if route.svlan}
    for route in _routes(sender, "tx_map"):
        try:
            network = ipaddress.IPv4Network(_network(route.network), strict=False)
        except ValueError:
            continue
        if route.svlan in accepted and any(address in network for address in addresses):
            return True
    return False


def _link_state(
    s1: ModemView, s2: ModemView, link_up: bool, items: dict[str, list[ProgressItem]]
) -> LinkState | None:
    """Линк сверяется не только с заданием, но и между самими станциями: пара может настроить
    рабочую связь на других частотах и адресах, и преподаватель должен это видеть."""
    if not link_up:
        return None
    radio = [item for item in items["profile"] if item.key.startswith(("rx_", "tx_"))]
    if all(item.ok for item in [*radio, *items["routing"]]):
        return "task"
    if _tx_map_reaches(s1, s2) and _tx_map_reaches(s2, s1):
        return "off_task"
    return "carrier"


# --- итог ------------------------------------------------------------------------------------


def evaluate_r448tn(
    s1: ModemView, s2: ModemView, assignment: PairAssignment | None = None
) -> PairProgress:
    """Разбор пары: `s1` — модем станции № 1 (роль a), `s2` — станции № 2 (роль b)."""
    plan1, plan2 = station_plan(1, assignment), station_plan(2, assignment)
    items: dict[str, list[ProgressItem]] = {
        "site": [*site_items(s1, "a"), *site_items(s2, "b")],
        "profile": [*_profile_items(s1, "a", plan1), *_profile_items(s2, "b", plan2)],
        "link": [_link_item(s1, s2, "link_ab"), _link_item(s2, s1, "link_ba")],
        "level": [_level_item(s1, s2, "cn_a"), _level_item(s2, s1, "cn_b")],
        "routing": [*_routing_items(s1, "a", plan1), *_routing_items(s2, "b", plan2)],
    }
    progress = build_progress(STAGES, items, scpc_owners)
    progress.link_state = _link_state(s1, s2, progress.link_up, items)
    return progress
