"""Серверная проверка ответов и подсчёт оценки 2–5.

Весь подсчёт происходит только здесь, на сервере. Клиент присылает выбранные варианты
или введённый текст/число — но никогда не узнаёт, правильно ли это, до завершения теста.
"""

from heimdall_server.models import Question


def normalize_text(value: str) -> str:
    """Для текстовых ответов: без учёта регистра и лишних пробелов."""
    return " ".join(value.split()).casefold()


def check_number(question: Question, raw: str) -> bool:
    try:
        value = float(raw.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return False
    if question.number_value is None:
        return False
    tolerance = question.tolerance or 0.0
    if question.tolerance_mode == "percent":
        allowed = abs(question.number_value) * tolerance / 100
    else:
        allowed = tolerance
    return abs(value - question.number_value) <= allowed + 1e-9


def grade_answer(
    question: Question,
    selected_option_ids: list[int] | None,
    text_value: str | None,
) -> tuple[bool, float]:
    """Возвращает (правильно ли, сколько баллов). Частичных баллов нет: всё или ничего."""
    correct = False
    if question.type in ("single", "multiple"):
        correct_ids = {opt.id for opt in question.options if opt.is_correct}
        chosen = set(selected_option_ids or [])
        # Для single засчитываем только один верный вариант и ничего лишнего.
        correct = bool(correct_ids) and chosen == correct_ids
    elif question.type == "text":
        if text_value is not None and question.accepted_answers:
            accepted = {normalize_text(a) for a in question.accepted_answers}
            correct = normalize_text(text_value) in accepted
    elif question.type == "number":
        correct = text_value is not None and check_number(question, text_value)
    return correct, float(question.points) if correct else 0.0


def grade_to_value(score: float, max_score: float, thresholds: dict[str, int]) -> int:
    """Процент правильных → оценка 2–5 по порогам теста."""
    if max_score <= 0:
        return 2
    percent = score / max_score * 100
    for value in (5, 4, 3):
        if percent >= thresholds.get(str(value), DEFAULT_FALLBACK[value]):
            return value
    return 2


DEFAULT_FALLBACK = {5: 90, 4: 75, 3: 60}
