from app.models import AttemptState, Option, Question
from app.ui.exam_screen import ExamScreen


def _attempt(**overrides) -> AttemptState:
    values = {
        "attempt_id": 11,
        "status": "in_progress",
        "deadline_at": "2026-10-12T12:00:00+00:00",
        "server_time": "2026-10-12T11:30:00+00:00",
        "test_title": "Основы радиосвязи",
        "time_limit_sec": 1800,
        "show_result_to_student": True,
        "questions": [
            Question(
                id=1,
                type="single",
                text="Какая единица измерения частоты?",
                points=1,
                options=[Option(id=21, text="Гц"), Option(id=22, text="Вольт")],
            )
        ],
        "grade": None,
        "score": None,
        "max_score": None,
    }
    values.update(overrides)
    return AttemptState(**values)


def _questions(count: int) -> list[Question]:
    return [
        Question(
            id=index,
            type="single",
            text=f"Вопрос {index}",
            points=1,
            options=[Option(id=index * 10, text="Да"), Option(id=index * 10 + 1, text="Нет")],
        )
        for index in range(1, count + 1)
    ]


def test_exam_screen_renders_attempt_and_restores_after_lock():
    screen = ExamScreen()
    screen.show_attempt(_attempt())

    assert screen.test_title.text() == "Основы радиосвязи"
    assert screen.question_text.text() == "Какая единица измерения частоты?"
    assert not screen.is_locked
    assert not screen.submit_button.isHidden()

    screen.show_locked()
    assert screen.is_locked
    assert screen.question_card.isHidden()
    assert "Ожидайте решения преподавателя" in screen.status_banner.text()

    screen.show_attempt(_attempt())
    assert not screen.is_locked
    assert not screen.question_card.isHidden()
    assert not screen.submit_button.isHidden()


def test_exam_screen_displays_server_result_only_when_present():
    screen = ExamScreen()
    screen.show_result(_attempt(status="submitted", grade=5, score=5, max_score=5))
    assert "Ваша оценка: 5" in screen.status_banner.text()
    assert not screen.return_button.isHidden()

    screen.show_result(
        _attempt(
            status="submitted",
            grade=None,
            score=None,
            max_score=None,
            show_result_to_student=False,
        )
    )
    assert "Результат будет доступен в журнале" in screen.status_banner.text()


def test_exam_screen_reset_opens_first_question_and_resume_keeps_position():
    screen = ExamScreen()
    screen.show_attempt(_attempt(questions=_questions(3)), reset=True)
    assert screen._question_index == 0

    screen._question_index = 2
    screen.show_attempt(_attempt(questions=_questions(3)))
    assert screen._question_index == 2

    screen.show_attempt(_attempt(questions=_questions(3)), reset=True)
    assert screen._question_index == 0
