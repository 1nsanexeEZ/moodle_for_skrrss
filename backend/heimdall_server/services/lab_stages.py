"""Стадии пар лабораторной. Правила зависят от дисциплины, поэтому живут отдельно от запросов."""

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from heimdall_server.models import LabPair
from heimdall_server.schemas.labs import UhpDeviceStatus

# Клиент считается на связи, если его последний опрос был не раньше этого срока назад.
CLIENT_ONLINE_WINDOW = timedelta(seconds=15)

DeviceStatuses = Mapping[int, UhpDeviceStatus]
StageRule = Callable[[LabPair, DeviceStatuses, datetime], str]


def is_fresh(last_seen_at: datetime | None, now: datetime) -> bool:
    return last_seen_at is not None and now - last_seen_at <= CLIENT_ONLINE_WINDOW


def _skrrss_stage(pair: LabPair, device_statuses: DeviceStatuses, now: datetime) -> str:
    """Оба модема сообщили Operation и профиль UP. Это не доказывает связь между ними."""
    both_operational = len(pair.members) == 2 and all(
        (device_status := device_statuses.get(member.student_id)) is not None
        and is_fresh(member.last_seen_at, now)
        and device_status.unit_state.casefold() == "operation"
        and device_status.profile_state is not None
        and device_status.profile_state.casefold() == "up"
        for member in pair.members
    )
    return "both_reports_operational" if both_operational else pair.stage


_STAGE_RULES: dict[str, StageRule] = {"skrrss": _skrrss_stage}


def pair_stage(
    discipline: str, pair: LabPair, device_statuses: DeviceStatuses, now: datetime
) -> str:
    rule = _STAGE_RULES.get(discipline)
    return rule(pair, device_statuses, now) if rule is not None else pair.stage
