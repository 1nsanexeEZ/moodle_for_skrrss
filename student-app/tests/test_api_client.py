import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api_client import ApiClient


class ApiHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"app": "Heimdall", "status": "ok"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        self.server.payload = json.loads(self.rfile.read(length))
        body = json.dumps({"access_token": "example-session-token"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def _run_request(start_request) -> tuple[object | None, str | None]:
    QCoreApplication.instance() or QCoreApplication([])
    loop = QEventLoop()
    result: list[tuple[object | None, str | None]] = []
    start_request(lambda data, error: (result.append((data, error)), loop.quit()))
    QTimer.singleShot(5_000, loop.quit)
    loop.exec()
    assert result, "The asynchronous request did not complete before the timeout"
    return result[0]


def test_health_request_is_async_and_decodes_json():
    server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ApiClient(f"http://127.0.0.1:{server.server_port}")
        data, error = _run_request(client.check_server)
        assert error is None
        assert data == {"app": "Heimdall", "status": "ok"}
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_student_login_sends_only_student_credentials():
    server = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ApiClient(f"http://127.0.0.1:{server.server_port}")
        data, error = _run_request(
            lambda callback: client.login_student("333", "Иванов Иван Иванович", "ABCD", callback),
        )
        assert error is None
        assert data == {"access_token": "example-session-token"}
        assert server.payload == {
            "group_name": "333",
            "full_name": "Иванов Иван Иванович",
            "code": "ABCD",
        }
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
