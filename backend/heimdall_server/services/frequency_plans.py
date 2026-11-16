"""Частотные планы РМ № 1–3.

План № 1 у каждого РМ один, задан в коде и стоит по умолчанию на каждом рабочем месте. Остальные
планы (№ 2 и дальше) создаёт преподаватель, они хранятся в таблице frequency_plans. Выбор плана
при запуске только подставляет значения: задание пары хранится в ней целиком, его можно поправить
руками.
"""

from collections.abc import Callable, Mapping
from typing import Any, Final

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from heimdall_server.models import FrequencyPlan
from heimdall_server.services import r448tn_progress as r448tn
from heimdall_server.services import rm2_progress as rm2
from heimdall_server.services import rm3_progress as rm3

DEFAULT_PLAN: Final = 1

# Модель задания и план № 1 по топологии РМ.
PLAN_MODELS: Final[dict[str, type[BaseModel]]] = {
    "r448tn": r448tn.PairAssignment,
    rm2.TOPOLOGY: rm2.Rm2Assignment,
    rm3.TOPOLOGY: rm3.Rm3Assignment,
}
DEFAULT_ASSIGNMENTS: Final[dict[str, Callable[[], BaseModel]]] = {
    "r448tn": r448tn.default_assignment,
    rm2.TOPOLOGY: rm2.default_assignment,
    rm3.TOPOLOGY: rm3.default_assignment,
}

Plans = dict[int, BaseModel]


def with_plans(topology: str | None) -> bool:
    return topology in PLAN_MODELS


def parse_assignment(topology: str, values: Mapping[str, Any]) -> BaseModel:
    return PLAN_MODELS[topology].model_validate(values)


async def plans_of(db: AsyncSession, topology: str | None) -> Plans:
    """Все планы РМ по номерам: № 1 из кода, затем созданные преподавателем. Без планов — пусто."""
    if topology is None or not with_plans(topology):
        return {}
    plans: Plans = {DEFAULT_PLAN: DEFAULT_ASSIGNMENTS[topology]()}
    rows = await db.scalars(
        select(FrequencyPlan)
        .where(FrequencyPlan.topology == topology)
        .order_by(FrequencyPlan.number)
    )
    for row in rows:
        plans[row.number] = parse_assignment(topology, row.assignment)
    return plans


async def all_plans(db: AsyncSession) -> dict[str, Plans]:
    """Планы всех РМ по топологии — одним запросом к базе."""
    plans: dict[str, Plans] = {
        topology: {DEFAULT_PLAN: default()} for topology, default in DEFAULT_ASSIGNMENTS.items()
    }
    rows = await db.scalars(select(FrequencyPlan).order_by(FrequencyPlan.number))
    for row in rows:
        if row.topology in plans:
            plans[row.topology][row.number] = parse_assignment(row.topology, row.assignment)
    return plans


def plan_edited(plans: Plans, frequency_plan: int | None, assignment: BaseModel | None) -> bool:
    """Значения пары отличаются от её плана. Удалённый план сравнить не с чем — не отмечаем."""
    if frequency_plan is None or assignment is None:
        return False
    plan = plans.get(frequency_plan)
    return plan is not None and plan != assignment
