"""Этапы лабораторной «РМ № 3. Звезда»: группа из 4 модемов и процент выполнения.

    центр (MF hub) ──прямой канал TDM──▶ станции № 1–3 (Star station)
    станции № 1–3 ──обратные каналы TDMA──▶ центр

Один обучающийся настраивает центр, другой — все три станции, по модему на компьютер. Значения
задания собраны в Rm3Plan, правила проверки от них не зависят. План № 1 снят с настроенного
рабочего места 2026-11-09 (tests/fixtures/rm3_*, CEL-20X 3.8.1.40). Частоты, адреса и SVLAN —
задание группы (Rm3Assignment): выбор частотного плана подставляет его значения, преподаватель может
их поправить.

Какими проверками это отличается от РМ № 2. Станции передают в каналах, заданных на вкладке TDMA RF
центра, поэтому вкладки TX у станции нет. На центре дополнительно требуется разрешённый список
Network → Stations размером 10 с включёнными SN всех трёх станций. Питание Rx1 и служебные адреса
(192.168.222.222, 10.0.0.x, адрес опроса: в аудитории 10.10.10.x, на эталонах 10.215.17.x)
различаются и не проверяются.

C/N смотрится в обе стороны и у каждой стороны своя норма (CN_*). Что на центре показывает
Demodulator-1, то приём собственного прямого канала, а не станций: станции на центре видны только на
странице Network → Stations, строка ищется по номеру, который сообщает сама станция. Уровень держит
TLC, поэтому Desired C/N на вкладке TLC проверяется попаданием в норму, а не точным значением:
именно этими полями обучающийся приводит C/N к норме.
"""

import ipaddress
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Annotated, Any, Final

from pydantic import BaseModel, Field, field_validator, model_validator

from heimdall_server.services.dama_progress import station_serial
from heimdall_server.services.modem_checks import (
    IF_MAX_KHZ,
    IF_MIN_KHZ,
    ModemView,
    PairProgress,
    ProgressItem,
    build_progress,
    no_data,
)
from heimdall_server.uhp.models import UhpRfInterface

TOPOLOGY: Final = "star"
PREFIX: Final = 24

# Нормы C/N, дБ. Обратный канал каждой станции на центре и прямой канал центра на станции.
CN_ON_HUB_MIN_DB: Final = 6.0
CN_ON_HUB_MAX_DB: Final = 10.0
CN_ON_STATION_MIN_DB: Final = 10.0
CN_ON_STATION_MAX_DB: Final = 16.0
CN_ON_HUB_RANGE: Final = f"{CN_ON_HUB_MIN_DB:.0f}–{CN_ON_HUB_MAX_DB:.0f} дБ"
CN_ON_STATION_RANGE: Final = f"{CN_ON_STATION_MIN_DB:.0f}–{CN_ON_STATION_MAX_DB:.0f} дБ"


@dataclass(frozen=True)
class Rm3Role:
    """Роль модема в группе."""

    key: str  # значение ModemRole и владелец проверок
    title: str
    mode: str  # режим профиля в списке Mode на вкладке Basic
    station_number: int = 0  # 1–3 у станций (и номер ПК), у центра 0


HUB: Final = Rm3Role("rm3_hub", "HUB", "MF hub")
STATIONS: Final[tuple[Rm3Role, ...]] = (
    Rm3Role("rm3_station1", "Star Station № 1", "Star station", 1),
    Rm3Role("rm3_station2", "Star Station № 2", "Star station", 2),
    Rm3Role("rm3_station3", "Star Station № 3", "Star station", 3),
)
ROLES: Final[tuple[Rm3Role, ...]] = (HUB, *STATIONS)


def seating_error(student_of_role: Mapping[str | None, int | None]) -> str | None:
    """Что не так с рассадкой группы: центр ведёт один обучающийся, все станции — другой."""
    hub = student_of_role.get(HUB.key)
    stations = {student_of_role.get(role.key) for role in STATIONS}
    if hub is None or None in stations:
        return "В группе РМ № 3 два обучающегося: один ведёт центр, другой — все три станции"
    if len(stations) > 1:
        return "В группе РМ № 3 все три станции ведёт один обучающийся"
    if hub in stations:
        return "В группе РМ № 3 центр и станции ведут разные обучающиеся"
    return None


def roles_of(stored: Sequence[str | None]) -> list[Rm3Role]:
    """Роль каждого модема группы: как сохранена, а если состав неполный — по порядку в группе."""
    by_key = {role.key: role for role in ROLES}
    if sorted(str(key) for key in stored) == sorted(by_key):
        return [by_key[str(key)] for key in stored]
    return list(ROLES[: len(stored)])


# --- задание группы ------------------------------------------------------------------------------

# Гетеродины трактов Ku-диапазона, у всех планов одни. На ПЧ несущая — RF − LO, у приёма и передачи.
RX_LO_KHZ: Final = 10_000_000
TX_LO_KHZ: Final = 12_800_000


@dataclass(frozen=True)
class TdmaChannel:
    number: int
    rx_khz: int
    tx_khz: int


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


Khz = Annotated[int, Field(ge=1, le=99_999_999)]
Svlan = Annotated[int, Field(ge=1, le=4094)]


class Rm3Carrier(BaseModel):
    """Несущая: RF приёма и передачи, кГц. На ПЧ это одна частота, если TX − RX = TX LO − RX LO."""

    rx_khz: Khz
    tx_khz: Khz

    @model_validator(mode="after")
    def _inside_modem_range(self) -> "Rm3Carrier":
        for name, value, lo in (("RX", self.rx_khz, RX_LO_KHZ), ("TX", self.tx_khz, TX_LO_KHZ)):
            if not IF_MIN_KHZ <= value - lo <= IF_MAX_KHZ:
                raise ValueError(
                    f"{name} {value} кГц вне диапазона модема: при LO {lo} кГц на ПЧ нужно "
                    f"{IF_MIN_KHZ // 1000}–{IF_MAX_KHZ // 1000} МГц"
                )
        return self


class Rm3Node(BaseModel):
    """Модем группы: адрес /24, свой SVLAN (в него модем отправляет данные) и ПК обучающегося."""

    ip_address: str
    svlan: Svlan
    pc_address: str  # ПК обучающегося, /24; шлюз — адрес модема

    _valid_ip = field_validator("ip_address", "pc_address")(_ipv4)

    @model_validator(mode="after")
    def _pc_next_to_modem(self) -> "Rm3Node":
        if ipaddress.IPv4Address(self.pc_address) not in _network_of(self.ip_address):
            raise ValueError(f"ПК {self.pc_address} не в сети модема {self.ip_address}/{PREFIX}")
        if self.pc_address == self.ip_address:
            raise ValueError(f"У ПК и модема один адрес: {self.ip_address}")
        return self


class Rm3Assignment(BaseModel):
    """Задание группы: значения частотного плана или введённые преподавателем. Сети TX map и
    SVLAN RX не задаются отдельно — они следуют из сетей и SVLAN других модемов, поэтому задание
    всегда согласовано. Остальное (LO, SymRate, MODCOD, TDMA prot, уровни) у всех планов одно."""

    forward: Rm3Carrier  # прямой канал: TX центра и RX всех модемов группы
    tdma1: Rm3Carrier  # каналы TDMA 1 и 2 на вкладке TDMA RF центра
    tdma2: Rm3Carrier
    hub: Rm3Node
    station1: Rm3Node
    station2: Rm3Node
    station3: Rm3Node

    @model_validator(mode="after")
    def _consistent(self) -> "Rm3Assignment":
        nodes = (self.hub, self.station1, self.station2, self.station3)
        networks = [_network_of(node.ip_address) for node in nodes]
        if len(set(networks)) != len(networks):
            raise ValueError("У центра и станций должны быть разные сети")
        svlans = [node.svlan for node in nodes]
        if len(set(svlans)) != len(svlans):
            raise ValueError("У центра и станций должны быть разные SVLAN")
        if self.tdma1 == self.tdma2:
            raise ValueError("У каналов TDMA 1 и 2 одни частоты, нужны разные")
        return self


@dataclass(frozen=True)
class Rm3Plan:
    """Все значения задания группы: общие для всех планов и взятые из задания (Rm3Assignment)."""

    rx_lo_khz: int
    tx_lo_khz: int
    search_bw_khz: int
    rx_input: str
    forward_rx_khz: int
    forward_tx_khz: int
    forward_symbol_rate_ksps: int
    forward_modcod: str
    forward_rolloff_percent: int
    hub_tx_level_db: int
    station_tx_level_db: int
    hub_tlc_max_level_db: int
    station_tlc_max_level_db: int
    # Значения, с которых обучающийся начинает; норма — CN_ON_*.
    hub_desired_cn_db: float
    stations_desired_cn_db: float
    tdma_symbol_rate_ksps: int
    tdma_modcod: str
    tdma_channels: tuple[TdmaChannel, ...]
    tdma_inroute_number: int
    tdma_frame_length: int
    tdma_slot_size: int
    tdma_stations: int
    tdma_acm_modcods: tuple[str, ...]
    # Модемы центра и станций № 1–3.
    hub: Rm3Node
    stations: tuple[Rm3Node, ...]


def _node(subnet: int) -> Rm3Node:
    """Модем по правилу эталона: адрес 192.168.N.1, SVLAN N, ПК 192.168.N.2."""
    return Rm3Node(ip_address=f"192.168.{subnet}.1", svlan=subnet, pc_address=f"192.168.{subnet}.2")


# План № 1. Снят с настроенного рабочего места (tests/fixtures/rm3_*). Отличие одно: на эталоне у
# станции № 3 сеть 192.168.4.0/24 и SVLAN 4, но они заняты планом № 1 РМ № 2, а занятия идут
# одновременно.
REFERENCE_PLAN: Final = Rm3Plan(
    rx_lo_khz=RX_LO_KHZ,
    tx_lo_khz=TX_LO_KHZ,
    search_bw_khz=1_800,
    rx_input="RX-1",
    forward_rx_khz=11_350_000,
    forward_tx_khz=14_150_000,
    forward_symbol_rate_ksps=8_300,
    forward_modcod="SF QPSK 1/4",
    forward_rolloff_percent=20,
    hub_tx_level_db=20,
    station_tx_level_db=25,
    hub_tlc_max_level_db=10,
    station_tlc_max_level_db=15,
    hub_desired_cn_db=7.5,
    stations_desired_cn_db=13.0,
    tdma_symbol_rate_ksps=690,
    tdma_modcod="QPSK 5/6",
    tdma_channels=(
        TdmaChannel(1, rx_khz=11_355_394, tx_khz=14_155_394),
        TdmaChannel(2, rx_khz=11_356_222, tx_khz=14_156_222),
    ),
    tdma_inroute_number=1,
    tdma_frame_length=64,
    tdma_slot_size=8,
    tdma_stations=10,
    tdma_acm_modcods=("QPSK 1/2", "QPSK 2/3", "QPSK 3/4", "QPSK 5/6"),
    hub=_node(1),
    stations=(_node(2), _node(3), _node(33)),
)


# Частотный план № 1 — задание группы по умолчанию (REFERENCE_PLAN). РМ № 1, № 2 и № 3 стоят на
# одной шине ПЧ и работают одновременно. Занятая полоса несущей — SymRate × (1 + rolloff), rolloff
# 20 % (у каналов TDMA галка Rolloff 5% снята): прямой канал 8300 кСимв/с — 9 960 кГц, канал TDMA
# 690 кСимв/с — 828 кГц. План № 1 занимает 1 345 020–1 356 636 кГц: прямой канал с центром
# 1 350 000 и вплотную к нему каналы TDMA 1 355 394 и 1 356 222. Выше — РМ № 2 (1 356 636–1 365 936)
# и между его несущими РМ № 1 (1 360 220–1 362 176 кГц). Другие планы преподаватель создаёт сам
# (services/frequency_plans.py).
def default_assignment() -> Rm3Assignment:
    """Частотный план № 1: задание группы по умолчанию."""
    plan = REFERENCE_PLAN
    first, second = plan.tdma_channels
    hub, station1, station2, station3 = (_node(net) for net in (1, 2, 3, 33))
    return Rm3Assignment(
        forward=Rm3Carrier(rx_khz=plan.forward_rx_khz, tx_khz=plan.forward_tx_khz),
        tdma1=Rm3Carrier(rx_khz=first.rx_khz, tx_khz=first.tx_khz),
        tdma2=Rm3Carrier(rx_khz=second.rx_khz, tx_khz=second.tx_khz),
        hub=hub,
        station1=station1,
        station2=station2,
        station3=station3,
    )


def group_assignment(stored: Mapping[str, Any] | None) -> Rm3Assignment:
    """Задание группы из базы; без него (группы, запущенные до хранения задания) — план № 1."""
    if stored:
        return Rm3Assignment.model_validate(stored)
    return default_assignment()


def assigned_plan(assignment: Rm3Assignment) -> Rm3Plan:
    """Все значения задания: общие — как у плана № 1, частоты и адреса — из задания группы."""
    return replace(
        REFERENCE_PLAN,
        forward_rx_khz=assignment.forward.rx_khz,
        forward_tx_khz=assignment.forward.tx_khz,
        tdma_channels=(
            TdmaChannel(1, rx_khz=assignment.tdma1.rx_khz, tx_khz=assignment.tdma1.tx_khz),
            TdmaChannel(2, rx_khz=assignment.tdma2.rx_khz, tx_khz=assignment.tdma2.tx_khz),
        ),
        hub=assignment.hub,
        stations=(assignment.station1, assignment.station2, assignment.station3),
    )


def if_bands(plan: Rm3Plan) -> list[tuple[int, int]]:
    """Полосы несущих группы на ПЧ, кГц: SymRate × (1 + rolloff) вокруг центра. Со стороны передачи
    и со стороны приёма: если частоты задания не сходятся, это разные места на шине."""

    def band(center: int, symbol_rate_ksps: int) -> tuple[int, int]:
        half = symbol_rate_ksps * (100 + plan.forward_rolloff_percent) // 200
        return center - half, center + half

    forward, tdma = plan.forward_symbol_rate_ksps, plan.tdma_symbol_rate_ksps
    return [
        band(plan.forward_tx_khz - plan.tx_lo_khz, forward),
        band(plan.forward_rx_khz - plan.rx_lo_khz, forward),
        *(band(channel.tx_khz - plan.tx_lo_khz, tdma) for channel in plan.tdma_channels),
        *(band(channel.rx_khz - plan.rx_lo_khz, tdma) for channel in plan.tdma_channels),
    ]


@dataclass(frozen=True)
class RoleValues:
    """Что задание требует от модема роли."""

    ip_address: str
    tx_maps: tuple[tuple[str, int], ...]  # (сеть, SVLAN)
    svlan_rx: tuple[int, ...]
    tx_level_db: int
    tlc_max_level_db: int
    pc_address: str
    gateway: str
    ping_targets: tuple[str, ...]  # адреса ПК других сторон


def _network(node: Rm3Node) -> str:
    return str(_network_of(node.ip_address).network_address)


def role_values(role: Rm3Role, plan: Rm3Plan = REFERENCE_PLAN) -> RoleValues:
    hub = plan.hub
    if role is HUB:
        return RoleValues(
            ip_address=hub.ip_address,
            tx_maps=tuple((_network(station), hub.svlan) for station in plan.stations),
            svlan_rx=tuple(station.svlan for station in plan.stations),
            tx_level_db=plan.hub_tx_level_db,
            tlc_max_level_db=plan.hub_tlc_max_level_db,
            pc_address=hub.pc_address,
            gateway=hub.ip_address,
            ping_targets=tuple(station.pc_address for station in plan.stations),
        )
    # Физическим станциям № 1–3 соответствуют узлы плана station3, station2, station1.
    station = plan.stations[-role.station_number]
    return RoleValues(
        ip_address=station.ip_address,
        tx_maps=((_network(hub), station.svlan),),
        svlan_rx=(hub.svlan,),
        tx_level_db=plan.station_tx_level_db,
        tlc_max_level_db=plan.station_tlc_max_level_db,
        pc_address=station.pc_address,
        gateway=station.ip_address,
        ping_targets=(hub.pc_address,),
    )


# --- этапы ---------------------------------------------------------------------------------------

# Модем отвечает сам по себе, без работы обучающегося, поэтому вес 0: иначе на старте всегда был бы
# процент. Но этап обязателен: пока он не закрыт, группа не выполнена (evaluate_rm3 не даёт 100 %).
STATION_TABLE_SIZE: Final = 10

STAGES: Final[tuple[tuple[str, str, int], ...]] = (
    ("online", "Модемы группы отвечают", 0),
    ("site", "Site setup: тракты и полоса поиска", 12),
    ("profile", "Профили группы запущены", 12),
    ("radio", "Приём всех модемов и прямой канал центра", 16),
    ("tdma", "Настройка TDMA на центре", 12),
    ("tlc", "TLC и передатчики (TX on)", 12),
    ("link", "Связь поднялась: центр и станции в работе", 14),
    (
        "level",
        f"C/N: станции на центре {CN_ON_HUB_RANGE}, центр на станциях {CN_ON_STATION_RANGE}",
        6,
    ),
    ("routing", "IP routing по схеме", 12),
    ("stations", "Станции внесены в разрешённый список центра", 4),
)

# C/N зависит от настроек TLC на центре, а измеряется у приёмника: проверки на двоих.
_OWNERS: Final[Mapping[str, list[str]]] = {
    **{f"cn_hub_{role.key}": [HUB.key, role.key] for role in STATIONS},
    **{f"cn_{role.key}": [HUB.key, role.key] for role in STATIONS},
}


def rm3_owners(key: str) -> list[str]:
    """Чьих модемов касается проверка: кроме C/N, ключ кончается ролью модема."""
    return _OWNERS.get(key) or [role.key for role in ROLES if key.endswith(role.key)]


def _item(key: str, title: str, hint: str | None) -> ProgressItem:
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _unknown(key: str, title: str, modem: ModemView) -> ProgressItem:
    return ProgressItem(key=key, title=title, ok=None, hint=no_data(modem))


def _first(*hints: str | None) -> str | None:
    return next((hint for hint in hints if hint is not None), None)


def _differs(where: str, field: str, want: object, now: object) -> str | None:
    return None if want == now else f"{where}: {field} {want} (сейчас {now})"


def _online_item(m: ModemView, role: Rm3Role) -> ProgressItem:
    return ProgressItem(
        key=f"online_{role.key}",
        title=f"«{m.title}» ({role.title}) отвечает",
        ok=m.online,
        hint=None if m.online else no_data(m),
    )


def _tract_hint(line: str, rf: UhpRfInterface, lo_khz: int) -> str | None:
    where = f"Site setup, строка {line}"
    return _first(
        _differs(where, "LO (kHz)", lo_khz, rf.lo_khz),
        f"{where}: снимите галку SpInv" if rf.spectral_inversion else None,
        f"{where}: снимите галку 10MHz" if rf.ref_10mhz else None,
    )


def _site_items(m: ModemView, role: Rm3Role, plan: Rm3Plan) -> list[ProgressItem]:
    """Питание Power не проверяется: на эталонах оно разное."""
    tracts = [
        (f"rx1_{role.key}", f"«{m.title}»: Rx1 LO {plan.rx_lo_khz}, SpInv и 10MHz сняты"),
        (f"tract_tx_{role.key}", f"«{m.title}»: Transmit LO {plan.tx_lo_khz}, SpInv и 10MHz сняты"),
        (f"search_{role.key}", f"«{m.title}»: Carrier search bw {plan.search_bw_khz}"),
    ]
    if not m.has_data or m.config is None:
        return [_unknown(key, title, m) for key, title in tracts]
    site = m.config.site
    hints = [
        _tract_hint("Rx1", site.rx1, plan.rx_lo_khz),
        _tract_hint("Transmit", site.transmit, plan.tx_lo_khz),
        _differs(
            "Site setup",
            "Carrier search bw, SCPC mode",
            plan.search_bw_khz,
            site.carrier_search_bw_khz,
        ),
    ]
    return [_item(key, title, hint) for (key, title), hint in zip(tracts, hints, strict=True)]


def _running_item(m: ModemView, role: Rm3Role) -> ProgressItem:
    """Запущен ли профиль. Станция в Operation — это уже связь: см. _operation_item."""
    key, title = f"running_{role.key}", f"«{m.title}»: профиль {role.mode} запущен"
    if not m.has_data or m.config is None or m.status is None:
        return _unknown(key, title, m)
    profile, unit = m.profile, m.status.unit
    if profile is None or profile.mode == "none":
        hint = f"Profiles → Basic: режим {role.mode}, отметьте Valid и Autorun"
    elif profile.mode != role.mode:
        hint = f"Режим профиля «{profile.mode}», для роли «{role.title}» нужен {role.mode}"
    elif not (profile.valid and profile.autorun):
        hint = "Profiles → Basic: отметьте Valid и Autorun, иначе профиль не запустится"
    elif unit.mode != role.mode:
        hint = f"Профиль не запущен: сейчас режим {unit.mode}, State {unit.state}"
    else:
        hint = None
    return _item(key, title, hint)


def _rx_item(m: ModemView, role: Rm3Role, plan: Rm3Plan) -> ProgressItem:
    key = f"rx_{role.key}"
    title = (
        f"«{m.title}»: приём {plan.rx_input}, {plan.forward_rx_khz}, "
        f"{plan.forward_symbol_rate_ksps} кСимв/с"
    )
    if not m.has_data:
        return _unknown(key, title, m)
    if m.profile is None:
        return _item(key, title, f"Нет запущенного профиля: Profiles → {role.mode}")
    rx, where = m.profile.rx, "Profiles → TDM/SCPC RX"
    return _item(
        key,
        title,
        _first(
            _differs(where, "Input select", plan.rx_input, rx.input),
            _differs(where, "Frequency", plan.forward_rx_khz, rx.frequency_khz),
            _differs(where, "SymRate", plan.forward_symbol_rate_ksps, rx.symbol_rate_ksps),
        ),
    )


def _forward_item(hub: ModemView, plan: Rm3Plan) -> ProgressItem:
    key = f"tx_{HUB.key}"
    title = (
        f"«{hub.title}»: передача {plan.forward_tx_khz}, {plan.forward_symbol_rate_ksps} кСимв/с, "
        f"{plan.forward_modcod}"
    )
    if not hub.has_data:
        return _unknown(key, title, hub)
    tx, where = hub.profile.tx if hub.profile else None, "Profiles → TDM/SCPC TX"
    if tx is None:
        return _item(key, title, f"{where}: нет передачи, нужен режим {HUB.mode}")
    return _item(
        key,
        title,
        _first(
            _differs(where, "Frequency", plan.forward_tx_khz, tx.frequency_khz),
            _differs(where, "SymRate", plan.forward_symbol_rate_ksps, tx.symbol_rate_ksps),
            _differs(where, "MODCOD", plan.forward_modcod, tx.modcod),
            f"{where}: снимите галку Pilots" if tx.pilots else None,
            _differs(where, "Rolloff, %", plan.forward_rolloff_percent, tx.rolloff_percent),
        ),
    )


def _tdma_items(hub: ModemView, plan: Rm3Plan) -> list[ProgressItem]:
    """Вкладки TDMA центра: станции передают в заданных здесь каналах."""
    numbers = ", ".join(str(channel.number) for channel in plan.tdma_channels)
    role = HUB.key
    keys = [
        (f"tdma_rf_{role}", f"«{hub.title}»: TDMA RF {plan.tdma_symbol_rate_ksps} кСимв/с"),
        *(
            (
                f"tdma_ch{channel.number}_{role}",
                f"«{hub.title}»: канал {channel.number} TDMA, "
                f"RX {channel.rx_khz}, TX {channel.tx_khz}",
            )
            for channel in plan.tdma_channels
        ),
        (f"tdma_off_{role}", f"«{hub.title}»: включены только каналы {numbers}"),
        (f"tdma_prot_{role}", f"«{hub.title}»: TDMA prot, inroute {plan.tdma_inroute_number}"),
        (f"tdma_acm_{role}", f"«{hub.title}»: TDMA ACM включён"),
    ]
    if not hub.has_data:
        return [_unknown(key, title, hub) for key, title in keys]
    profile = hub.profile
    rf = profile.tdma_rf if profile else None
    protocol = profile.tdma_protocol if profile else None
    acm = profile.tdma_acm if profile else None
    missing = f"Нет данных вкладки: запустите профиль в режиме {HUB.mode}"
    hints: list[str | None] = []
    where = "Profiles → TDMA RF"
    hints.append(
        missing
        if rf is None
        else _first(
            _differs(where, "SymRate", plan.tdma_symbol_rate_ksps, rf.symbol_rate_ksps),
            _differs(where, "MODCOD", plan.tdma_modcod, rf.modcod),
        )
    )
    table = {channel.number: channel for channel in rf.channels} if rf else {}
    for wanted in plan.tdma_channels:
        line = f"{where}, строка {wanted.number}"
        now = table.get(wanted.number)
        hints.append(
            missing
            if now is None
            else _first(
                None if now.enabled else f"{line}: поставьте галку On",
                _differs(line, "RX frq", wanted.rx_khz, now.rx_khz),
                _differs(line, "TX frq", wanted.tx_khz, now.tx_khz),
            )
        )
    allowed = {channel.number for channel in plan.tdma_channels}
    extra = [n for n, channel in table.items() if channel.enabled and n not in allowed]
    hints.append(
        missing
        if rf is None
        else (
            f"{where}: снимите галку On в строках {', '.join(str(n) for n in sorted(extra))}"
            if extra
            else None
        )
    )
    where = "Profiles → TDMA prot"
    hints.append(
        missing
        if protocol is None
        else _first(
            _differs(where, "Inroute number", plan.tdma_inroute_number, protocol.inroute_number),
            _differs(where, "Frame length", plan.tdma_frame_length, protocol.frame_length),
            _differs(where, "Slot size", plan.tdma_slot_size, protocol.slot_size),
            _differs(where, "Stations", plan.tdma_stations, protocol.stations),
            None
            if protocol.do_not_check_stations
            else f"{where}: отметьте Do not check for stations",
        )
    )
    where = "Profiles → TDMA ACM"
    wanted_modcods = ", ".join(plan.tdma_acm_modcods)
    hints.append(
        missing
        if acm is None
        else _first(
            None if acm.enabled else f"{where}: отметьте ACM enable",
            None
            if set(acm.active_modcods) == set(plan.tdma_acm_modcods)
            else f"{where}: в столбце Active нужны {wanted_modcods} "
            f"(сейчас: {', '.join(acm.active_modcods) or 'ни одного'})",
        )
    )
    return [_item(key, title, hint) for (key, title), hint in zip(keys, hints, strict=True)]


def _in_range(value: float | None, low: float, high: float) -> bool:
    return value is not None and low <= value <= high


def _tlc_item(
    m: ModemView, role: Rm3Role, values: RoleValues, *, check_cn_targets: bool = True
) -> ProgressItem:
    key = f"tlc_{role.key}"
    title = f"«{m.title}»: TLC включён, Max TLC TX level {values.tlc_max_level_db}"
    if not m.has_data:
        return _unknown(key, title, m)
    if m.profile is None:
        return _item(key, title, f"Нет запущенного профиля: Profiles → {role.mode}")
    profile, where = m.profile, "Profiles → TLC"
    hints = [
        None if profile.tlc_enabled else f"{where}: отметьте TLC enable",
        _differs(where, "Max TLC TX level", values.tlc_max_level_db, profile.tlc_max_level_db),
    ]
    if role is HUB and check_cn_targets:
        hints += [
            None
            if _in_range(profile.tlc_desired_cn_hub_db, CN_ON_HUB_MIN_DB, CN_ON_HUB_MAX_DB)
            else f"{where}: Desired C/N on local hub/SCPC side в норме {CN_ON_HUB_RANGE} "
            f"(сейчас {profile.tlc_desired_cn_hub_db})",
            None
            if _in_range(
                profile.tlc_desired_cn_stations_db, CN_ON_STATION_MIN_DB, CN_ON_STATION_MAX_DB
            )
            else f"{where}: Desired C/N on stations side в норме {CN_ON_STATION_RANGE} "
            f"(сейчас {profile.tlc_desired_cn_stations_db})",
        ]
    return _item(key, title, _first(*hints))


def _tx_on_item(m: ModemView, role: Rm3Role, values: RoleValues) -> ProgressItem:
    key = f"txon_{role.key}"
    title = f"«{m.title}»: передатчик включён, TX level {values.tx_level_db}"
    if not m.has_data:
        return _unknown(key, title, m)
    modulator, where = m.profile.modulator if m.profile else None, "Profiles → Modulator"
    if modulator is None or not modulator.tx_on:
        return _item(key, title, f"{where}: отметьте TX on")
    return _item(
        key,
        title,
        None
        if modulator.tx_level_dbm == -values.tx_level_db
        else f"{where}: TX level (-dBm) {values.tx_level_db} (сейчас {-modulator.tx_level_dbm:g})",
    )


def _lamp_item(m: ModemView, role: Rm3Role, name: str) -> ProgressItem:
    what = "передаёт (модулятор)" if name == "mod" else "принимает (демодулятор)"
    key, title = f"{name}_{role.key}", f"«{m.title}» {what}"
    if not m.has_data or m.status is None:
        return _unknown(key, title, m)
    if name == "mod":
        is_up = m.status.modulator.is_up
        hint = f"Модулятор «{m.title}» не поднялся"
        if role is not HUB:
            hint += ": станция передаёт, когда приняла прямой канал центра"
    else:
        is_up = m.status.demodulator.is_up
        hint = f"Демодулятор «{m.title}» не принял несущую: сверьте Frequency и SymRate приёма"
    return _item(key, title, None if is_up else hint)


def _operation_item(m: ModemView, role: Rm3Role) -> ProgressItem:
    key, title = f"operation_{role.key}", f"«{m.title}»: станция в работе (Operation)"
    if not m.has_data or m.status is None:
        return _unknown(key, title, m)
    state = m.status.unit.state
    if state == "Operation":
        return _item(key, title, None)
    return _item(
        key,
        title,
        f"State {state}: станция ещё не вошла в сеть. Проверьте, что центр запущен и передаёт, "
        "и что приём станции настроен",
    )


TLC_ADVICE: Final = (
    "Уровень держит TLC: на вкладке TLC центра измените Desired C/N "
    "(on local hub/SCPC side и on stations side)"
)


def _cn_advice(cn: float, want: str, who: str) -> str:
    return f"{who}: C/N {cn:.1f} дБ, нужно {want}. {TLC_ADVICE}"


def _station_on_hub_item(hub: ModemView, station: ModemView, role: Rm3Role) -> ProgressItem:
    """C/N обратного канала станции на центре. Строка — по номеру, который сообщила сама станция."""
    key, title = (
        f"cn_hub_{role.key}",
        f"C/N «{station.title}» на «{hub.title}» {CN_ON_HUB_RANGE}",
    )
    for modem in (hub, station):
        if not modem.has_data or modem.status is None:
            return _unknown(key, title, modem)
    assert hub.status is not None and station.status is not None
    number = station.status.unit.station_number
    row = next((item for item in hub.status.hub_stations if item.number == number), None)
    if number is None or row is None or not row.is_up or row.cn_db is None:
        return _item(key, title, f"Сначала связь: центр ещё не принимает «{station.title}»")
    if _in_range(row.cn_db, CN_ON_HUB_MIN_DB, CN_ON_HUB_MAX_DB):
        return _item(key, title, None)
    return _item(key, title, _cn_advice(row.cn_db, CN_ON_HUB_RANGE, f"«{station.title}» на центре"))


def _hub_on_station_item(station: ModemView, role: Rm3Role) -> ProgressItem:
    key, title = f"cn_{role.key}", f"C/N центра на «{station.title}» {CN_ON_STATION_RANGE}"
    if not station.has_data or station.status is None:
        return _unknown(key, title, station)
    demodulator = station.status.demodulator
    if not demodulator.is_up or demodulator.cn_db is None:
        return _item(key, title, f"Сначала связь: демодулятор «{station.title}» не принимает центр")
    if _in_range(demodulator.cn_db, CN_ON_STATION_MIN_DB, CN_ON_STATION_MAX_DB):
        return _item(key, title, None)
    return _item(
        key, title, _cn_advice(demodulator.cn_db, CN_ON_STATION_RANGE, f"На «{station.title}»")
    )


def _routing_items(m: ModemView, role: Rm3Role, values: RoleValues) -> list[ProgressItem]:
    keys = [(f"ip_{role.key}", f"«{m.title}»: IP address {values.ip_address} /{PREFIX}")]
    keys += [
        (f"txmap{index}_{role.key}", f"«{m.title}»: TX map {network} /{PREFIX} → SVLAN {svlan}")
        for index, (network, svlan) in enumerate(values.tx_maps, start=1)
    ]
    keys += [
        (f"svlanrx{svlan}_{role.key}", f"«{m.title}»: SVLAN RX {svlan}")
        for svlan in values.svlan_rx
    ]
    if not m.has_data or m.config is None:
        return [_unknown(key, title, m) for key, title in keys]
    addresses = ["".join(r.network.split()) for r in m.config.routes if r.kind == "ip_address"]
    hints: list[str | None] = [
        None
        if f"{values.ip_address}/{PREFIX}" in addresses
        else f"IP routing → Static → Add IPv4 address: {values.ip_address} /{PREFIX}"
    ]
    tx_maps = [r for r in m.config.routes if r.kind == "tx_map"]
    for network, svlan in values.tx_maps:
        want = f"{network}/{PREFIX}"
        same = [r for r in tx_maps if "".join(r.network.split()) == want]
        if any(r.svlan == svlan for r in same):
            hints.append(None)
        elif same:
            now = ", ".join(str(r.svlan) for r in same)
            hints.append(f"IP routing: TX map {want} идёт в SVLAN {now}, нужен SVLAN {svlan}")
        else:
            hints.append(
                f"IP routing → Static → Add IPv4 TX map: {network} /{PREFIX}, SVLAN {svlan}"
            )
    present = {r.svlan for r in m.config.routes if r.kind == "svlan_rx" and r.svlan}
    hints += [
        None if svlan in present else f"IP routing → Static → Add SVLAN RX: {svlan}"
        for svlan in values.svlan_rx
    ]
    return [_item(key, title, hint) for (key, title), hint in zip(keys, hints, strict=True)]


def _station_table_items(views: Mapping[str, ModemView]) -> list[ProgressItem]:
    hub = views[HUB.key]
    table = hub.config.station_table if hub.config else None
    where = "Network → Stations"
    size_key = f"station_table_size_{HUB.key}"
    size_title = f"«{hub.title}»: {where}, Size (stations) = {STATION_TABLE_SIZE}"
    missing = f"«{hub.title}»: нет данных {where}, разрешённый список станций не прочитан"
    items = [
        ProgressItem(key=size_key, title=size_title, ok=None, hint=missing)
        if not hub.has_data or table is None
        else _item(
            size_key, size_title, _differs(where, "Size (stations)", STATION_TABLE_SIZE, table.size)
        )
    ]
    for role in STATIONS:
        station = views[role.key]
        serial = station_serial(station)
        key = f"allowed_{role.key}_{HUB.key}"
        title = f"«{hub.title}»: станция «{station.title}» внесена в разрешённый список"
        if not hub.has_data or table is None:
            items.append(ProgressItem(key=key, title=title, ok=None, hint=missing))
        elif serial is None:
            items.append(
                ProgressItem(
                    key=key,
                    title=title,
                    ok=None,
                    hint=f"Неизвестен SN станции «{station.title}»: дождитесь её опроса",
                )
            )
        else:
            enabled = any(
                row.enabled and 1 <= row.number <= table.size and row.serial_number == serial
                for row in table.stations
            )
            items.append(
                _item(
                    key,
                    title,
                    None
                    if enabled
                    else (
                        f"Станция «{station.title}» (SN {serial:05d}) не внесена в разрешённый "
                        f"список: {where}, добавьте SN {serial:05d} и отметьте On"
                    ),
                )
            )
    return items


def evaluate_rm3(views: Mapping[str, ModemView], plan: Rm3Plan = REFERENCE_PLAN) -> PairProgress:
    """Разбор группы по заданию. `views` — модем каждой роли из ROLES (ключ — Rm3Role.key)."""
    modems = [(role, views[role.key], role_values(role, plan)) for role in ROLES]
    hub = views[HUB.key]
    stations = [(role, views[role.key]) for role in STATIONS]
    items: dict[str, list[ProgressItem]] = {
        "online": [_online_item(m, role) for role, m, _ in modems],
        "site": [item for role, m, _ in modems for item in _site_items(m, role, plan)],
        "profile": [_running_item(m, role) for role, m, _ in modems],
        "radio": [*(_rx_item(m, role, plan) for role, m, _ in modems), _forward_item(hub, plan)],
        "tdma": _tdma_items(hub, plan),
        "tlc": [
            check(m, role, values)
            for role, m, values in modems
            for check in (_tlc_item, _tx_on_item)
        ],
        "link": [
            *(
                lamp
                for role, m, _ in modems
                for lamp in (_lamp_item(m, role, "mod"), _lamp_item(m, role, "dem"))
            ),
            *(_operation_item(m, role) for role, m in stations),
        ],
        "level": [
            *(_station_on_hub_item(hub, m, role) for role, m in stations),
            *(_hub_on_station_item(m, role) for role, m in stations),
        ],
        "routing": [item for role, m, values in modems for item in _routing_items(m, role, values)],
        "stations": _station_table_items(views),
    }
    progress = build_progress(STAGES, items, rm3_owners)
    if progress.stage != "done":
        # Этап без веса на процент не влияет, поэтому без него вышло бы 100 %.
        progress.percent = min(progress.percent, 99)
    return progress
