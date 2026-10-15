from app.controllers import StudentController
from app.models import StudentSession


class FakeApi:
    def __init__(self):
        self.token = None
        self.answers = []
        self.submissions = 0
        self.requested_disciplines = []

    def set_access_token(self, token):
        self.token = token

    def get_available(self, callback, discipline=None):
        self.requested_disciplines.append(discipline)
        callback(
            [
                {
                    "session_id": 17,
                    "test_title": "Основы радиосвязи",
                    "description": None,
                    "question_count": 1,
                    "time_limit_sec": 600,
                    "attempt_id": None,
                    "attempt_status": None,
                }
            ],
            None,
        )

    def get_grades(self, callback):
        callback([], None)

    def start_attempt(self, session_id, callback):
        assert session_id == 17
        callback(_attempt(), None)

    def save_answer(self, attempt_id, question_id, selected_ids, text_value, callback):
        self.answers.append((attempt_id, question_id, selected_ids, text_value))
        callback(_attempt(selected_option_ids=selected_ids), None)

    def submit_attempt(self, attempt_id, callback):
        self.submissions += 1
        callback(_attempt(status="submitted", grade=5, score=1, max_score=1), None)


def _attempt(
    *,
    status="in_progress",
    selected_option_ids=None,
    grade=None,
    score=None,
    max_score=None,
):
    return {
        "attempt_id": 55,
        "status": status,
        "deadline_at": "2026-10-12T12:00:00+00:00",
        "server_time": "2026-10-12T11:30:00+00:00",
        "test_title": "Основы радиосвязи",
        "time_limit_sec": 1800,
        "show_result_to_student": True,
        "questions": [
            {
                "id": 7,
                "type": "single",
                "text": "Какая единица измерения частоты?",
                "points": 1,
                "options": [{"id": 31, "text": "Гц"}],
                "selected_option_ids": selected_option_ids,
                "text_value": None,
            }
        ],
        "grade": grade,
        "score": score,
        "max_score": max_score,
    }


def test_controller_loads_test_saves_answers_and_submits():
    api = FakeApi()
    controller = StudentController(api)
    controller.session = StudentSession(
        access_token="token",
        student_id=2,
        group_id=3,
        full_name="Иванов Иван",
        group_name="333",
        expires_at="2026-10-12T12:00:00+00:00",
    )
    dashboard = []
    attempt_states = []
    controller.dashboard_loaded.connect(lambda tests, grades: dashboard.append((tests, grades)))
    controller.attempt_loaded.connect(attempt_states.append)
    controller.attempt_changed.connect(attempt_states.append)

    controller.set_discipline("skrs")
    controller.load_dashboard()
    assert len(dashboard) == 1
    tests, grades = dashboard[0]
    assert len(tests) == 1
    assert tests[0].session_id == 17
    assert tests[0].test_title == "Основы радиосвязи"
    assert grades == []

    controller.open_attempt(tests[0])
    assert attempt_states[-1].attempt_id == 55
    controller.save_answer(7, [31], None)
    assert api.answers == [(55, 7, [31], None)]
    controller.submit_attempt()
    assert api.submissions == 1
    assert attempt_states[-1].status == "submitted"
    assert attempt_states[-1].grade == 5
    controller._poll_timer.stop()


def test_controller_loads_dashboard_only_for_the_chosen_discipline():
    api = FakeApi()
    controller = StudentController(api)
    controller.session = StudentSession(
        access_token="token",
        student_id=2,
        group_id=3,
        full_name="Иванов Иван",
        group_name="333",
        expires_at="2026-10-12T12:00:00+00:00",
    )
    dashboard = []
    controller.dashboard_loaded.connect(lambda tests, grades: dashboard.append(tests))

    controller.load_dashboard()
    assert api.requested_disciplines == []
    assert dashboard == []

    controller.set_discipline("skrrss")
    controller.load_dashboard()
    assert api.requested_disciplines == ["skrrss"]
    assert len(dashboard) == 1
