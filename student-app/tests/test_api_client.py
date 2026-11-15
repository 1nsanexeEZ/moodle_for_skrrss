import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api_client import ApiClient
from app.labs.router_client import RouterClient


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


class LabApiHandler(ApiHandler):
    def _remember_device(self):
        self.server.device_id = self.headers.get("X-Heimdall-Device-Id")
        self.server.device_name = self.headers.get("X-Heimdall-Device-Name")

    def do_GET(self):
        self._remember_device()
        self.server.path = self.path
        self.server.authorization = self.headers.get("Authorization")
        body = json.dumps(
            {
                "launch_id": 42,
                "lab_key": "uhp-200-link-setup",
                "action": "collect_observation",
                "next_poll_after_seconds": 3,
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self._remember_device()
        self.server.path = self.path
        self.server.authorization = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        self.server.payload = json.loads(self.rfile.read(length))
        body = json.dumps({"status": "accepted"}).encode()
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class RouterHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.path = self.path
        body = json.dumps({"device": "test-simulator", "sample": 7}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class Uhp20xHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.append(self.path)
        if self.path == "/ss40?dJ=1":
            body = b"""
                <html><body>
                SW: UHP-20X Software Ver: 3.5.0.43 Profile: UP
                </body></html>
            """
        elif self.path == "/ss37":
            body = b"""
                <html><body>
                Mode: SCPC modem State: Operation Identification Inroute: 0
                </body></html>
            """
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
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


def test_lab_poll_and_observation_use_student_session_and_backend_contract():
    server = ThreadingHTTPServer(("127.0.0.1", 0), LabApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ApiClient(f"http://127.0.0.1:{server.server_port}")
        client.set_access_token("lab-session-token")
        command, error = _run_request(client.get_lab_command)
        assert error is None
        assert command["action"] == "collect_observation"
        assert server.path == "/api/student/labs/command"
        assert server.authorization == "Bearer lab-session-token"

        data, error = _run_request(
            lambda callback: client.report_lab_observation(
                42,
                "router_observation",
                {"device": "test-simulator", "sample": 7},
                callback,
            )
        )
        assert error is None
        assert data == {"status": "accepted"}
        assert server.path == "/api/student/labs/launches/42/observations"
        assert server.payload == {
            "event_type": "router_observation",
            "payload": {"device": "test-simulator", "sample": 7},
        }
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_router_client_fetches_json_without_blocking_the_ui():
    server = ThreadingHTTPServer(("127.0.0.1", 0), RouterHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = RouterClient(f"http://127.0.0.1:{server.server_port}")
        data, error = _run_request(client.fetch_status)
        assert error is None
        assert data == {"device": "test-simulator", "sample": 7}
        assert server.path == "/status"
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_uhp20x_client_reads_only_captured_status_pages():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Uhp20xHandler)
    server.paths = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = RouterClient(
            f"http://127.0.0.1:{server.server_port}",
            protocol="uhp20x",
        )
        data, error = _run_request(client.fetch_status)
        assert error is None
        assert data["protocol"] == "uhp20x"
        assert data["device_model"] == "UHP-20X"
        assert data["software_version"] == "3.5.0.43"
        assert data["mode"] == "SCPC modem"
        assert data["unit_state"] == "Operation"
        assert data["profile_state"] == "UP"
        assert data["inroute"] == "0"
        assert set(server.paths) == {"/ss40?dJ=1", "/ss37"}
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_lab_requests_carry_this_computer_and_others_do_not():
    server = ThreadingHTTPServer(("127.0.0.1", 0), LabApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ApiClient(f"http://127.0.0.1:{server.server_port}")
        client.set_device("abc123", "КЛАСС-1")
        _run_request(client.get_lab_command)
        assert server.device_id == "abc123"
        assert server.device_name == "%D0%9A%D0%9B%D0%90%D0%A1%D0%A1-1"

        _run_request(lambda callback: client.select_lab_seat(3, callback))
        assert server.path == "/api/student/labs/seat"
        assert server.payload == {"position": 3}
        assert server.device_id == "abc123"
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_netinfo_is_posted_with_session_and_computer():
    server = ThreadingHTTPServer(("127.0.0.1", 0), LabApiHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = ApiClient(f"http://127.0.0.1:{server.server_port}")
        client.set_access_token("net-session-token")
        client.set_device("pc-id", "КЛАСС-1")
        adapters = [
            {
                "adapter": "Ethernet",
                "address": "192.168.1.2",
                "mask": "255.255.255.0",
                "gateway": "192.168.1.1",
            }
        ]
        _data, error = _run_request(lambda callback: client.send_netinfo(adapters, callback))
        assert error is None
        assert server.path == "/api/student/netinfo"
        assert server.authorization == "Bearer net-session-token"
        assert server.payload == {"adapters": adapters}
        assert server.device_id == "pc-id"
        assert server.device_name == "%D0%9A%D0%9B%D0%90%D0%A1%D0%A1-1"
        client.deleteLater()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
