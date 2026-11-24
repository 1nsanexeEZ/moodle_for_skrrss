"""Какой компьютер за каким модемом: РМ № 3, обучающийся со станциями работает за тремя ПК.

Компьютер определяет приложение обучающегося и присылает заголовками. Первый заход занимает первую
свободную станцию, повторные возвращают ту же. Обучающийся может пересесть: если модем занят другим
компьютером, они меняются местами. Запрос без заголовка (старое приложение) сюда не попадает.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from urllib.parse import unquote

from heimdall_server.models import LabPairModem
from heimdall_server.services.rm3_progress import STATIONS, roles_of

DEVICE_FIELD_LENGTH: Final = 100
_STATION_KEYS: Final = {role.key for role in STATIONS}


@dataclass(frozen=True)
class Device:
    id: str
    name: str | None


def _clean(value: str | None) -> str:
    """Заголовок приходит в процентной записи: имя компьютера бывает кириллицей."""
    text = unquote(value or "", errors="replace")
    return "".join(ch for ch in text if ch.isprintable()).strip()[:DEVICE_FIELD_LENGTH]


def device_from_headers(device_id: str | None, device_name: str | None) -> Device | None:
    cleaned = _clean(device_id)
    return Device(cleaned, _clean(device_name) or None) if cleaned else None


def station_seats(slots: Sequence[LabPairModem], student_id: int) -> list[LabPairModem]:
    """Станции обучающегося по их номеру. Меньше двух — выбирать нечего (центр)."""
    roles = roles_of([slot.role for slot in slots])
    own = sorted(
        (
            (role.station_number, slot)
            for slot, role in zip(slots, roles, strict=True)
            if slot.student_id == student_id and role.key in _STATION_KEYS
        ),
        key=lambda item: item[0],
    )
    return [slot for _, slot in own] if len(own) > 1 else []


def seat_of(seats: Sequence[LabPairModem], device: Device) -> LabPairModem | None:
    return next((slot for slot in seats if slot.device_id == device.id), None)


def _occupy(slot: LabPairModem, device: Device) -> None:
    slot.device_id, slot.device_name = device.id, device.name


def bind_device(seats: Sequence[LabPairModem], device: Device) -> LabPairModem | None:
    """Место компьютера; нового сажает на первую свободную станцию. None — свободных мест нет."""
    if (seat := seat_of(seats, device)) is not None:
        seat.device_name = device.name or seat.device_name
        return seat
    free = next((slot for slot in seats if slot.device_id is None), None)
    if free is not None:
        _occupy(free, device)
    return free


def choose_seat(seats: Sequence[LabPairModem], device: Device, target: LabPairModem) -> None:
    """Пересадить компьютер: занявший `target` переходит на его прежнее место. У лишнего компьютера
    прежнего места нет, вытесненный им сам выберет новое, поэтому тупика не бывает."""
    current = seat_of(seats, device)
    if current is target:
        target.device_name = device.name or target.device_name
        return
    if current is not None:
        current.device_id, current.device_name = target.device_id, target.device_name
    _occupy(target, device)
