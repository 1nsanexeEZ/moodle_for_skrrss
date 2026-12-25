"""Этапы лабораторной «РМ № 2. Точка-многоточка»: группа из 4 модемов и процент выполнения.

    станция № 1 ──обратный канал──▶ центр (DAMA hub)
    станция № 2 ──обратный канал──▶ inroute (DAMA inroute)
    центр ──прямой канал──▶ обе станции

Inroute принимает обратный канал второй станции, сам не передаёт: вкладок TDM/SCPC TX и Modulator у
него нет. Передачу станции задаёт тот модем, что её принимает, в своём Return channel: станцию № 1 —
центр, станцию № 2 — inroute. Центр и inroute стоят в одной сети.

Частоты, адреса и SVLAN — задание группы (Rm2Assignment): выбор частотного плана подставляет его
значения, преподаватель может их поправить. Частоты плана № 1 сняты с настроенного рабочего места
2026-11-06 (tests/fixtures/rm2_*), IP и SVLAN — по схеме аудитории. Станция находится в Return
channel по последним 5 цифрам своего SN, поэтому
модемы можно заменить. Адрес, по которому сервер опрашивает модем, на проверки не влияет.
"""

import ipaddress
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Final

from pydantic import BaseModel, Field, field_validator, model_validator

from heimdall_server.services.dama_progress import return_channel, station_serial
from heimdall_server.services.modem_checks import (
    ModemView,
    PairProgress,
    ProgressItem,
    build_progress,
    no_data,
)
from heimdall_server.services.r448tn_progress import site_items
from heimdall_server.uhp.models import UhpConfig

TOPOLOGY: Final = "p2mp"
# Управляющая сеть аудитории: адрес из неё обязателен на каждом модеме группы. По нему сервер
# опрашивает модем (LabModem.address, 10.10.10.103–105 и .110), а обучающиеся открывают
# веб-интерфейс. Проверяется только таблица маршрутов модема, адрес опроса на проверку не влияет.
MANAGEMENT_SUBNET: Final = ipaddress.IPv4Network("10.10.10.0/24")
# Заводская сеть модема (10.0.0.1XX, XX — две последние цифры SN): в прежней аудитории управляющим
# был этот адрес, на нём сняты эталоны tests/fixtures/rm2_*. Он тоже засчитывается.
FACTORY_SUBNET: Final = ipaddress.IPv4Network("10.0.0.0/24")

# Как на настроенном рабочем месте; в задании группы не меняются, как SymRate и MODCOD у РМ № 1.
FORWARD_SYMBOL_RATE_KSPS: Final = 1_370
RETURN_SYMBOL_RATE_KSPS: Final = 690
TX_MODCOD: Final = "SF QPSK 5/6"
PREFIX: Final = 24
# Норма C/N. На настроенном рабочем месте C/N от 6,9 до 10,5 дБ, и прямой канал один на две
# станции с разницей ~2,5 дБ. Верхняя граница с запасом на колебания, чтобы эталон проходил.
CN_MIN_DB: Final = 6.0
CN_MAX_DB: Final = 12.0


@dataclass(frozen=True)
class Rm2Role:
    """Роль модема в группе."""

    key: str  # значение ModemRole и владелец проверок
    field: str  # поле Rm2Assignment
    title: str
    mode: str  # режим профиля в списке Mode на вкладке Basic
    transmits: bool = True  # у inroute нет ни передачи, ни Transmit в Site setup


ROLES: Final[tuple[Rm2Role, ...]] = (
    Rm2Role("rm2_hub", "hub", "DAMA Hub", "DAMA hub"),
    Rm2Role("rm2_inroute", "inroute", "DAMA Inroute", "DAMA inroute", transmits=False),
    Rm2Role("rm2_station1", "station1", "DAMA Station № 1", "DAMA station"),
    Rm2Role("rm2_station2", "station2", "DAMA Station № 2", "DAMA station"),
)
HUB, INROUTE, STATION1, STATION2 = ROLES


@dataclass(frozen=True)
class ReturnLink:
    """Обратный канал станции: кто его принимает и задаёт в своём Return channel 1."""

    station: Rm2Role
    receiver: Rm2Role
    station_number: int


RETURN_LINKS: Final[tuple[ReturnLink, ...]] = (
    ReturnLink(STATION1, HUB, station_number=1),
    ReturnLink(STATION2, INROUTE, station_number=2),
)


# Кто что ведёт: один обучающийся — центр и inroute, другой — обе станции.
SEATS: Final[tuple[tuple[Rm2Role, Rm2Role], ...]] = ((HUB, INROUTE), (STATION1, STATION2))


def seating_error(student_of_role: Mapping[str | None, int | None]) -> str | None:
    """Что не так с рассадкой группы: у двух модемов одной стороны один обучающийся."""
    for first, second in SEATS:
        if student_of_role.get(first.key) != student_of_role.get(second.key):
            return (
                f"В группе РМ № 2 один обучающийся ведёт сразу два модема: {first.title} и "
                f"{second.title} — за одним обучающимся"
            )
    return None


def roles_of(stored: Sequence[str | None]) -> list[Rm2Role]:
    """Роль каждого модема группы: как сохранена, а если состав неполный — по порядку в группе."""
    by_key = {role.key: role for role in ROLES}
    if sorted(str(key) for key in stored) == sorted(by_key):
        return [by_key[str(key)] for key in stored]
    return list(ROLES[: len(stored)])


# --- задание группы --------------------------------------------------------------------------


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


class InrouteAssignment(BaseModel):
    """Что задано inroute: только приём и адрес. Его SVLAN RX — SVLAN станции № 2."""

    rx_khz: Khz
    ip_address: str

    _valid_ip = field_validator("ip_address")(_ipv4)


class TransmitterAssignment(InrouteAssignment):
    """Центр или станция. Частоты — RF из профиля, кГц. У станции tx_khz — её частота в Return
    channel. svlan — свой: в него модем отправляет данные."""

    tx_khz: Khz
    svlan: Svlan
    pc_address: str | None = None  # в старых планах не было адресов ПК

    @field_validator("pc_address")
    @classmethod
    def _valid_pc(cls, value: str | None) -> str | None:
        return _ipv4(value) if value is not None else None


def _pc_address(node: TransmitterAssignment, *other_modems: str, preferred: int) -> str:
    network = _network_of(node.ip_address)
    occupied = (node.ip_address, *other_modems)
    address = node.pc_address
    if address is None:
        # У старых планов не меняем адреса модемов; предпочтительный адрес ПК может быть занят.
        address = str(network[preferred])
        if address in occupied:
            address = next(str(host) for host in network.hosts() if str(host) not in occupied)
    if _network_of(address) != network:
        raise ValueError(f"ПК и его модем должны быть в одной сети: {address} и {node.ip_address}")
    if address in occupied:
        raise ValueError(f"IP ПК {address} уже занят модемом")
    return address


class Rm2Assignment(BaseModel):
    """Задание группы. Сети TX map и SVLAN RX не задаются отдельно — они следуют из сетей и SVLAN
    других модемов, поэтому задание всегда согласовано."""

    hub: TransmitterAssignment
    inroute: InrouteAssignment
    station1: TransmitterAssignment
    station2: TransmitterAssignment

    @model_validator(mode="after")
    def _consistent(self) -> "Rm2Assignment":
        hub, inroute = self.hub.ip_address, self.inroute.ip_address
        if _network_of(hub) != _network_of(inroute):
            raise ValueError(f"Центр и inroute должны быть в одной сети: {hub} и {inroute}")
        if hub == inroute:
            raise ValueError(f"У центра и inroute один адрес: {hub}")
        networks = [_network_of(a.ip_address) for a in (self.hub, self.station1, self.station2)]
        if len(set(networks)) != len(networks):
            raise ValueError("У центра и станций должны быть разные сети")
        svlans = [self.hub.svlan, self.station1.svlan, self.station2.svlan]
        if len(set(svlans)) != len(svlans):
            raise ValueError("У центра и станций должны быть разные SVLAN")
        for field in ("hub", "station1", "station2"):
            node = getattr(self, field)
            address = (
                _pc_address(node, inroute, preferred=3)
                if field == "hub"
                else _pc_address(node, preferred=2)
            )
            if node.pc_address is None:
                setattr(self, field, node.model_copy(update={"pc_address": address}))
        return self


# Частоты плана № 1 сняты с настроенного рабочего места. Несущие на
# ПЧ (полоса — SymRate × 1,2): прямой канал 1 357 458 кГц вплотную к каналам TDMA РМ № 3, обратные
# 1 363 694 и 1 365 522 кГц. Несущие плана № 1 РМ № 1 (1 360 220–1 362 176 кГц) стоят между прямым
# и обратными каналами с зазорами 1940 и 1104 кГц — шире полосы поиска несущей.
# Другие планы преподаватель создаёт сам (services/frequency_plans.py).
def default_assignment() -> Rm2Assignment:
    """Частотный план № 1: задание группы по умолчанию."""
    return Rm2Assignment(
        hub=TransmitterAssignment(
            tx_khz=6_107_458,
            rx_khz=3_786_306,
            ip_address="192.168.4.1",
            svlan=4,
            pc_address="192.168.4.3",
        ),
        inroute=InrouteAssignment(rx_khz=3_784_478, ip_address="192.168.4.2"),
        station1=TransmitterAssignment(
            tx_khz=6_113_694,
            rx_khz=3_792_542,
            ip_address="192.168.6.1",
            svlan=6,
            pc_address="192.168.6.2",
        ),
        station2=TransmitterAssignment(
            tx_khz=6_115_522,
            rx_khz=3_792_542,
            ip_address="192.168.5.1",
            svlan=5,
            pc_address="192.168.5.2",
        ),
    )


def group_assignment(stored: Mapping[str, Any] | None) -> Rm2Assignment:
    """Задание группы из базы; без него — план № 1."""
    if stored:
        return Rm2Assignment.model_validate(stored)
    return default_assignment()


@dataclass(frozen=True)
class RoleValues:
    """Что задание требует от модема роли."""

    rx_khz: int
    rx_symbol_rate_ksps: int
    ip_address: str
    tx_maps: tuple[tuple[str, int], ...]  # (сеть, SVLAN)
    svlan_rx: int


def role_values(role: Rm2Role, assignment: Rm2Assignment) -> RoleValues:
    def network(address: str) -> str:
        return str(_network_of(address).network_address)

    hub, station1, station2 = assignment.hub, assignment.station1, assignment.station2
    if role is HUB:
        return RoleValues(
            hub.rx_khz,
            RETURN_SYMBOL_RATE_KSPS,
            hub.ip_address,
            (
                (network(station1.ip_address), hub.svlan),
                (network(station2.ip_address), hub.svlan),
            ),
            station1.svlan,
        )
    if role is INROUTE:
        inroute = assignment.inroute
        return RoleValues(
            inroute.rx_khz, RETURN_SYMBOL_RATE_KSPS, inroute.ip_address, (), station2.svlan
        )
    station = station1 if role is STATION1 else station2
    return RoleValues(
        station.rx_khz,
        FORWARD_SYMBOL_RATE_KSPS,
        station.ip_address,
        ((network(hub.ip_address), station.svlan),),
        hub.svlan,
    )


def link_tx_khz(link: ReturnLink, assignment: Rm2Assignment) -> int:
    """Частота передачи станции, которую её приёмник пишет в Return channel."""
    station = assignment.station1 if link.station is STATION1 else assignment.station2
    return station.tx_khz


# --- этапы -----------------------------------------------------------------------------------

# Модем отвечает и адрес стоит сами по себе, без работы обучающегося, поэтому их вес 0: иначе на
# старте всегда был бы процент, будто модемы не сбросили. Но они обязательны: пока такой этап не
# закрыт, группа не выполнена (evaluate_rm2 не даёт 100 %).
STAGES: Final[tuple[tuple[str, str, int], ...]] = (
    ("online", "Модемы группы отвечают", 0),
    ("address", f"Управляющий адрес из {MANAGEMENT_SUBNET}", 0),
    ("site", "Site setup: тракты С-диапазона", 15),
    ("profile", "Профили группы запущены", 15),
    ("radio", "Частоты и скорости профилей", 20),
    ("relations", "Return channel: передача станций разрешена", 15),
    ("link", "Связь поднялась: центр, inroute и станции", 15),
    ("level", f"C/N {CN_MIN_DB:.0f}–{CN_MAX_DB:.0f} дБ на всех приёмниках", 5),
    ("routing", "IP routing по схеме", 15),
)

# Кроме своего модема проверка касается тех, кто настраивает ту же связь. C/N приёмника регулирует
# передающая сторона: уровень станции задан в Return channel её приёмника, уровень прямого канала —
# на Modulator центра.
_OWNERS: Final[Mapping[str, list[str]]] = {
    **{f"return_{x.station.key}": [x.receiver.key, x.station.key] for x in RETURN_LINKS},
    **{f"cn_{x.receiver.key}": [x.receiver.key, x.station.key] for x in RETURN_LINKS},
    **{f"cn_{x.station.key}": [HUB.key, x.station.key] for x in RETURN_LINKS},
}


def rm2_owners(key: str) -> list[str]:
    """Чьих модемов касается проверка: кроме общих связей, ключ кончается ролью модема."""
    return _OWNERS.get(key) or [role.key for role in ROLES if key.endswith(role.key)]


def _item(key: str, title: str, hint: str | None) -> ProgressItem:
    return ProgressItem(key=key, title=title, ok=hint is None, hint=hint)


def _first(*hints: str | None) -> str | None:
    return next((hint for hint in hints if hint is not None), None)


def _online_item(m: ModemView, role: Rm2Role) -> ProgressItem:
    return ProgressItem(
        key=f"online_{role.key}",
        title=f"«{m.title}» ({role.title}) отвечает",
        ok=m.online,
        hint=None if m.online else no_data(m),
    )


def _addresses(config: UhpConfig) -> list[str]:
    return ["".join(r.network.split()) for r in config.routes if r.kind == "ip_address"]


def management_addresses(config: UhpConfig) -> list[str]:
    """Адреса IP routing из MANAGEMENT_SUBNET или заводской FACTORY_SUBNET. Берётся только таблица
    маршрутов модема: адрес опроса из справочника сам по себе не засчитывается."""
    found = []
    for value in _addresses(config):
        try:
            address = ipaddress.IPv4Interface(value).ip
        except ValueError:
            continue
        for subnet in (MANAGEMENT_SUBNET, FACTORY_SUBNET):
            service = (subnet.network_address, subnet.broadcast_address)
            if address in subnet and address not in service:
                found.append(str(address))
    return found


def _address_item(m: ModemView, role: Rm2Role) -> ProgressItem:
    key, title = f"mgmt_{role.key}", f"«{m.title}»: управляющий адрес из {MANAGEMENT_SUBNET}"
    if not m.has_data or m.config is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    if management_addresses(m.config):
        return ProgressItem(key=key, title=title, ok=True)
    present = ", ".join(sorted(_addresses(m.config))) or "нет адресов"
    hint = (
        f"IP routing → Add IP address: адрес из {MANAGEMENT_SUBNET} (сейчас: {present}). "
        "По нему сервер опрашивает модем, а обучающиеся открывают веб-интерфейс — не удаляйте"
    )
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


def _site_items(m: ModemView, role: Rm2Role) -> list[ProgressItem]:
    """Те же тракты, что на РМ № 1. У inroute нет передачи: Transmit LO и 10 МГц там пустые."""
    items = site_items(m, role.key)
    if role.transmits:
        return items
    return [item for item in items if not item.key.startswith(("tx_lo_", "ref10_"))]


def _running_item(m: ModemView, role: Rm2Role) -> ProgressItem:
    key, title = f"running_{role.key}", f"«{m.title}»: профиль {role.mode} запущен"
    if not m.has_data or m.config is None or m.status is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    profile, unit = m.profile, m.status.unit
    if profile is None or profile.mode == "none":
        hint = f"Profiles → Basic: режим {role.mode}, отметьте Valid и Autorun"
    elif profile.mode != role.mode:
        hint = f"Режим профиля «{profile.mode}», для роли «{role.title}» нужен {role.mode}"
    elif not (profile.valid and profile.autorun):
        hint = "Profiles → Basic: отметьте Valid и Autorun, иначе профиль не запустится"
    elif unit.mode != role.mode or unit.state != "Operation":
        hint = f"Профиль не в работе: {unit.mode}, State {unit.state} — запустите профиль"
    else:
        return ProgressItem(key=key, title=title, ok=True)
    return ProgressItem(key=key, title=title, ok=False, hint=hint)


def _rx_item(m: ModemView, role: Rm2Role, values: RoleValues) -> ProgressItem:
    key = f"rx_{role.key}"
    title = f"«{m.title}»: приём {values.rx_khz}, {values.rx_symbol_rate_ksps} кСимв/с"
    if not m.has_data:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    if m.profile is None:
        return _item(key, title, f"Нет запущенного профиля: Profiles → {role.mode}")
    rx, where = m.profile.rx, "Profiles → TDM/SCPC RX"
    return _item(
        key,
        title,
        _first(
            None
            if rx.frequency_khz == values.rx_khz
            else f"{where}: Frequency {values.rx_khz} (сейчас {rx.frequency_khz})",
            None
            if rx.symbol_rate_ksps == values.rx_symbol_rate_ksps
            else f"{where}: SymRate {values.rx_symbol_rate_ksps} (сейчас {rx.symbol_rate_ksps})",
        ),
    )


def _forward_items(hub: ModemView, tx_khz: int) -> list[ProgressItem]:
    """Прямой канал — передача центра. У станций и inroute вкладки передачи нет."""
    tx_key, tx_title = (
        f"tx_{HUB.key}",
        f"«{hub.title}»: передача {tx_khz}, {FORWARD_SYMBOL_RATE_KSPS} кСимв/с, {TX_MODCOD}",
    )
    on_key, on_title = f"txon_{HUB.key}", f"«{hub.title}»: передатчик включён (TX on)"
    if not hub.has_data:
        return [
            ProgressItem(key=tx_key, title=tx_title, ok=None, hint=no_data(hub)),
            ProgressItem(key=on_key, title=on_title, ok=None, hint=no_data(hub)),
        ]
    profile = hub.profile
    tx = profile.tx if profile else None
    where = "Profiles → TDM/SCPC TX"
    tx_hint = (
        f"{where}: нет передачи, нужен режим {HUB.mode}"
        if tx is None
        else _first(
            None
            if tx.frequency_khz == tx_khz
            else f"{where}: Frequency {tx_khz} (сейчас {tx.frequency_khz})",
            None
            if tx.symbol_rate_ksps == FORWARD_SYMBOL_RATE_KSPS
            else f"{where}: SymRate {FORWARD_SYMBOL_RATE_KSPS} (сейчас {tx.symbol_rate_ksps})",
            None if tx.modcod == TX_MODCOD else f"{where}: MODCOD {TX_MODCOD} (сейчас {tx.modcod})",
        )
    )
    modulator = profile.modulator if profile else None
    on_hint = None if modulator and modulator.tx_on else "Profiles → Modulator: отметьте TX on"
    return [_item(tx_key, tx_title, tx_hint), _item(on_key, on_title, on_hint)]


def _return_item(views: Mapping[str, ModemView], link: ReturnLink, tx_khz: int) -> ProgressItem:
    receiver, station = views[link.receiver.key], views[link.station.key]
    key = f"return_{link.station.key}"
    title = f"«{receiver.title}» разрешил передачу «{station.title}»: {tx_khz} кГц"
    for modem in (receiver, station):
        if not modem.has_data:
            return ProgressItem(key=key, title=title, ok=None, hint=no_data(modem))
    where = f"«{receiver.title}» → Return channel 1"
    channel = return_channel(receiver, station)
    if channel is None:
        serial = station_serial(station)
        return _item(key, title, f"{where}: Serial number {serial} (последние 5 цифр SN станции)")
    return _item(
        key,
        title,
        _first(
            None
            if channel.station_number == link.station_number
            else f"{where}: Station number {link.station_number} (сейчас {channel.station_number})",
            None
            if channel.frequency_khz == tx_khz
            else f"{where}: Frequency {tx_khz} (сейчас {channel.frequency_khz})",
            None
            if channel.symbol_rate_ksps == RETURN_SYMBOL_RATE_KSPS
            else f"{where}: SymRate {RETURN_SYMBOL_RATE_KSPS} (сейчас {channel.symbol_rate_ksps})",
            None if channel.tx_mode_on else f"{where}: TX mode ON",
        ),
    )


def _lamp_item(m: ModemView, role: Rm2Role, name: str) -> ProgressItem:
    what = "передаёт (модулятор)" if name == "mod" else "принимает (демодулятор)"
    key, title = f"{name}_{role.key}", f"«{m.title}» {what}"
    if not m.has_data or m.status is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    if name == "mod":
        is_up = m.status.modulator.is_up
        hint = f"Модулятор «{m.title}» не поднялся"
        if role is not HUB:
            hint += ": станция передаёт, когда приняла центр и она есть в Return channel"
    else:
        is_up = m.status.demodulator.is_up
        hint = f"Демодулятор «{m.title}» не принял несущую: сверьте Frequency и SymRate приёма"
    return _item(key, title, None if is_up else hint)


def _level_item(m: ModemView, role: Rm2Role, regulator: str) -> ProgressItem:
    """C/N на приёмнике; `regulator` — где это регулируется."""
    key = f"cn_{role.key}"
    title = f"C/N у «{m.title}» {CN_MIN_DB:.0f}–{CN_MAX_DB:.0f} дБ"
    if not m.has_data or m.status is None:
        return ProgressItem(key=key, title=title, ok=None, hint=no_data(m))
    demodulator = m.status.demodulator
    if not demodulator.is_up or demodulator.cn_db is None:
        return _item(key, title, f"Сначала связь: демодулятор «{m.title}» не принимает несущую")
    cn = demodulator.cn_db
    if CN_MIN_DB <= cn <= CN_MAX_DB:
        return _item(key, title, None)
    turn = "увеличьте число в TX level" if cn > CN_MAX_DB else "уменьшите число в TX level"
    target = f"{CN_MIN_DB:.0f}–{CN_MAX_DB:.0f}"
    return _item(key, title, f"C/N у «{m.title}» {cn:.1f} дБ, нужно {target}: {regulator}: {turn}")


def _routing_items(m: ModemView, role: Rm2Role, values: RoleValues) -> list[ProgressItem]:
    keys = [(f"ip_{role.key}", f"«{m.title}»: IP address {values.ip_address} /{PREFIX}")]
    keys += [
        (f"txmap{index}_{role.key}", f"«{m.title}»: TX map {network} /{PREFIX} → SVLAN {svlan}")
        for index, (network, svlan) in enumerate(values.tx_maps, start=1)
    ]
    keys.append((f"svlanrx_{role.key}", f"«{m.title}»: SVLAN RX {values.svlan_rx}"))
    if not m.has_data or m.config is None:
        return [ProgressItem(key=key, title=title, ok=None, hint=no_data(m)) for key, title in keys]
    addresses = _addresses(m.config)
    hints = [
        None
        if f"{values.ip_address}/{PREFIX}" in addresses
        else f"IP routing → Add IP address: {values.ip_address} /{PREFIX} "
        f"(сейчас: {', '.join(addresses) or 'нет адресов'})"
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
            hints.append(f"IP routing → Add TX map: сеть {network} /{PREFIX}, SVLAN {svlan}")
    present = sorted({r.svlan for r in m.config.routes if r.kind == "svlan_rx" and r.svlan})
    hints.append(
        None
        if values.svlan_rx in present
        else f"IP routing → Add SVLAN RX: {values.svlan_rx} "
        f"(сейчас: {', '.join(str(svlan) for svlan in present) or 'нет'})"
    )
    return [_item(key, title, hint) for (key, title), hint in zip(keys, hints, strict=True)]


def evaluate_rm2(
    views: Mapping[str, ModemView], assignment: Rm2Assignment | None = None
) -> PairProgress:
    """Разбор группы по заданию. `views` — модем каждой роли из ROLES (ключ — Rm2Role.key)."""
    assigned = assignment or default_assignment()
    modems = [(role, views[role.key], role_values(role, assigned)) for role in ROLES]
    hub = views[HUB.key]
    items: dict[str, list[ProgressItem]] = {
        "online": [_online_item(m, role) for role, m, _ in modems],
        "address": [_address_item(m, role) for role, m, _ in modems],
        "site": [item for role, m, _ in modems for item in _site_items(m, role)],
        "profile": [_running_item(m, role) for role, m, _ in modems],
        "radio": [
            *(_rx_item(m, role, values) for role, m, values in modems),
            *_forward_items(hub, assigned.hub.tx_khz),
        ],
        "relations": [
            _return_item(views, link, link_tx_khz(link, assigned)) for link in RETURN_LINKS
        ],
        "link": [
            lamp
            for role, m, _ in modems
            for lamp in (
                *([_lamp_item(m, role, "mod")] if role.transmits else []),
                _lamp_item(m, role, "dem"),
            )
        ],
        "level": [
            *(
                _level_item(
                    views[link.receiver.key],
                    link.receiver,
                    f"«{views[link.receiver.key].title}» → Return channel 1 "
                    f"(передача «{views[link.station.key].title}»)",
                )
                for link in RETURN_LINKS
            ),
            *(
                _level_item(
                    views[link.station.key],
                    link.station,
                    f"«{hub.title}» → Profiles → Modulator (прямой канал)",
                )
                for link in RETURN_LINKS
            ),
        ],
        "routing": [item for role, m, values in modems for item in _routing_items(m, role, values)],
    }
    progress = build_progress(STAGES, items, rm2_owners)
    if progress.stage != "done":
        # Этапы без веса на процент не влияют, поэтому без адреса вышло бы 100 %.
        progress.percent = min(progress.percent, 99)
    return progress
