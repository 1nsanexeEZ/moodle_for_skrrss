import json
from collections.abc import Callable

from PySide6.QtCore import QObject, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.config import LAB_ROUTER_URL, REQUEST_TIMEOUT_MS

RouterCallback = Callable[[dict | None, str | None], None]


class RouterClient(QObject):
    """Асинхронный HTTP-адаптер для симулятора и будущего интерфейса оборудования."""

    def __init__(
        self,
        base_url: str = LAB_ROUTER_URL,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.base_url = base_url.rstrip("/")
        self._manager = QNetworkAccessManager(self)

    def fetch_status(self, callback: RouterCallback) -> None:
        url = QUrl(f"{self.base_url}/status")
        if not url.isValid() or url.scheme() not in ("http", "https") or not url.host():
            callback(None, "Некорректный адрес лабораторного устройства")
            return

        request = QNetworkRequest(url)
        request.setTransferTimeout(REQUEST_TIMEOUT_MS)
        reply = self._manager.get(request)
        reply.finished.connect(lambda: self._finish(reply, callback))

    @staticmethod
    def _finish(reply: QNetworkReply, callback: RouterCallback) -> None:
        raw_body = bytes(reply.readAll())
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        data = None
        error = None
        if reply.error() != QNetworkReply.NetworkError.NoError:
            error = reply.errorString()
        elif not status or not 200 <= int(status) < 300:
            error = f"Устройство вернуло HTTP {status or 'без статуса'}"
        else:
            try:
                parsed = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                error = "Симулятор вернул некорректный JSON"
            else:
                if isinstance(parsed, dict):
                    data = parsed
                else:
                    error = "Ответ лабораторного устройства должен быть JSON-объектом"

        reply.deleteLater()
        callback(data, error)
