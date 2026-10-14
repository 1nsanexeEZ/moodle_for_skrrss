import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from html.parser import HTMLParser

from PySide6.QtCore import QObject, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app.config import LAB_DEVICE_PROTOCOL, LAB_ROUTER_URL, REQUEST_TIMEOUT_MS

RouterCallback = Callable[[dict | None, str | None], None]
UHP20X_PAGES = (("/ss40?dJ=1", "overview"), ("/ss37", "unit"))


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden_depth = 0

    def handle_starttag(self, tag: str, _attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._hidden_depth += 1
        elif tag in ("br", "p", "tr", "td", "th", "div"):
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._hidden_depth:
            self._hidden_depth -= 1
        elif tag in ("p", "tr", "td", "th", "div"):
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._hidden_depth:
            self.parts.append(data)


def _page_text(page: str) -> str:
    parser = _VisibleText()
    parser.feed(page)
    return " ".join("".join(parser.parts).split())


def _label(text: str, name: str, pattern: str) -> str | None:
    match = re.search(rf"{name}\s*:\s*({pattern})", text, re.IGNORECASE)
    return match.group(1).strip() if match else None


def _parse_uhp20x_pages(overview: str, unit: str) -> tuple[dict | None, str | None]:
    overview_text = _page_text(overview)
    unit_text = _page_text(unit)
    device_model = _label(overview_text, "SW", r"UHP-[A-Za-z0-9-]+")
    software_version = _label(overview_text, "Software Ver", r"[A-Za-z0-9._-]+")
    mode = _label(unit_text, "Mode", r".+?(?=\s+State\s*:)")
    unit_state = _label(unit_text, "State", r"[A-Za-z0-9_-]+")
    profile_state = _label(overview_text, "Profile", r"[A-Za-z0-9_-]+")
    inroute = _label(unit_text, "Inroute", r"[A-Za-z0-9._-]+")

    if device_model != "UHP-20X":
        return None, "Страница устройства не подтвердила модель UHP-20X"
    if not software_version or not mode or not unit_state:
        return None, "Не удалось распознать обязательные поля страниц UHP-20X"

    return (
        {
            "protocol": "uhp20x",
            "device_model": device_model,
            "software_version": software_version,
            "mode": mode,
            "unit_state": unit_state,
            "profile_state": profile_state,
            "inroute": inroute,
            "observed_at": datetime.now(UTC).isoformat(),
        },
        None,
    )


class RouterClient(QObject):
    """Асинхронный HTTP-адаптер для симулятора и будущего интерфейса оборудования."""

    def __init__(
        self,
        base_url: str = LAB_ROUTER_URL,
        parent: QObject | None = None,
        protocol: str = LAB_DEVICE_PROTOCOL,
    ) -> None:
        super().__init__(parent)
        if protocol not in ("simulator", "uhp20x"):
            raise ValueError(f"Неподдерживаемый протокол лабораторного устройства: {protocol}")
        self.base_url = base_url.rstrip("/")
        self.protocol = protocol
        self._manager = QNetworkAccessManager(self)

    def fetch_status(self, callback: RouterCallback) -> None:
        if self.protocol == "uhp20x":
            self._fetch_uhp20x_status(callback)
            return
        self._get("/status", lambda body, error: self._finish_json(body, error, callback))

    def _get(self, path: str, callback: Callable[[bytes | None, str | None], None]) -> None:
        url = QUrl(f"{self.base_url}{path}")
        if not url.isValid() or url.scheme() not in ("http", "https") or not url.host():
            callback(None, "Некорректный адрес лабораторного устройства")
            return

        request = QNetworkRequest(url)
        request.setTransferTimeout(REQUEST_TIMEOUT_MS)
        reply = self._manager.get(request)
        reply.finished.connect(lambda: self._read_reply(reply, callback))

    @staticmethod
    def _read_reply(
        reply: QNetworkReply, callback: Callable[[bytes | None, str | None], None]
    ) -> None:
        raw_body = bytes(reply.readAll())
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if reply.error() != QNetworkReply.NetworkError.NoError:
            error = reply.errorString()
        elif not status or not 200 <= int(status) < 300:
            error = f"Устройство вернуло HTTP {status or 'без статуса'}"
        elif len(raw_body) > 32_768:
            error = "Ответ лабораторного устройства превышает 32 КиБ"
        else:
            error = None
        reply.deleteLater()
        callback(raw_body if error is None else None, error)

    @staticmethod
    def _finish_json(raw_body: bytes | None, error: str | None, callback: RouterCallback) -> None:
        if error:
            callback(None, error)
            return
        try:
            parsed = json.loads((raw_body or b"").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            callback(None, "Симулятор вернул некорректный JSON")
            return
        if not isinstance(parsed, dict):
            callback(None, "Ответ симулятора должен быть JSON-объектом")
            return
        callback(parsed, None)

    def _fetch_uhp20x_status(self, callback: RouterCallback) -> None:
        results: dict[str, str] = {}
        errors: list[str] = []
        pending = len(UHP20X_PAGES)

        def page_received(name: str, raw_body: bytes | None, error: str | None) -> None:
            nonlocal pending
            if error:
                errors.append(f"{name}: {error}")
            elif raw_body is not None:
                results[name] = raw_body.decode("utf-8", "replace")
            pending -= 1
            if pending:
                return
            if errors:
                callback(None, "Не удалось прочитать страницы UHP-20X: " + "; ".join(errors))
                return
            payload, parse_error = _parse_uhp20x_pages(results["overview"], results["unit"])
            callback(payload, parse_error)

        for path, name in UHP20X_PAGES:
            self._get(path, lambda body, error, page=name: page_received(page, body, error))
