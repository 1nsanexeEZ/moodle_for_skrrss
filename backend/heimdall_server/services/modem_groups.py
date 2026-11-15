"""Модемы аудитории по рабочим местам: из чего кабинет сразу собирает пары и группы занятия.

Рабочее место и роль модема читаются из названия в справочнике: «РМ № 2 · DAMA Hub», «РМ № 3 ·
Star Station № 1» (миграции 0029 и 0036); прежние «центр» и «станция № 1» тоже понимаются. Модемы
одного рабочего места идут вместе, в порядке справочника, и режутся на пары или группы по размеру
занятия; внутри группы модемы встают на места своих ролей. Поэтому inroute РМ № 2 получает роль
inroute, где бы он ни стоял в списке.

РМ № 1 — точка-точка: его модемы собираются только парами, в группы по 4 они не попадают. Модемы с
непонятным названием собираются по порядку справочника, как раньше.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from heimdall_server.services.rm2_progress import ROLES as RM2_ROLES
from heimdall_server.services.rm3_progress import ROLES as RM3_ROLES

# Рабочее место «точка-точка»: модемы только в парах.
POINT_TO_POINT: Final = 1

# Роль модема на рабочем месте по виду из названия: «hub», «inroute», «station1» …
_ROLES: Final[dict[int, frozenset[str]]] = {
    1: frozenset({"station1", "station2"}),
    2: frozenset(role.key for role in RM2_ROLES),
    3: frozenset(role.key for role in RM3_ROLES),
}
_PREFIXES: Final[dict[int, str]] = {1: "", 2: "rm2_", 3: "rm3_"}

_WORKPLACE = re.compile(r"\bРМ\s*№?\s*(\d+)", re.IGNORECASE)
_STATION = re.compile(r"(?:станция|station)\s*№?\s*(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class ClassroomPlace:
    """Где модем стоит в аудитории."""

    workplace: int  # номер РМ
    role: str | None  # значение ModemRole; None — роль из названия не понятна


def classroom_place(title: str) -> ClassroomPlace | None:
    """Рабочее место и роль модема по названию; None — название не по схеме «РМ № N · роль»."""
    found = _WORKPLACE.search(title)
    if found is None:
        return None
    workplace = int(found.group(1))
    text = title.lower()
    station = _STATION.search(text)
    if "inroute" in text:
        kind = "inroute"
    elif "центр" in text or "hub" in text:
        kind = "hub"
    elif station is not None:
        kind = f"station{station.group(1)}"
    else:
        kind = None
    role = f"{_PREFIXES.get(workplace, '')}{kind}" if kind else None
    return ClassroomPlace(workplace, role if role in _ROLES.get(workplace, ()) else None)


@dataclass(frozen=True)
class ModemEntry:
    id: int
    title: str


def _ordered(group: list[int], own: list[str | None], roles: Sequence[str]) -> list[int]:
    """Модемы группы по местам ролей занятия (`own` — роли модемов из названий). Если модемы с
    другого рабочего места, в группе первым встаёт центр (первая роль групп — центр), остальные
    идут по порядку справочника; в паре — просто по порядку."""
    if roles and sorted(str(role) for role in own) == sorted(roles):
        rank = {role: place for place, role in enumerate(roles)}
        pairs = sorted(zip(group, own, strict=True), key=lambda item: rank[str(item[1])])
        return [modem for modem, _ in pairs]
    hub = next((m for m, role in zip(group, own, strict=True) if role and "hub" in role), None)
    if len(group) > 2 and hub is not None:
        return [hub, *(modem for modem in group if modem != hub)]
    return group


def suggest_groups(
    modems: Sequence[ModemEntry], size: int, roles: Sequence[str]
) -> list[list[int]]:
    """Пары (size = 2) или группы модемов справочника для занятия с ролями `roles` по местам.

    `modems` — в порядке справочника. Неполные группы не собираются.
    """
    places = {modem.id: classroom_place(modem.title) for modem in modems}
    workplaces: dict[int | None, list[int]] = {}
    for modem in modems:
        place = places[modem.id]
        workplaces.setdefault(place.workplace if place else None, []).append(modem.id)
    groups = []
    for workplace, ids in workplaces.items():
        if size > 2 and workplace == POINT_TO_POINT:
            continue
        for start in range(0, len(ids) - size + 1, size):
            group = ids[start : start + size]
            own = [place.role if (place := places[modem]) else None for modem in group]
            groups.append(group if workplace is None else _ordered(group, own, roles))
    return groups
