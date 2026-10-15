"""Стадии пар лабораторной. Правила зависят от дисциплины, поэтому живут отдельно от запросов.

Статусы устройств берутся из событий состояния; передачи радиостанций — отдельно, потому что
передача не отменяет последнее состояние станции.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from heimdall_server.models import LabPair
from heimdall_server.schemas.labs import RadioStationStatus, RadioTransmission, UhpDeviceStatus

# Клиент считается на связи, если его последний опрос был не раньше этого срока назад.
CLIENT_ONLINE_WINDOW = timedelta(seconds=15)
# Передача считается «недавней», если была не раньше этого срока назад.
RADIO_TX_WINDOW = timedelta(seconds=60)

# События, из которых берётся текущее состояние устройства. radio_tx сюда не входит.
STATUS_EVENT_TYPES = frozenset(
    {"uhp_status", "radio_state", "router_observation", "router_unreachable"}
)

DeviceStatus = UhpDeviceStatus | RadioStationStatus


@dataclass(frozen=True)
class StageInputs:
    device_statuses: Mapping[int, DeviceStatus]
    # pair_id -> (когда отправлена, передача)
    last_transmissions: Mapping[int, tuple[datetime, RadioTransmission]]
    now: datetime


StageRule = Callable[[LabPair, StageInputs], str]


def is_fresh(last_seen_at: datetime | None, now: datetime) -> bool:
    return last_seen_at is not None and now - last_seen_at <= CLIENT_ONLINE_WINDOW


def _skrrss_stage(pair: LabPair, inputs: StageInputs) -> str:
    """Оба модема сообщили Operation и профиль UP. Это не доказывает связь между ними."""
    both_operational = len(pair.members) == 2 and all(
        isinstance(device_status := inputs.device_statuses.get(member.student_id), UhpDeviceStatus)
        and is_fresh(member.last_seen_at, inputs.now)
        and device_status.unit_state.casefold() == "operation"
        and device_status.profile_state is not None
        and device_status.profile_state.casefold() == "up"
        for member in pair.members
    )
    return "both_reports_operational" if both_operational else pair.stage


def _skrs_stage(pair: LabPair, inputs: StageInputs) -> str:
    """Станции пары включены, стоят на одной частоте и режиме, в эфире зафиксирован обмен."""
    stations: list[RadioStationStatus] = []
    for member in pair.members:
        station = inputs.device_statuses.get(member.student_id)
        if not isinstance(station, RadioStationStatus) or not is_fresh(
            member.last_seen_at, inputs.now
        ):
            return pair.stage
        stations.append(station)
    if len(stations) != 2 or not all(station.powered for station in stations):
        return pair.stage
    first, second = stations
    if (first.frequency_khz, first.mode) != (second.frequency_khz, second.mode):
        return "both_stations_on"
    transmission = inputs.last_transmissions.get(pair.id)
    if transmission is not None:
        sent_at, tx = transmission
        if tx.frequency_khz == first.frequency_khz and inputs.now - sent_at <= RADIO_TX_WINDOW:
            return "exchange_observed"
    return "same_frequency"


_STAGE_RULES: dict[str, StageRule] = {"skrrss": _skrrss_stage, "skrs": _skrs_stage}


def pair_stage(discipline: str, pair: LabPair, inputs: StageInputs) -> str:
    rule = _STAGE_RULES.get(discipline)
    return rule(pair, inputs) if rule is not None else pair.stage
