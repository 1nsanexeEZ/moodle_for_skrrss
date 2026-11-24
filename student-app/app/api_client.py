"""Асинхронный HTTP-клиент на Qt.

Каждый запрос обслуживается событийным циклом Qt, поэтому интерфейс не замирает и приложение
не падает от сетевых таймаутов. Ответы приходят колбэком `(data, error)`.
"""

from __future__ import annotations

import json
import traceback
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QByteArray, QIODevice, QJsonDocument, QObject, QSaveFile, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.config import REQUEST_TIMEOUT_MS

ApiCallback = Callable[[object | None, str | None], None]
# Запросы, к которым приложение прикладывает ID и имя компьютера.
DEVICE_PATHS = ("/api/student/labs/", "/api/student/netinfo")
DownloadCallback = Callable[[str | None], None]


class ApiClient(QObject):
    """HTTP-клиент одного сервера. Токен студента подставляется в заголовок Authorization."""

    def __init__(self, base_url: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.base_url = base_url.rstrip("/")
        self.manager = QNetworkAccessManager(self)
        self.access_token: str | None = None
        self.device_id: str | None = None
        self.device_name: str | None = None

    def set_access_token(self, token: str | None) -> None:
        self.access_token = token

    def set_device(self, device_id: str, device_name: str) -> None:
        """Этот компьютер: отправляется с запросами практических занятий и сведениями о сети."""
        self.device_id = device_id
        self.device_name = device_name

    def request(
        self,
        method: str,
        path: str,
        callback: ApiCallback,
        payload: dict | None = None,
    ) -> None:
        url = QUrl(f"{self.base_url}/{path.lstrip('/')}")
        if not url.isValid() or url.host() == "":
            callback(None, "Некорректный адрес сервера")
            return

        req = QNetworkRequest(url)
        req.setTransferTimeout(REQUEST_TIMEOUT_MS)
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        if self.access_token:
            req.setRawHeader(b"Authorization", f"Bearer {self.access_token}".encode("ascii"))
        if self.device_id and path.startswith(DEVICE_PATHS):
            # Заголовки — только ASCII, а имя компьютера бывает кириллицей.
            req.setRawHeader(b"X-Heimdall-Device-Id", quote(self.device_id).encode("ascii"))
            req.setRawHeader(
                b"X-Heimdall-Device-Name", quote(self.device_name or "").encode("ascii")
            )

        body = (
            QJsonDocument.fromVariant(payload).toJson(QJsonDocument.JsonFormat.Compact)
            if payload is not None
            else QByteArray()
        )
        verb = method.upper()
        if verb == "GET":
            reply = self.manager.get(req)
        elif verb == "POST":
            reply = self.manager.post(req, body)
        elif verb == "PUT":
            reply = self.manager.put(req, body)
        elif verb == "DELETE":
            reply = self.manager.deleteResource(req)
        else:
            callback(None, f"Неподдерживаемый HTTP-метод: {method}")
            return

        reply.finished.connect(lambda: self._finish(reply, callback))

    @staticmethod
    def _finish(reply: QNetworkReply, callback: ApiCallback) -> None:
        raw_body = bytes(reply.readAll())
        data: object | None = None
        error_message: str | None = None
        if raw_body:
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                error_message = "Сервер вернул некорректный ответ"

        if reply.error() != QNetworkReply.NetworkError.NoError:
            error_message = ApiClient._error_text(reply, data)

        reply.deleteLater()
        try:
            callback(data, error_message)
        except Exception:
            traceback.print_exc()

    @staticmethod
    def _error_text(reply: QNetworkReply, data: object | None) -> str:
        if isinstance(data, dict) and data.get("detail"):
            message = str(data["detail"])
        else:
            message = reply.errorString()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        return f"{message} (HTTP {status})" if status else message

    def download_file(
        self, path: str, target: Path, callback: DownloadCallback
    ) -> QNetworkReply | None:
        """Скачать файл по кускам, не блокируя интерфейс. Колбэк получает текст ошибки или None.

        Файл появляется на месте только целиком (QSaveFile); ответ можно прервать через abort().
        """
        url = QUrl(f"{self.base_url}/{path.lstrip('/')}")
        if not url.isValid() or url.host() == "":
            callback("Некорректный адрес сервера")
            return None

        output = QSaveFile(str(target))
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            callback(f"Не удалось сохранить файл: {output.errorString()}")
            return None

        req = QNetworkRequest(url)
        req.setTransferTimeout(REQUEST_TIMEOUT_MS)
        if self.access_token:
            req.setRawHeader(b"Authorization", f"Bearer {self.access_token}".encode("ascii"))
        reply = self.manager.get(req)
        output.setParent(reply)

        def write_received() -> None:
            # Тело ответа с ошибкой — не файл: его разберёт _finish_download.
            if reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) == 200:
                output.write(reply.readAll())

        reply.readyRead.connect(write_received)
        reply.finished.connect(lambda: self._finish_download(reply, output, callback))
        return reply

    @staticmethod
    def _finish_download(
        reply: QNetworkReply, output: QSaveFile, callback: DownloadCallback
    ) -> None:
        error_message: str | None = None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if reply.error() == QNetworkReply.NetworkError.NoError and status == 200:
            output.write(reply.readAll())
            if not output.commit():
                error_message = f"Не удалось сохранить файл: {output.errorString()}"
        else:
            output.cancelWriting()
            try:
                data = json.loads(bytes(reply.readAll()).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                data = None
            error_message = ApiClient._error_text(reply, data)

        reply.deleteLater()
        try:
            callback(error_message)
        except Exception:
            traceback.print_exc()

    # --- Проверка связи и вход ---

    def check_server(self, callback: ApiCallback) -> None:
        self.request("GET", "/api/health", callback)

    def login_student(
        self, group_name: str, full_name: str, code: str, callback: ApiCallback
    ) -> None:
        self.request(
            "POST",
            "/api/student/session",
            callback,
            {"group_name": group_name, "full_name": full_name, "code": code},
        )

    def logout(self, callback: ApiCallback | None = None) -> None:
        self.request("DELETE", "/api/student/session", callback or (lambda *_: None))

    # --- Профиль и оценки ---

    def get_profile(self, callback: ApiCallback) -> None:
        self.request("GET", "/api/student/me", callback)

    def get_grades(self, callback: ApiCallback) -> None:
        self.request("GET", "/api/student/grades", callback)

    def send_netinfo(self, adapters: list, callback: ApiCallback) -> None:
        """Адрес, маска и шлюз адаптеров этого компьютера — для вкладки «Сеть обучающихся»."""
        self.request("POST", "/api/student/netinfo", callback, {"adapters": adapters})

    # --- Методички ---

    def get_materials(self, callback: ApiCallback) -> None:
        self.request("GET", "/api/student/materials", callback)

    def download_material(
        self, material_id: int, target: Path, callback: DownloadCallback
    ) -> QNetworkReply | None:
        return self.download_file(
            f"/api/student/materials/{material_id}/download", target, callback
        )

    # --- Тесты ---

    def get_available(self, callback: ApiCallback, discipline: str | None = None) -> None:
        path = "/api/student/available"
        if discipline is not None:
            path = f"{path}?discipline={discipline}"
        self.request("GET", path, callback)

    def start_attempt(self, session_id: int, callback: ApiCallback) -> None:
        self.request("POST", f"/api/student/sessions/{session_id}/attempt", callback)

    def get_attempt(self, attempt_id: int, callback: ApiCallback) -> None:
        self.request("GET", f"/api/student/attempts/{attempt_id}", callback)

    def save_answer(
        self,
        attempt_id: int,
        question_id: int,
        selected_option_ids: list[int] | None,
        text_value: str | None,
        callback: ApiCallback,
    ) -> None:
        self.request(
            "PUT",
            f"/api/student/attempts/{attempt_id}/answers/{question_id}",
            callback,
            {"selected_option_ids": selected_option_ids, "text_value": text_value},
        )

    def submit_attempt(self, attempt_id: int, callback: ApiCallback) -> None:
        self.request("POST", f"/api/student/attempts/{attempt_id}/submit", callback)

    def report_event(
        self, attempt_id: int, event_type: str, details: dict | None, callback: ApiCallback
    ) -> None:
        self.request(
            "POST",
            f"/api/student/attempts/{attempt_id}/events",
            callback,
            {"type": event_type, "details": details},
        )

    # --- Лабораторные ---

    def get_lab_command(self, callback: ApiCallback) -> None:
        self.request("GET", "/api/student/labs/command", callback)

    def select_lab_seat(self, position: int, callback: ApiCallback) -> None:
        """РМ № 3: этот компьютер берётся за другую станцию обучающегося."""
        self.request("POST", "/api/student/labs/seat", callback, {"position": position})

    def report_lab_observation(
        self,
        launch_id: int,
        event_type: str,
        payload: dict,
        callback: ApiCallback,
    ) -> None:
        self.request(
            "POST",
            f"/api/student/labs/launches/{launch_id}/observations",
            callback,
            {"event_type": event_type, "payload": payload},
        )
