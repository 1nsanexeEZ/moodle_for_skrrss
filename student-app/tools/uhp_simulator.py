"""Локальный HTTP-симулятор Heimdall для проверки клиентского цикла без UHP-эмуляции."""

import argparse
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count
from threading import Lock
from time import time

_sequence = count(1)
_sequence_lock = Lock()


class SimulatorHandler(BaseHTTPRequestHandler):
    server_version = "HeimdallUhpSimulator/0.1"

    def do_GET(self) -> None:
        if self.path != "/status":
            self.send_error(404, "Use GET /status")
            return
        with _sequence_lock:
            sequence = next(_sequence)
        body = json.dumps(
            {
                "device": "Heimdall-lab-simulator",
                "state": "simulated",
                "sample_sequence": sequence,
                "observed_at_unix": time(),
                "telemetry": {"link": "demo-only", "rx_level_dbm": -68.4},
            },
            separators=(",", ":"),
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        logging.info("%s - %s", self.address_string(), format % args)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    server = ThreadingHTTPServer((args.host, args.port), SimulatorHandler)
    logging.info("Heimdall lab simulator listening on http://%s:%s/status", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logging.info("Stopping simulator")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
