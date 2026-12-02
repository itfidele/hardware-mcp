"""Hardware simulator: a fake ESP32 on a TCP port that speaks the HardwareMCP protocol.

    hardware-mcp sim --port 7777

Point a serial device at it with ``url: socket://127.0.0.1:7777``. Lets you develop
and test the whole stack without a board.
"""

from __future__ import annotations

import socketserver
import threading

from . import protocol
from .devices.mock import MockDevice

BANNER = b"HardwareMCP simulator ready (boot log lines like this are ignored by the host)\n"


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        device: MockDevice = self.server.device  # type: ignore[attr-defined]
        self.wfile.write(BANNER)
        for raw in self.rfile:
            req = protocol.decode(raw)
            if req is None:
                continue
            resp = protocol.handle_request(device, req)
            self.wfile.write(protocol.encode(resp))
            self.wfile.flush()


class SimulatorServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, host: str = "127.0.0.1", port: int = 7777, seed: int | None = None):
        super().__init__((host, port), _Handler)
        self.device = MockDevice("simulator", seed=seed)

    @property
    def port(self) -> int:
        return self.server_address[1]

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t


def run_simulator(host: str = "127.0.0.1", port: int = 7777) -> None:
    with SimulatorServer(host, port) as srv:
        print(f"HardwareMCP simulator listening on {host}:{srv.port}")
        print(f"Use in config:  url: socket://{host}:{srv.port}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nsimulator stopped")
