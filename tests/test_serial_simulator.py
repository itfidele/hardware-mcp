"""End-to-end over a real socket: SerialDevice <-> simulator (no hardware needed)."""

import socketserver
import threading
import time

import pytest

from hardware_mcp import protocol
from hardware_mcp.devices import DeviceError
from hardware_mcp.devices.mock import MockDevice
from hardware_mcp.devices.serial_device import SerialDevice


def test_serial_device_against_simulator(simulator):
    dev = SerialDevice("sim", url=f"socket://127.0.0.1:{simulator.port}", timeout=2)
    try:
        assert dev.ping()  # also proves the boot banner is skipped
        names = {c.name for c in dev.describe()}
        assert {"temp", "led", "relay1"} <= names
        assert isinstance(dev.read("temp"), float)
        assert dev.write("relay1", True) == 1
        assert dev.read("relay1") == 1
        with pytest.raises(DeviceError, match="unknown channel"):
            dev.read("nope")
    finally:
        dev.close()


def test_unreachable_device_raises_cleanly():
    dev = SerialDevice("ghost", url="socket://127.0.0.1:1", timeout=0.5)
    with pytest.raises(DeviceError):
        dev.describe()


@pytest.fixture
def booting_board():
    """A fake board that, like an ESP32 reset by opening its port, drops every
    byte it receives during its first `boot_s` seconds, then speaks the protocol.
    Set `silent = True` for a board that never answers (no firmware)."""

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            booted_at = time.monotonic() + srv.boot_s
            self.wfile.write(b"ets Jun  8 2016 00:22:57\r\nrst:0x1 (POWERON_RESET)\r\n")
            for raw in self.rfile:
                if srv.silent or time.monotonic() < booted_at:
                    continue  # still booting: the UART isn't listening yet
                req = protocol.decode(raw)
                if req is not None:
                    self.wfile.write(protocol.encode(protocol.handle_request(srv.device, req)))

    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    srv.boot_s = 0.6
    srv.silent = False
    srv.device = MockDevice("board", seed=1)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_first_request_survives_board_reset_on_connect(booting_board):
    # The request timeout (0.5 s) is shorter than the boot (0.6 s): without the
    # connect handshake, the first request would be lost and time out.
    url = f"socket://127.0.0.1:{booting_board.server_address[1]}"
    dev = SerialDevice("board", url=url, timeout=0.5, boot_timeout=3)
    try:
        assert {"led", "relay1"} <= {c.name for c in dev.describe()}
        assert dev.write("relay1", 1) == 1
    finally:
        dev.close()


def test_handshake_can_be_disabled(booting_board):
    url = f"socket://127.0.0.1:{booting_board.server_address[1]}"
    dev = SerialDevice("board", url=url, timeout=0.3, boot_timeout=0)
    try:
        with pytest.raises(DeviceError, match="no response"):
            dev.describe()
    finally:
        dev.close()


def test_silent_board_gives_a_clear_error(booting_board):
    booting_board.silent = True
    url = f"socket://127.0.0.1:{booting_board.server_address[1]}"
    dev = SerialDevice("board", url=url, timeout=0.5, boot_timeout=0.6)
    with pytest.raises(DeviceError, match="no reply .* of connecting"):
        dev.describe()
    assert dev._port is None  # the next call reconnects instead of reusing a dead port


class LineRecordingPort:
    """A fake serial port that records (DTR, RTS) changes and answers pings."""

    def __init__(self):
        self._dtr = self._rts = True  # the OS turns both lines on when a port opens
        self.lines = [(True, True)]
        self.is_open = True
        self._replies = []

    def _set(self, dtr, rts):
        self._dtr, self._rts = dtr, rts
        self.lines.append((dtr, rts))

    dtr = property(lambda s: s._dtr, lambda s, v: s._set(v, s._rts))
    rts = property(lambda s: s._rts, lambda s, v: s._set(s._dtr, v))

    def write(self, data):
        msg = protocol.decode(data)
        self._replies.append(protocol.encode({"id": msg["id"], "ok": True, "value": "pong"}))

    def flush(self):
        pass

    def readline(self):
        return self._replies.pop(0) if self._replies else b""

    def close(self):
        self.is_open = False


def test_connecting_never_resets_an_esp32(monkeypatch):
    # (DTR off, RTS on) is the reset state on ESP32 boards, and on the S3/C3
    # built-in USB the reset that follows lands in the bootloader.
    import serial

    port = LineRecordingPort()
    monkeypatch.setattr(serial, "serial_for_url", lambda *a, **k: port)
    dev = SerialDevice("board", url="/dev/fake", timeout=0.5)
    assert dev.ping()
    assert (False, True) not in port.lines
    assert port.lines[-1] == (False, False)
