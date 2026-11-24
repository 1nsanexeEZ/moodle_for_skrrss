from collections import deque
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from app.api_client import ApiClient
from app.config import LOCKED_POLL_INTERVAL_MS, POLL_INTERVAL_MS
from app.material_files import material_cache_dir, material_file_name
from app.models import AttemptState, AvailableTest, Grade, Material, StudentSession


class StudentController(QObject):
    """Orchestrates authentication, test attempts, answer autosave and status polling."""

    authenticated = Signal(object)
    dashboard_loaded = Signal(object, object)
    attempt_loaded = Signal(object)
    attempt_changed = Signal(object)
    error = Signal(str)
    connection_changed = Signal(bool, str)
    materials_loaded = Signal(object)
    material_ready = Signal(object)  # путь к скачанному файлу
    material_busy = Signal(bool)

    def __init__(self, api: ApiClient, parent: QObject | None = None):
        super().__init__(parent)
        self.api = api
        self.session: StudentSession | None = None
        self.attempt: AttemptState | None = None
        # Дисциплина выбирается студентом после входа; без неё кабинет не грузится.
        self.discipline: str | None = None
        self._generation = 0
        self._answers: deque[tuple[int, list[int] | None, str | None]] = deque()
        self._saving = False
        self._submit_when_saved = False
        self._poll_inflight = False
        self._dashboard_loading = False
        # Скачивание методички отменяется своим счётчиком: смена дисциплины его не прерывает.
        self._download_id = 0
        self._downloading = False
        self._download_reply = None
        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._save_next)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.refresh_attempt)

    def authenticate(self, group_name: str, full_name: str, code: str) -> None:
        generation = self._generation

        def authenticated(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            if error:
                self.error.emit(error)
                return
            if not isinstance(data, dict):
                self.error.emit("Сервер вернул некорректный ответ при входе.")
                return
            try:
                session = StudentSession(
                    access_token=str(data["access_token"]),
                    student_id=int(data["student_id"]),
                    group_id=int(data["group_id"]),
                    full_name=str(data["full_name"]),
                    group_name=str(data["group_name"]),
                    expires_at=str(data["expires_at"]),
                )
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул неполные данные сессии: {exc}")
                return
            self.api.set_access_token(session.access_token)
            self.session = session
            self.authenticated.emit(session)

        self.api.login_student(group_name, full_name, code, authenticated)

    def set_discipline(self, discipline: str) -> None:
        # Ответы прежней дисциплины уже не нужны: отменяем их и разрешаем новую загрузку.
        self.discipline = discipline
        self._dashboard_loading = False
        self._generation += 1

    def load_dashboard(self) -> None:
        if self.session is None or self.discipline is None or self._dashboard_loading:
            return
        self._dashboard_loading = True
        generation = self._generation
        received: dict[str, object] = {}
        completed: set[str] = set()
        failures: list[str] = []

        def receive(key: str, data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            completed.add(key)
            if error:
                failures.append(error)
            else:
                received[key] = data
            if len(completed) == 2:
                self._dashboard_loading = False
                if failures:
                    self.error.emit(failures[0])
                    return
                tests_data = received.get("tests")
                grades_data = received.get("grades")
                if not isinstance(tests_data, list) or not isinstance(grades_data, list):
                    self.error.emit("Сервер вернул некорректные данные кабинета.")
                    return
                try:
                    tests = [AvailableTest.from_json(item) for item in tests_data]
                    grades = [Grade.from_json(item) for item in grades_data]
                except (KeyError, TypeError, ValueError) as exc:
                    self.error.emit(f"Не удалось прочитать данные кабинета: {exc}")
                    return
                self.dashboard_loaded.emit(tests, grades)

        self.api.get_available(
            lambda data, err: receive("tests", data, err), discipline=self.discipline
        )
        self.api.get_grades(lambda data, err: receive("grades", data, err))

    def load_materials(self) -> None:
        if self.session is None:
            return
        generation = self._generation

        def loaded(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            if error:
                self.error.emit(error)
                return
            if not isinstance(data, list):
                self.error.emit("Сервер вернул некорректный список методичек.")
                return
            try:
                materials = [Material.from_json(item) for item in data]
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Не удалось прочитать список методичек: {exc}")
                return
            self.materials_loaded.emit(materials)

        self.api.get_materials(loaded)

    def download_material(self, material: Material) -> None:
        """Скачать файл во временную папку; когда он готов, придёт `material_ready`."""
        # Пока идёт тест, методички закрыты: окно программы не должно появиться поверх экзамена.
        if self.session is None or self.attempt is not None or self._downloading:
            return
        try:
            target = material_cache_dir() / material_file_name(material.id, material.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            # Файл не меняется на сервере, а уже открытый Word не даст записать его заново.
            cached = target.is_file() and target.stat().st_size == material.size_bytes
        except ValueError as exc:
            self.error.emit(str(exc))
            return
        except OSError as exc:
            self.error.emit(f"Не удалось сохранить файл: {exc}")
            return
        if cached:
            self.material_ready.emit(target)
            return

        self._download_id += 1
        download_id = self._download_id
        self._downloading = True
        self.material_busy.emit(True)

        def finished(error: str | None) -> None:
            if download_id != self._download_id:
                return
            self._downloading = False
            self._download_reply = None
            self.material_busy.emit(False)
            if error:
                self.error.emit(error)
            else:
                self.material_ready.emit(target)

        reply = self.api.download_material(material.id, target, finished)
        if self._downloading:
            self._download_reply = reply

    def cancel_material_download(self) -> None:
        if not self._downloading:
            return
        self._download_id += 1
        self._downloading = False
        reply, self._download_reply = self._download_reply, None
        if reply is not None:
            reply.abort()
        self.material_busy.emit(False)

    def open_attempt(self, test: AvailableTest) -> None:
        # Запрос файла не должен успеть завершиться и открыть программу уже на экзамене.
        self.cancel_material_download()
        self._answers.clear()
        self._saving = False
        self._submit_when_saved = False
        generation = self._generation

        def opened(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            if error:
                self.error.emit(error)
                return
            try:
                self.attempt = AttemptState.from_json(data)
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул некорректную попытку: {exc}")
                return
            self.attempt_loaded.emit(self.attempt)
            self._start_polling()

        self.api.start_attempt(test.session_id, opened)

    def refresh_attempt(self) -> None:
        if self.attempt is None or self._poll_inflight:
            return
        self._poll_inflight = True
        generation = self._generation
        attempt_id = self.attempt.attempt_id

        def refreshed(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            self._poll_inflight = False
            if error:
                self.connection_changed.emit(False, error)
                return
            try:
                state = AttemptState.from_json(data)
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул некорректный статус попытки: {exc}")
                return
            self.attempt = state
            if state.status != "in_progress":
                self._answers.clear()
                self._submit_when_saved = False
            if state.is_finished:
                self._poll_timer.stop()
            self._set_poll_interval(state)
            self.attempt_changed.emit(state)

        self.api.get_attempt(attempt_id, refreshed)

    def save_answer(
        self, question_id: int, selected_option_ids: list[int] | None, text_value: str | None
    ) -> None:
        if self.attempt is None or self.attempt.status != "in_progress":
            return
        question = next((q for q in self.attempt.questions if q.id == question_id), None)
        if question is not None:
            question.selected_option_ids = selected_option_ids or []
            question.text_value = text_value or ""
        answer = (question_id, selected_option_ids, text_value)
        for index, pending in enumerate(self._answers):
            if pending[0] == question_id:
                self._answers[index] = answer
                break
        else:
            self._answers.append(answer)
        self._save_next()

    def _save_next(self) -> None:
        if self.attempt is not None and self.attempt.status != "in_progress":
            self._answers.clear()
            self._submit_when_saved = False
            return
        if self._saving or not self._answers or self.attempt is None:
            if not self._saving and not self._answers and self._submit_when_saved:
                self._send_submit()
            return

        self._saving = True
        question_id, selected_ids, text_value = self._answers[0]
        generation = self._generation

        def saved(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            self._saving = False
            if error:
                self.connection_changed.emit(False, error)
                if self.attempt is not None and self.attempt.status == "in_progress":
                    self._retry_timer.start(1_000)
                else:
                    self._answers.clear()
                return
            self._answers.popleft()
            self.connection_changed.emit(True, "Ответ сохранён")
            try:
                self.attempt = AttemptState.from_json(data)
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул некорректный ответ при сохранении: {exc}")
                return
            self._set_poll_interval(self.attempt)
            self.attempt_changed.emit(self.attempt)
            self._save_next()

        self.api.save_answer(self.attempt.attempt_id, question_id, selected_ids, text_value, saved)

    def submit_attempt(self) -> None:
        self._submit_when_saved = True
        self._save_next()

    def _send_submit(self) -> None:
        if self.attempt is None:
            return
        self._submit_when_saved = False
        generation = self._generation

        def submitted(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                return
            if error:
                self.error.emit(error)
                return
            try:
                self.attempt = AttemptState.from_json(data)
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул некорректный результат: {exc}")
                return
            self._poll_timer.stop()
            self.attempt_changed.emit(self.attempt)

        self.api.submit_attempt(self.attempt.attempt_id, submitted)

    def report_violation(
        self, event_type: str, description: str, done: Callable[[bool], None]
    ) -> None:
        """Сообщить о попытке списать: сервер блокирует попытку, решает преподаватель."""
        if self.attempt is None or self.attempt.status != "in_progress":
            done(False)
            return
        generation = self._generation

        def reported(data: object | None, error: str | None) -> None:
            if generation != self._generation:
                done(False)
                return
            if error:
                self.connection_changed.emit(False, error)
                done(False)
                return
            done(True)
            try:
                self.attempt = AttemptState.from_json(data)
            except (KeyError, TypeError, ValueError) as exc:
                self.error.emit(f"Сервер вернул некорректный статус попытки: {exc}")
                return
            if self.attempt.status != "in_progress":
                self._answers.clear()
                self._submit_when_saved = False
            self._set_poll_interval(self.attempt)
            self.attempt_changed.emit(self.attempt)

        self.api.report_event(
            self.attempt.attempt_id, event_type, {"description": description}, reported
        )

    def _start_polling(self) -> None:
        self._set_poll_interval(self.attempt)
        self._poll_timer.start()

    def _set_poll_interval(self, state: AttemptState | None) -> None:
        interval = (
            LOCKED_POLL_INTERVAL_MS
            if state is not None and state.status == "locked"
            else POLL_INTERVAL_MS
        )
        self._poll_timer.setInterval(interval)

    def return_to_dashboard(self) -> None:
        self._poll_timer.stop()
        self._retry_timer.stop()
        self._generation += 1
        self._answers.clear()
        self._saving = False
        self._submit_when_saved = False
        self.attempt = None
        self.load_dashboard()

    def logout(self) -> None:
        self.cancel_material_download()
        self._poll_timer.stop()
        self._retry_timer.stop()
        self._generation += 1
        self._answers.clear()
        self._saving = False
        self._submit_when_saved = False
        self.attempt = None
        self.session = None
        self.discipline = None
        self.api.set_access_token(None)
