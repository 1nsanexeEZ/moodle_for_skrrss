from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QByteArray, QPoint, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.api_client import ApiClient
from app.config import APP_NAME, APP_VERSION, DEFAULT_SERVER_PORT, RELEASE_DATE
from app.controllers import StudentController
from app.device import device_identity
from app.disciplines import DISCIPLINE_TITLES, Discipline
from app.discovery import ServerDiscovery
from app.integrity import (
    BLOCKED_KEYS,
    CLOSE_ATTEMPT,
    IntegrityMonitor,
    KeyboardGuard,
    Violation,
    WindowSnapshot,
    classify,
)
from app.labs.agent import LabAgent
from app.models import AttemptState, AvailableTest, Material, StudentSession
from app.netinfo import collect as collect_netinfo
from app.radio.air_bridge import AirBridge
from app.radio.emulator import open_emulator as open_emulator_page
from app.ui.dashboard_screen import DashboardScreen
from app.ui.discipline_screen import DisciplineScreen
from app.ui.exam_screen import ExamScreen
from app.ui.login_screen import LoginScreen
from app.ui.resources import app_icon, app_pixmap
from app.ui.styles import SCROLLBAR_STYLES

# Размеры окна в логических пикселях: Qt сам умножает их на масштаб Windows.
PREFERRED_SIZE = (760, 780)
MINIMUM_SIZE = (560, 480)
SCREEN_MARGIN = 24
# Заголовок окна Windows не входит в resize(): оставляем под него место.
TITLE_BAR_RESERVE = 40
# Ширина полосы у края окна, за которую его растягивают мышью: рамка Windows 10 почти невидима.
RESIZE_EDGE = 6
# Размер и место окна между запусками.
GEOMETRY_KEY = "window/geometry"
# Как часто после входа отправлять адрес, маску и шлюз: обучающийся меняет их по ходу занятия.
NETINFO_INTERVAL_MS = 60_000
# Как часто на тесте проверять, что окно теста на месте: активно, на весь экран, не свёрнуто.
INTEGRITY_CHECK_MS = 250


class HeimdallStudentWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.api_client: ApiClient | None = None
        self.controller: StudentController | None = None
        self.discipline: Discipline | None = None
        # Фоновая работа выбранной дисциплины: LabAgent для СКРРСС, мост «Эфир» для СКРС.
        self.runtime: LabAgent | AirBridge | None = None
        self.server_url: str | None = None
        self.student_session: StudentSession | None = None
        self.discovery = ServerDiscovery(self)
        self._request_generation = 0

        self.setWindowTitle("Heimdall — студент")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(*MINIMUM_SIZE)

        self.stack = QStackedWidget()
        self.login_screen = LoginScreen(self)
        self.discipline_screen = DisciplineScreen()
        self.dashboard_screen = DashboardScreen()
        self.exam_screen = ExamScreen()
        self.login_screen.set_icon(app_pixmap(52))
        self.discipline_screen.set_icon(app_pixmap(46))
        self.dashboard_screen.set_icon(app_pixmap(46))
        for screen in (
            self.login_screen,
            self.discipline_screen,
            self.dashboard_screen,
            self.exam_screen,
        ):
            self.stack.addWidget(screen)

        self.discipline_screen.discipline_selected.connect(self.choose_discipline)
        self.discipline_screen.logout_requested.connect(self.logout)
        self.discipline_screen.material_requested.connect(self.open_material)
        self.discipline_screen.materials_refresh_requested.connect(self.refresh_materials)
        self.dashboard_screen.start_test.connect(self.open_test)
        self.dashboard_screen.refresh_requested.connect(self.refresh_dashboard)
        self.dashboard_screen.switch_discipline_requested.connect(self.show_discipline_picker)
        self.dashboard_screen.open_emulator_requested.connect(self.open_emulator)
        self.dashboard_screen.material_requested.connect(self.open_material)
        self.dashboard_screen.logout_requested.connect(self.logout)
        self.exam_screen.answer_changed.connect(self.save_answer)
        self.exam_screen.submit_requested.connect(self.submit_attempt)
        self.exam_screen.return_requested.connect(self.return_to_dashboard)

        self.dashboard_refresh_timer = QTimer(self)
        self.dashboard_refresh_timer.setInterval(15_000)
        self.dashboard_refresh_timer.timeout.connect(self.refresh_dashboard)
        self.netinfo_timer = QTimer(self)
        self.netinfo_timer.setInterval(NETINFO_INTERVAL_MS)
        self.netinfo_timer.timeout.connect(self.send_netinfo)
        # Контроль честности на тесте: окно, клавиши переключения, попытка закрыть программу.
        self.integrity = IntegrityMonitor()
        # Хук клавиатуры должен ответить Windows сразу: отправку откладываем в цикл событий Qt.
        self.keyboard_guard = KeyboardGuard(lambda: QTimer.singleShot(0, self._on_blocked_keys))
        self._exam_guarded = False
        self.integrity_timer = QTimer(self)
        self.integrity_timer.setInterval(INTEGRITY_CHECK_MS)
        self.integrity_timer.timeout.connect(self._check_integrity)

        # Если экран не вмещает содержимое (ноутбук 1366×768, масштаб 150 % на Full HD), окно
        # прокручивается, а не сжимает поля и кнопки друг на друга.
        self.scroll = QScrollArea()
        self.scroll.setStyleSheet(SCROLLBAR_STYLES)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.stack)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)
        # Версия внизу окна на всех экранах: по ней видно, какая сборка стоит на компьютере.
        # Справа — уголок, за который окно растягивают.
        self.footer = QWidget(objectName="footer")
        self.footer.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.footer.setStyleSheet("QWidget#footer { background: #eef2f7; }")
        footer_layout = QHBoxLayout(self.footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(0)
        self.version_label = QLabel(f"{APP_NAME} {APP_VERSION} от {RELEASE_DATE}")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.version_label.setStyleSheet(
            "QLabel { color: #8a98ab; background: transparent; font-size: 11px; padding: 3px; }"
        )
        self.size_grip = QSizeGrip(self.footer)
        # Пустое место слева той же ширины, что уголок: подпись версии остаётся по центру.
        footer_layout.addSpacing(self.size_grip.sizeHint().width())
        footer_layout.addWidget(self.version_label, 1)
        footer_layout.addWidget(
            self.size_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight
        )
        layout.addWidget(self.footer)
        # Движение мыши у края окна приходит сюда: курсор меняется на стрелки растягивания.
        for widget in (self, self.scroll, self.scroll.viewport(), self.stack, self.footer):
            widget.setMouseTracking(True)
        for index in range(self.stack.count()):
            self.stack.widget(index).setMouseTracking(True)
        self.version_label.setMouseTracking(True)
        self.stack.currentChanged.connect(self._fit_stack_to_current)
        self.stack.setCurrentWidget(self.login_screen)
        self._fit_stack_to_current()
        self._restore_geometry()

    def _fit_stack_to_current(self, _index: int = -1) -> None:
        """Минимальный размер окна — по открытому экрану, а не по самому большому из всех."""
        current = self.stack.currentWidget()
        for index in range(self.stack.count()):
            page = self.stack.widget(index)
            policy = QSizePolicy.Policy.Preferred if page is current else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)

    def _fit_to_screen(self) -> None:
        """Окно не больше свободной части экрана: заголовок и кнопки не уходят за край."""
        screen = self.screen()
        if screen is None:
            self.resize(*PREFERRED_SIZE)
            return
        available = screen.availableGeometry()
        width = min(PREFERRED_SIZE[0], available.width() - SCREEN_MARGIN)
        height = min(PREFERRED_SIZE[1], available.height() - SCREEN_MARGIN - TITLE_BAR_RESERVE)
        width = max(width, MINIMUM_SIZE[0])
        height = max(height, MINIMUM_SIZE[1])
        self.resize(width, height)
        self.move(
            available.x() + max(0, (available.width() - width) // 2),
            available.y() + max(0, (available.height() - height - TITLE_BAR_RESERVE) // 2),
        )

    def _restore_geometry(self) -> None:
        """Размер и место, которые обучающийся оставил в прошлый раз; если их нет — по экрану."""
        saved = QSettings(APP_NAME, "StudentApp").value(GEOMETRY_KEY)
        if isinstance(saved, QByteArray) and not saved.isEmpty() and self.restoreGeometry(saved):
            return
        self._fit_to_screen()

    def _remember_geometry(self) -> None:
        # Полный экран теста не запоминаем: после теста окно возвращается к своему размеру.
        if self.isFullScreen() or self.windowFlags() & Qt.WindowType.FramelessWindowHint:
            return
        QSettings(APP_NAME, "StudentApp").setValue(GEOMETRY_KEY, self.saveGeometry())

    def _resize_edges(self, pos: QPoint) -> Qt.Edge:
        """Края окна, у которых стоит курсор. Развёрнутое и полноэкранное окно не растягивают."""
        edges = Qt.Edge(0)
        if self.isFullScreen() or self.isMaximized():
            return edges
        if pos.x() < RESIZE_EDGE:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - RESIZE_EDGE:
            edges |= Qt.Edge.RightEdge
        if pos.y() < RESIZE_EDGE:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - RESIZE_EDGE:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _connect_api(self, base_url: str) -> None:
        self._request_generation += 1
        self.netinfo_timer.stop()
        if self.controller is not None:
            self.controller.logout()
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.set_access_token(None)
            self.api_client.deleteLater()
        self.server_url = base_url.rstrip("/")
        self.api_client = ApiClient(self.server_url, self)
        self.api_client.set_device(*device_identity())
        self.controller = StudentController(self.api_client, self)
        self.controller.authenticated.connect(self._on_authenticated)
        self.controller.dashboard_loaded.connect(self._on_dashboard_loaded)
        self.controller.attempt_loaded.connect(self._on_attempt_loaded)
        self.controller.attempt_changed.connect(self._on_attempt_changed)
        self.controller.error.connect(self._on_error)
        self.controller.connection_changed.connect(self._on_connection_changed)
        self.controller.materials_loaded.connect(self.discipline_screen.set_materials)
        self.controller.material_busy.connect(self.discipline_screen.set_material_busy)
        self.controller.material_busy.connect(self.dashboard_screen.lab_card.set_material_busy)
        self.controller.material_ready.connect(self._open_material_file)

    def connect_to_server(self) -> None:
        host = self.login_screen.host_edit.text().strip()
        port_text = self.login_screen.port_edit.text().strip()
        if not host or "/" in host or "://" in host or " " in host:
            self.login_screen.set_status("Введите IP-адрес или имя сервера без http://.", True)
            return
        try:
            port = int(port_text)
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.login_screen.set_status("Порт должен быть числом от 1 до 65535.", True)
            return

        host = host.strip("[]")
        host_part = f"[{host}]" if ":" in host else host
        self._check_server(f"http://{host_part}:{port}")

    def search_for_server(self) -> None:
        self.login_screen.set_busy(True)
        self.login_screen.set_status("Ищем Heimdall Server в локальной сети…")

        def discovered(server) -> None:
            self.login_screen.set_busy(False)
            if server is None:
                self.login_screen.set_status(
                    "Сервер не найден. Проверьте, что он запущен в той же сети, "
                    "или введите IP и порт вручную.",
                    True,
                )
                return
            parsed = urlsplit(server.base_url)
            self.login_screen.host_edit.setText(parsed.hostname or "")
            self.login_screen.port_edit.setText(str(parsed.port or DEFAULT_SERVER_PORT))
            self._check_server(server.base_url)

        self.discovery.search(discovered)

    def _check_server(self, base_url: str) -> None:
        self._connect_api(base_url)
        assert self.api_client is not None
        self.login_screen.set_busy(True)
        self.login_screen.set_status(f"Проверяем сервер {base_url}…")
        generation = self._request_generation

        def checked(data: object | None, error: str | None) -> None:
            if generation != self._request_generation:
                return
            self.login_screen.set_busy(False)
            if error:
                self._disconnect_api()
                self.login_screen.set_status(
                    f"Не удалось подключиться. Проверьте адрес и порт. {error}", True
                )
                return
            if not isinstance(data, dict) or data.get("app") != "Heimdall":
                self._disconnect_api()
                self.login_screen.set_status(
                    "По указанному адресу не найден сервер Heimdall.", True
                )
                return
            self.login_screen.show_student_form(base_url)

        self.api_client.check_server(checked)

    def login_student(self) -> None:
        if self.controller is None:
            self.login_screen.set_status("Сначала подключитесь к серверу.", True)
            return
        group_name = self.login_screen.group_edit.text().strip()
        full_name = " ".join(self.login_screen.name_edit.text().split())
        code = self.login_screen.code_edit.text().strip()
        if not group_name or not full_name or not code:
            self.login_screen.set_status("Заполните группу, ФИО и код доступа.", True)
            return
        if len(code) < 4:
            self.login_screen.set_status("Код доступа должен содержать не менее 4 символов.", True)
            return

        self.login_screen.set_busy(True)
        self.login_screen.set_status("Проверяем данные студента…")
        self.controller.authenticate(group_name, full_name, code)

    def _on_authenticated(self, session: StudentSession) -> None:
        self.student_session = session
        self.login_screen.set_busy(False)
        self.send_netinfo()
        self.netinfo_timer.start()
        self.show_discipline_picker()

    def send_netinfo(self) -> None:
        """Адрес, маска и шлюз этого компьютера — во вкладку «Сеть обучающихся» кабинета."""
        if self.api_client is None or self.student_session is None:
            self.netinfo_timer.stop()
            return
        # Ошибку не показываем: сведения о сети нужны преподавателю, обучающемуся они не мешают.
        self.api_client.send_netinfo(collect_netinfo(), lambda _data, _error: None)

    def show_discipline_picker(self) -> None:
        self.dashboard_refresh_timer.stop()
        self._stop_runtime()
        self.discipline_screen.set_status("Выберите дисциплину, по которой будете работать.")
        self.stack.setCurrentWidget(self.discipline_screen)
        self.refresh_materials()

    def refresh_materials(self) -> None:
        if self.controller is not None:
            self.controller.load_materials()

    def _exam_active(self) -> bool:
        attempt_open = self.controller is not None and self.controller.attempt is not None
        return attempt_open or self.stack.currentWidget() is self.exam_screen

    def open_material(self, material: Material) -> None:
        if self.controller is not None and not self._exam_active():
            self.controller.download_material(material)

    def _open_material_file(self, path: Path) -> None:
        # Внешняя программа вышла бы поверх полноэкранного теста.
        if self._exam_active():
            return
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            screen = (
                self.dashboard_screen
                if self.stack.currentWidget() is self.dashboard_screen
                else self.discipline_screen
            )
            screen.set_status("Методичка открыта в отдельной программе.")
        else:
            self._on_error("Не удалось открыть файл: нет подходящей программы.")

    def choose_discipline(self, discipline: Discipline) -> None:
        if self.controller is None or self.student_session is None:
            return
        self.discipline = discipline
        self._stop_runtime()
        self.controller.set_discipline(discipline.value)
        self.dashboard_screen.set_discipline_title(DISCIPLINE_TITLES[discipline])
        self.dashboard_screen.set_emulator_available(discipline is Discipline.SKRS)
        self.discipline_screen.set_status(
            f"Дисциплина {DISCIPLINE_TITLES[discipline]}: загружаем кабинет…"
        )
        self.controller.load_dashboard()
        if discipline is Discipline.SKRS:
            # Эмулятору сервер не нужен: мост и страница — сразу, не дожидаясь кабинета.
            self._start_runtime()
            self.open_emulator()

    def _on_dashboard_loaded(self, tests: list, grades: list) -> None:
        if self.student_session is None or self.discipline is None:
            return
        self.dashboard_screen.render(self.student_session, tests, grades)
        # Обновление по таймеру не должно сбивать открытый экран теста.
        if self.stack.currentWidget() in (
            self.login_screen,
            self.discipline_screen,
            self.dashboard_screen,
        ):
            self.stack.setCurrentWidget(self.dashboard_screen)
            self.dashboard_refresh_timer.start()
        self._start_runtime()

    def _start_runtime(self) -> None:
        if self.runtime is not None or self.discipline is None:
            return
        if self.discipline is Discipline.SKRS:
            bridge = AirBridge(parent=self)
            bridge.status_changed.connect(self.dashboard_screen.set_status)
            self.runtime = bridge
        else:
            if self.api_client is None:
                return
            try:
                lab_agent = LabAgent(self.api_client, parent=self)
            except ValueError as error:
                self.dashboard_screen.set_status(
                    f"Не удалось запустить клиент рабочих мест: {error}",
                    is_error=True,
                )
                return
            lab_agent.status_changed.connect(self.dashboard_screen.set_status)
            lab_agent.task_changed.connect(self.dashboard_screen.set_lab_task)
            self.dashboard_screen.lab_card.seat_selected.connect(lab_agent.select_seat)
            self.runtime = lab_agent
        self.runtime.start()

    def _stop_runtime(self) -> None:
        if self.runtime is None:
            return
        self.runtime.stop()
        self.runtime.deleteLater()
        self.runtime = None
        self.dashboard_screen.set_lab_task(None)

    def open_emulator(self) -> None:
        """Эмулятор Р-161А-2М — в браузере; приложение остаётся открытым: в нём работает мост."""
        if self.discipline is not Discipline.SKRS or self._exam_active():
            return
        error = open_emulator_page()
        if error:
            self._on_error(error)
            return
        self.dashboard_screen.set_status(
            "Эмулятор Р-161А-2М открыт в браузере. Не закрывайте Heimdall: через него идёт эфир."
        )

    def _on_attempt_loaded(self, state: AttemptState) -> None:
        self._stop_runtime()
        self.dashboard_refresh_timer.stop()
        self._show_attempt_state(state, initial=True)

    def _on_attempt_changed(self, state: AttemptState) -> None:
        if self.stack.currentWidget() is not self.exam_screen:
            return
        self.integrity.update_status(state.status)
        if state.status == "locked":
            if not self.exam_screen.is_locked:
                self.exam_screen.show_locked()
        elif state.is_finished:
            self.exam_screen.show_result(state)
            self._leave_exam_mode()  # тест сдан: окно снова обычное, его можно двигать
        elif self.exam_screen.is_locked:
            self._show_attempt_state(state, initial=False)
        else:
            self.exam_screen.update_state(state)

    def _show_attempt_state(self, state: AttemptState, *, initial: bool) -> None:
        self.integrity.update_status(state.status)
        if state.status == "locked":
            self.exam_screen.show_locked()
        elif state.is_finished:
            self.exam_screen.show_result(state)
        else:
            self.exam_screen.show_attempt(state, reset=initial)
        self.stack.setCurrentWidget(self.exam_screen)
        if state.is_finished:
            self._leave_exam_mode()
        else:
            self._enter_exam_mode()

    def _enter_exam_mode(self) -> None:
        """Тест идёт: окно на весь экран без рамки, поверх остальных; уйти из него нельзя."""
        if not self._exam_guarded:
            self._remember_geometry()
            self._exam_guarded = True
            self.integrity.arm()
            self.keyboard_guard.start()
            self.integrity_timer.start()
        if self.isFullScreen() and self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
            return
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.showFullScreen()
        self.raise_()
        self.activateWindow()

    def _release_exam_guard(self) -> None:
        if not self._exam_guarded:
            return
        self._exam_guarded = False
        self.integrity_timer.stop()
        self.keyboard_guard.stop()
        self.integrity.disarm()

    def _check_integrity(self) -> None:
        """Окно теста свернули, вывели из полного экрана или ушли из него: сообщаем, возвращаем."""
        if not self._exam_guarded:
            return
        snapshot = WindowSnapshot(
            is_active=self.isActiveWindow() or self._own_dialog_active(),
            is_minimized=self.isMinimized(),
            is_full_screen=self.isFullScreen(),
        )
        violation = self.integrity.evaluate(snapshot)
        if violation is not None:
            self._report_violation(violation)
        # Возвращаем окно, когда нарушение уже засчитано или попытка ждёт решения преподавателя:
        # иначе мгновенный возврат скрыл бы сам уход из окна.
        status = (
            self.controller.attempt.status if self.controller and self.controller.attempt else None
        )
        if classify(snapshot) is not None and (
            self.integrity.episode_open or status != "in_progress"
        ):
            self._restore_exam_window()

    def _own_dialog_active(self) -> bool:
        """Активен диалог самого окна теста — например, «Завершить тест?». Это не уход из теста:
        иначе подтверждение отправки засчитывалось как попытка списать."""
        window = QApplication.activeWindow()
        while window is not None and window is not self:
            window = window.parentWidget()
        return window is self

    def _restore_exam_window(self) -> None:
        if self.isMinimized() or not self.isFullScreen():
            self.showFullScreen()
        self.raise_()
        self.activateWindow()

    def _on_blocked_keys(self) -> None:
        if not self._exam_guarded:
            return
        violation = self.integrity.explicit(
            Violation(BLOCKED_KEYS, "Нажато сочетание для переключения окон или рабочих столов")
        )
        if violation is not None:
            self._report_violation(violation)

    def _report_violation(self, violation: Violation) -> None:
        if self.controller is None:
            self.integrity.report_completed(False)
            return
        self.controller.report_violation(
            violation.type, violation.description, self.integrity.report_completed
        )

    def _leave_exam_mode(self) -> None:
        """Обычное окно с заголовком посреди экрана.

        Windows после полного экрана без рамки иногда возвращала окно на весь экран с заголовком
        за верхним краем — двигать его было не за что. Поэтому размер и место задаются заново.
        """
        self._release_exam_guard()
        if not self.isFullScreen() and not (self.windowFlags() & Qt.WindowType.FramelessWindowHint):
            return
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
        self.showNormal()
        self._restore_geometry()

    def mousePressEvent(self, event) -> None:
        """У края окно растягивается, за любое другое пустое место — перетаскивается."""
        handle = self.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and not self.isFullScreen() and handle:
            edges = self._resize_edges(self.mapFromGlobal(event.globalPosition().toPoint()))
            started = handle.startSystemResize(edges) if edges else handle.startSystemMove()
            if started:
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if not event.buttons():
            self._update_resize_cursor(self.mapFromGlobal(event.globalPosition().toPoint()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.unsetCursor()
        super().leaveEvent(event)

    def _update_resize_cursor(self, pos: QPoint) -> None:
        edges = self._resize_edges(pos)
        horizontal = edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge)
        vertical = edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge)
        if horizontal and vertical:
            main_diagonal = edges in (
                Qt.Edge.LeftEdge | Qt.Edge.TopEdge,
                Qt.Edge.RightEdge | Qt.Edge.BottomEdge,
            )
            shape = (
                Qt.CursorShape.SizeFDiagCursor if main_diagonal else Qt.CursorShape.SizeBDiagCursor
            )
            self.setCursor(shape)
        elif horizontal:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif vertical:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def changeEvent(self, event) -> None:
        # Уголок растягивания не нужен развёрнутому окну и полному экрану теста.
        if event.type() == event.Type.WindowStateChange:
            self.size_grip.setVisible(not (self.isFullScreen() or self.isMaximized()))
        super().changeEvent(event)

    def open_test(self, test: AvailableTest) -> None:
        if self.controller is None:
            return
        self.dashboard_screen.set_status(f"Открываем тест «{test.test_title}»…")
        self.dashboard_screen.setEnabled(False)
        self.controller.open_attempt(test)

    def save_answer(self, question_id: int, selected_ids, text_value) -> None:
        if self.controller is not None:
            self.exam_screen.set_save_status("Сохраняем ответ…")
            self.controller.save_answer(question_id, selected_ids, text_value)

    def submit_attempt(self) -> None:
        if self.controller is None:
            return
        self.exam_screen.flush_pending_answers()
        self.exam_screen.set_save_status("Сохраняем ответы и завершаем тест…")
        self.exam_screen.set_interaction_enabled(False)
        self.controller.submit_attempt()

    def return_to_dashboard(self) -> None:
        if self.controller is None:
            return
        self.dashboard_refresh_timer.stop()
        self._leave_exam_mode()
        self.stack.setCurrentWidget(self.dashboard_screen)
        self.dashboard_screen.setEnabled(True)
        self.dashboard_screen.set_status("Обновляем список тестов…")
        self.controller.return_to_dashboard()

    def refresh_dashboard(self) -> None:
        if self.controller is not None and self.stack.currentWidget() is self.dashboard_screen:
            self.dashboard_screen.set_status("Обновляем данные…")
            self.controller.load_dashboard()

    def _on_connection_changed(self, ok: bool, message: str) -> None:
        if self.stack.currentWidget() is self.exam_screen:
            self.exam_screen.set_save_status(message, error=not ok)

    def _on_error(self, message: str) -> None:
        if self.stack.currentWidget() is self.exam_screen:
            self.exam_screen.set_save_status(message, error=True)
            if self.controller and self.controller.attempt:
                self.exam_screen.set_interaction_enabled(
                    self.controller.attempt.status == "in_progress"
                )
            return
        if self.stack.currentWidget() is self.dashboard_screen:
            self.dashboard_screen.set_status(message, is_error=True)
            self.dashboard_screen.setEnabled(True)
            return
        if self.stack.currentWidget() is self.discipline_screen:
            self.discipline_screen.set_status(message, is_error=True)
            return
        self.login_screen.set_busy(False)
        self.login_screen.set_status(message, True)

    def logout(self) -> None:
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.api_client is not None:
            self.api_client.logout()
        if self.controller is not None:
            self.controller.logout()
        self.discipline = None
        self.dashboard_refresh_timer.stop()
        self.student_session = None
        self.discipline_screen.set_materials([])
        self.login_screen.code_edit.clear()
        self.login_screen.code_visibility_action.setChecked(False)
        self.dashboard_screen.setEnabled(True)
        self._leave_exam_mode()
        self.stack.setCurrentWidget(self.login_screen)
        self.login_screen.set_busy(False)
        self.login_screen.set_status("Вы вышли из личного кабинета.")

    def _disconnect_api(self) -> None:
        self._request_generation += 1
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.controller is not None:
            self.controller.deleteLater()
        if self.api_client is not None:
            self.api_client.deleteLater()
        self.controller = None
        self.api_client = None
        self.server_url = None
        self.discipline = None

    def disconnect_from_server(self) -> None:
        self._disconnect_api()
        self.student_session = None

    def closeEvent(self, event) -> None:
        # Во время теста программу не закрыть: попытка засчитывается как попытка списать.
        if self._exam_guarded:
            event.ignore()
            violation = self.integrity.explicit(
                Violation(CLOSE_ATTEMPT, "Попытка закрыть программу во время теста")
            )
            if violation is not None:
                self._report_violation(violation)
            self._restore_exam_window()
            return
        self._remember_geometry()
        self.keyboard_guard.stop()
        self.netinfo_timer.stop()
        self._stop_runtime()
        if self.api_client is not None and self.student_session is not None:
            self.api_client.logout()
        event.accept()
