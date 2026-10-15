"""Дисциплины курса, которую студент выбирает после входа.

СКРРСС — спутниковые модемы (лабораторные по UHP-20X), СКРС — эмулятор радиостанций.
Значения совпадают с ключами дисциплин на сервере.
"""

from enum import StrEnum


class Discipline(StrEnum):
    SKRRSS = "skrrss"
    SKRS = "skrs"


DISCIPLINE_TITLES: dict[Discipline, str] = {
    Discipline.SKRRSS: "СКРРСС",
    Discipline.SKRS: "СКРС",
}

DISCIPLINE_HINTS: dict[Discipline, str] = {
    Discipline.SKRRSS: "Спутниковые модемы: проверка пары UHP-20X",
    Discipline.SKRS: "Радиостанции: работа с эмулятором станции",
}
