from app.disciplines import Discipline
from app.main_window import HeimdallStudentWindow
from app.models import StudentSession

SESSION = StudentSession(
    access_token="token",
    student_id=2,
    group_id=3,
    full_name="Иванов Иван Иванович",
    group_name="333",
    expires_at="2026-10-14T12:00:00+00:00",
)


class FakeController:
    def __init__(self):
        self.disciplines = []
        self.loads = 0

    def set_discipline(self, discipline):
        self.disciplines.append(discipline)

    def load_dashboard(self):
        self.loads += 1

    def load_materials(self):
        pass

    def logout(self):
        pass

    def return_to_dashboard(self):
        pass


def test_login_shows_discipline_picker_before_dashboard(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()

    window._on_authenticated(SESSION)

    assert window.stack.currentWidget() is window.discipline_screen
    assert window.controller.loads == 0
    window.close()


def test_choosing_discipline_loads_dashboard_for_that_discipline(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window.discipline_screen.discipline_selected.emit(Discipline.SKRS)

    assert window.discipline is Discipline.SKRS
    assert window.controller.disciplines == ["skrs"]
    assert window.controller.loads == 1
    window.close()


def test_background_refresh_does_not_pull_an_open_station_back_to_dashboard(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)
    window.discipline = Discipline.SKRS
    window.stack.setCurrentWidget(window.radio_screen)

    window._on_dashboard_loaded([], [])

    assert window.stack.currentWidget() is window.radio_screen
    window.close()


def test_errors_are_shown_on_the_screen_the_student_is_on(qapp):
    window = HeimdallStudentWindow()
    window.controller = FakeController()
    window._on_authenticated(SESSION)

    window._on_error("Сервер недоступен")

    assert window.discipline_screen.status_label.text() == "Сервер недоступен"
    window.close()
