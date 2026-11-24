"""ПРЗ: рассадка обучающихся по РМ и смена мест по кругу.

Рассадка смены — {lab_key: [student_id, …]}. В следующей смене обучающиеся каждого РМ переходят на
следующее РМ по порядку ПРЗ, с последнего — на первое: РМ № 1 → № 2 → № 3 → № 1. Обучающихся на РМ
сколько угодно (обычно по двое), РМ в ПРЗ — от двух.
"""

from collections.abc import Mapping, Sequence

Seating = dict[str, list[int]]


def short_title(title: str) -> str:
    """«РМ № 1. Точка-точка» → «РМ № 1»: в таблицах ПРЗ полное название не помещается."""
    head = title.split(".", 1)[0].strip()
    return head or title


def rotate(seating: Mapping[str, Sequence[int]], lab_keys: Sequence[str]) -> Seating:
    """Рассадка следующей смены: обучающиеся РМ с номером i садятся на РМ i + 1, с последнего — на
    первое."""
    count = len(lab_keys)
    return {
        lab_keys[(index + 1) % count]: list(seating.get(key, []))
        for index, key in enumerate(lab_keys)
    }


def default_seating(lab_keys: Sequence[str], student_ids: Sequence[int]) -> Seating:
    """Обучающиеся по списку поровну на РМ по порядку: 6 обучающихся на 3 РМ — по двое."""
    count = len(lab_keys)
    per_rm, extra = divmod(len(student_ids), count)
    seating: Seating = {}
    start = 0
    for index, key in enumerate(lab_keys):
        size = per_rm + (1 if index < extra else 0)
        seating[key] = list(student_ids[start : start + size])
        start += size
    return seating


def seating_error(seating: Mapping[str, Sequence[int]], lab_keys: Sequence[str]) -> str | None:
    """Ошибка рассадки или None: РМ только из ПРЗ, обучающийся — на одном РМ, хотя бы один на РМ."""
    unknown = set(seating) - set(lab_keys)
    if unknown:
        return "В рассадке РМ, которого нет в практическом занятии"
    students = [student_id for ids in seating.values() for student_id in ids]
    if not students:
        return "Рассадите хотя бы одного обучающегося"
    if len(students) != len(set(students)):
        return "Каждый обучающийся сидит только на одном РМ"
    return None


def normalized(seating: Mapping[str, Sequence[int]], lab_keys: Sequence[str]) -> Seating:
    """Рассадка со всеми РМ ПРЗ по порядку: у пустого РМ — пустой список."""
    return {key: list(seating.get(key, [])) for key in lab_keys}
