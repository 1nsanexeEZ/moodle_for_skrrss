"""Методички: безопасное имя на диске, скачивание без блокировки и запрет на экзамене."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from app import main_window as main_window_module
from app.api_client import ApiClient
from app.controllers import StudentController
from app.controllers import student_controller as controller_module
from app.main_window import HeimdallStudentWindow
from app.material_files import format_file_size, material_file_name
from app.models import Material, StudentSession

SESSION = StudentSession(
    access_token="token",
    student_id=2,
    group_id=3,
    full_name="Иванов Иван Иванович",
    group_name="333",
    expires_at="2026-10-14T12:00:00+00:00",
)
MATERIAL_JSON = {
    "id": 7,
    "title": "РМ № 1",
    "discipline": "skrrss",
    "description": None,
    "filename": "Методичка.pdf",
    "content_type": "application/pdf",
    "size_bytes": 6,
    "created_at": "2026-11-08T10:00:00+00:00",
}
MATERIAL = Material.from_json(MATERIAL_JSON)


class FakeReply:
    def __init__(self):
        self.aborted = False

    def abort(self):
        self.aborted = True


class FakeApi:
    """Отвечает сразу; с `hold=True` скачивание повисает, как при медленной сети."""

    def __init__(self, *, hold=False, error=None):
        self.hold = hold
        self.error = error
        self.downloads = []
        self.pending = None
        self.reply = FakeReply()

    def get_materials(self, callback):
        callback([MATERIAL_JSON], None)

    def download_material(self, material_id, target, callback):
        self.downloads.append((material_id, target))
        if self.hold:
            self.pending = callback
            return self.reply
        if self.error is None:
            target.write_bytes(b"%PDF-1")
        callback(self.error)
        return self.reply

    def start_attempt(self, _session_id, _callback):
        pass

    def set_access_token(self, _token):
        pass


@pytest.fixture
def cache(tmp_path, monkeypatch) -> Path:
    monkeypatch.setattr(controller_module, "material_cache_dir", lambda: tmp_path)
    return tmp_path


def _controller(api) -> StudentController:
    controller = StudentController(api)
    controller.session = SESSION
    return controller


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Методичка РМ 1.pdf", "7-Методичка РМ 1.pdf"),
        ("../../../evil.pdf", "7-evil.pdf"),
        ("..\\..\\Windows\\evil.DOCX", "7-evil.docx"),
        ("C:\\Users\\Public\\evil.txt", "7-evil.txt"),
        ("a:b*c?.xlsx", "7-a_b_c.xlsx"),
        ("CON.pdf", "7-CON.pdf"),
        ("....pdf", "7-material.pdf"),
        ("name. .pdf", "7-name.pdf"),
    ],
)
def test_file_name_on_disk_is_safe(filename, expected):
    name = material_file_name(7, filename)
    assert name == expected
    assert "/" not in name and "\\" not in name and ".." not in name


@pytest.mark.parametrize(
    "filename",
    ["run.exe", "script.bat", "link.lnk", "page.html", "report.pdf.exe", "noext", ".pdf"],
)
def test_files_that_could_execute_are_refused(filename):
    with pytest.raises(ValueError, match="не поддерживается"):
        material_file_name(7, filename)


def test_long_name_is_shortened():
    name = material_file_name(7, "я" * 500 + ".pdf")
    assert name.endswith(".pdf") and len(name) < 100


def test_format_file_size():
    assert format_file_size(512) == "512 Б"
    assert format_file_size(2048) == "2 КБ"
    assert format_file_size(1288490) == "1,2 МБ"


def test_controller_lists_and_downloads_material(cache):
    api = FakeApi()
    controller = _controller(api)
    lists, ready = [], []
    controller.materials_loaded.connect(lists.append)
    controller.material_ready.connect(ready.append)

    controller.load_materials()
    controller.download_material(lists[0][0])

    assert lists[0][0].filename == "Методичка.pdf"
    assert ready == [cache / "7-Методичка.pdf"]
    assert ready[0].read_bytes() == b"%PDF-1"


def test_already_downloaded_file_opens_without_network(cache):
    # Файл может быть открыт в Word: перезаписать его не получится.
    (cache / "7-Методичка.pdf").write_bytes(b"x" * MATERIAL.size_bytes)
    api = FakeApi()
    controller = _controller(api)
    ready = []
    controller.material_ready.connect(ready.append)

    controller.download_material(MATERIAL)

    assert api.downloads == [] and len(ready) == 1


def test_changed_file_is_downloaded_again(cache):
    (cache / "7-Методичка.pdf").write_bytes(b"short")
    api = FakeApi()

    _controller(api).download_material(MATERIAL)

    assert len(api.downloads) == 1


def test_material_with_dangerous_type_is_not_requested(cache):
    api = FakeApi()
    controller = _controller(api)
    errors = []
    controller.error.connect(errors.append)

    controller.download_material(Material(9, "Вирус", "skrs", None, "run.exe", 10))

    assert api.downloads == [] and "не поддерживается" in errors[0]
    assert list(cache.iterdir()) == []


def test_download_error_is_reported_and_unlocks_buttons(cache):
    controller = _controller(FakeApi(error="Методичка не найдена (HTTP 404)"))
    errors, busy = [], []
    controller.error.connect(errors.append)
    controller.material_busy.connect(busy.append)

    controller.download_material(MATERIAL)

    assert errors == ["Методичка не найдена (HTTP 404)"]
    assert busy == [True, False]


def test_only_one_download_at_a_time(cache):
    api = FakeApi(hold=True)
    controller = _controller(api)

    controller.download_material(MATERIAL)
    controller.download_material(Material(8, "Другая", "skrs", None, "b.pdf", 1))

    assert len(api.downloads) == 1


def test_materials_are_unavailable_during_attempt(cache):
    api = FakeApi()
    controller = _controller(api)
    controller.attempt = object()
    ready = []
    controller.material_ready.connect(ready.append)

    controller.download_material(MATERIAL)

    assert api.downloads == [] and ready == []


def test_starting_a_test_cancels_download_and_nothing_opens_afterwards(cache):
    api = FakeApi(hold=True)
    controller = _controller(api)
    ready = []
    busy = []
    controller.material_ready.connect(ready.append)
    controller.material_busy.connect(busy.append)
    controller.download_material(MATERIAL)

    controller.open_attempt(type("Test", (), {"session_id": 17})())

    assert api.reply.aborted
    assert busy == [True, False]
    # Даже если ответ всё-таки дошёл, файл не откроется.
    api.pending(None)
    assert ready == []


class _Desktop:
    opened: ClassVar[list[str]] = []
    result = True

    @classmethod
    def openUrl(cls, url):
        cls.opened.append(url.toLocalFile())
        return cls.result


@pytest.fixture
def desktop(monkeypatch):
    _Desktop.opened = []
    _Desktop.result = True
    monkeypatch.setattr(main_window_module, "QDesktopServices", _Desktop)
    return _Desktop


def _window(api) -> HeimdallStudentWindow:
    window = HeimdallStudentWindow()
    window.controller = _controller(api)
    window.controller.materials_loaded.connect(window.discipline_screen.set_materials)
    window.controller.material_busy.connect(window.discipline_screen.set_material_busy)
    window.controller.material_ready.connect(window._open_material_file)
    window.controller.error.connect(window._on_error)
    return window


def test_click_on_material_opens_file_in_system_program(qapp, cache, desktop):
    window = _window(FakeApi())
    window._on_authenticated(SESSION)

    assert len(window.discipline_screen._material_buttons) == 1
    window.discipline_screen._material_buttons[0].click()

    assert desktop.opened == [str(cache / "7-Методичка.pdf")]
    assert window.stack.currentWidget() is window.discipline_screen
    window.close()


def test_failure_to_open_is_shown_to_the_student(qapp, cache, desktop):
    desktop.result = False
    window = _window(FakeApi())
    window._on_authenticated(SESSION)

    window.open_material(MATERIAL)

    assert "нет подходящей программы" in window.discipline_screen.status_label.text()
    window.close()


def test_exam_screen_cannot_open_materials(qapp, cache, desktop):
    api = FakeApi()
    window = _window(api)
    window.stack.setCurrentWidget(window.exam_screen)

    window.open_material(MATERIAL)
    window._open_material_file(cache / "7-Методичка.pdf")

    assert api.downloads == [] and desktop.opened == []
    window.close()


def test_file_ready_during_attempt_does_not_cover_the_exam(qapp, cache, desktop):
    window = _window(FakeApi())
    window.controller.attempt = object()

    window._open_material_file(cache / "7-Методичка.pdf")

    assert desktop.opened == []
    window.close()


def test_logout_clears_material_list(qapp, cache, desktop):
    window = _window(FakeApi())
    window._on_authenticated(SESSION)

    window.logout()

    assert window.discipline_screen._material_buttons == []
    window.close()


class FileHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.authorization = self.headers.get("Authorization")
        if self.path == "/api/student/materials/1/download":
            body = bytes(range(256)) * 512
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
        else:
            body = json.dumps({"detail": "Методичка не найдена"}).encode()
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def _download(client: ApiClient, material_id: int, target: Path) -> tuple[str | None]:
    QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    result = []
    client.download_material(material_id, target, lambda error: (result.append(error), loop.quit()))
    QTimer.singleShot(5_000, loop.quit)
    loop.exec()
    assert result, "Скачивание не завершилось"
    return result[0]


@pytest.fixture
def file_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FileHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def test_api_client_saves_whole_binary_file(qapp, tmp_path, file_server):
    client = ApiClient(f"http://127.0.0.1:{file_server.server_port}")
    client.set_access_token("student-token")
    target = tmp_path / "file.pdf"

    assert _download(client, 1, target) is None

    assert target.read_bytes() == bytes(range(256)) * 512
    assert file_server.authorization == "Bearer student-token"
    client.deleteLater()


def test_api_client_does_not_leave_file_on_http_error(qapp, tmp_path, file_server):
    client = ApiClient(f"http://127.0.0.1:{file_server.server_port}")
    target = tmp_path / "file.pdf"

    error = _download(client, 2, target)

    assert error == "Методичка не найдена (HTTP 404)"
    assert list(tmp_path.iterdir()) == []
    client.deleteLater()
