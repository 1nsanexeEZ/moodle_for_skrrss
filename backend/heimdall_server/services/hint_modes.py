"""Режим подсказок на запуске РМ: сколько из задания (services/lab_tasks) видит обучающийся.

- training («Обучение») — задание целиком: значения и подробные шаги, куда нажать и что вписать.
- basic («Базовые подсказки») — значения и краткий порядок действий: от каждого шага остаётся
  первая строка (что открыть и что там настроить), подробности убираются.
- control («Контроль») — только задание: цель и значения, без шагов. Обучающийся не видит ни процент
  выполнения, ни следующий этап: по ним можно подбирать настройку. Процент видит преподаватель.

Шаг задания — строки через «\\n», первая — заголовок (см. lab_tasks), поэтому выжимка получается
из тех же шагов и всегда с ними согласована.
"""

import re
from typing import Final, get_args

from heimdall_server.schemas.labs import HintMode, LabTaskOut, LabTaskSection

HINT_MODES: Final[tuple[str, ...]] = get_args(HintMode)
DEFAULT_HINT_MODE: Final = "training"

HINT_MODE_TITLES: Final[dict[str, str]] = {
    "training": "Обучение",
    "basic": "Базовые подсказки",
    "control": "Контроль",
}

# Предложение цели про порядок шагов: в контроле шагов нет, и оно только путает.
_STEPS_SENTENCE = re.compile(r"\s*[^.]*шаги по порядку[^.]*\.", re.IGNORECASE)


def hint_mode_of(value: str | None) -> HintMode:
    """Режим из БД; неизвестное значение — обучение, как у запусков до режимов."""
    return value if value in HINT_MODES else DEFAULT_HINT_MODE  # type: ignore[return-value]


def shows_progress(mode: str | None) -> bool:
    """Видит ли обучающийся процент выполнения и следующий этап."""
    return hint_mode_of(mode) != "control"


def _brief_step(step: str) -> str:
    return step.split("\n", 1)[0].strip()


def apply_hint_mode(task: LabTaskOut | None, mode: str | None) -> LabTaskOut | None:
    """Задание для обучающегося в режиме запуска."""
    current = hint_mode_of(mode)
    if task is None or current == "training":
        return task
    if current == "basic":
        sections = [
            LabTaskSection(
                title=section.title,
                params=section.params,
                steps=[brief for step in section.steps if (brief := _brief_step(step))],
            )
            for section in task.sections
        ]
        return LabTaskOut(goal=task.goal, sections=sections)
    return LabTaskOut(
        goal=_STEPS_SENTENCE.sub("", task.goal).strip(),
        sections=[
            LabTaskSection(title=section.title, params=section.params, steps=[])
            for section in task.sections
        ],
    )
