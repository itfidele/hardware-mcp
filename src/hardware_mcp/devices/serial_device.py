"""Talk to a microcontroller (ESP32, Pico, Arduino) speaking the HardwareMCP protocol.

``url`` is anything pyserial understands:
  - ``/dev/ttyUSB0``, ``/dev/cu.usbserial-0001``, ``COM5``  (real hardware)
  - ``socket://127.0.0.1:7777``                              (the simulator)
"""

from __future__ import annotations

import threading
import time
from typing import Any

import serial

from .. import protocol
from .base import Channel, Device, DeviceError

PING_INTERVAL = 0.25  # seconds between pings while waiting for a board to boot


class SerialDevice(Device):
    def __init__(
        self,
        name: str,
        url: str,
        baud: int = 115200,
        timeout: float = 2.0,
        boot_timeout: float = 3.0,
        **_: Any,
    ) -> None:
        super().__init__(name)
        self.url = url
        self.baud = int(baud)
        self.timeout = float(timeout)
        self.boot_timeout = float(boot_timeout)
        self._port: serial.SerialBase | None = None
        self._lock = threading.Lock()
        self._next_id = 1
        self._buf = b""
        self._channels: list[Channel] | None = None

    # -- connection -------------------------------------------------------
    def _ensure_open(self) -> serial.SerialBase:
        """Open lazily so the server starts even if the board is unplugged."""
        if self._port is not None and self._port.is_open:
            return self._port
        try:
            # exclusive: a second program (another MCP client, or an uploader such
            # as PlatformIO) gets a clear "port busy" error instead of both
            # talking to the board at once and mixing up each other's replies.
            port = serial.serial_for_url(self.url, baudrate=self.baud, timeout=0.1, exclusive=True)
        except (serial.SerialException, ValueError) as exc:
            raise DeviceError(f"cannot open {self.url}: {exc}") from exc
        self._buf = b""
        try:
            self._release_control_lines(port)
            self._wait_until_ready(port)
        except serial.SerialException as exc:
            port.close()
            raise DeviceError(f"{self.name}: serial error: {exc}") from exc
        except BaseException:
            port.close()
            raise
        self._port = port
        return port

    @staticmethod
    def _release_control_lines(port: serial.SerialBase) -> None:
        """Turn off RTS, then DTR, without restarting the board.

        ESP32 boards wire these lines to reset (EN) and boot mode (GPIO0): the
        state "RTS on, DTR off" resets the chip, and on the ESP32-S3/C3 built-in
        USB a reset that follows "DTR on" starts the bootloader, not the firmware.
        The OS turns both lines on when the port opens. Going from (DTR, RTS) =
        (1, 1) to (1, 0) to (0, 0) never passes through (0, 1), so connecting
        leaves the firmware running and its outputs as they were.
        """
        try:
            port.rts = False
            port.dtr = False
        except (serial.SerialException, OSError, ValueError, NotImplementedError):
            pass  # transports without control lines, such as some socket:// servers

    def _wait_until_ready(self, port: serial.SerialBase) -> None:
        """Ping until the board answers.

        Some boards still restart when the port opens (an Arduino Uno, or a
        USB-serial chip that pulses the lines in another order), and bytes sent
        while a board boots are lost. Without this, the first request after
        connecting would time out. Any reply to one of the pings counts, even an
        error from firmware that doesn't implement ``ping``: it proves the board
        is listening.
        """
        if self.boot_timeout <= 0:
            return
        sent: set[int] = set()
        deadline = time.monotonic() + self.boot_timeout
        next_ping = 0.0
        while time.monotonic() < deadline:
            if time.monotonic() >= next_ping:
                rid = self._new_id()
                sent.add(rid)
                self._send(port, {"id": rid, "op": "ping"})
                next_ping = time.monotonic() + PING_INTERVAL
            msg = self._read_message(port)
            if msg is not None and msg.get("id") in sent:
                return
        raise DeviceError(
            f"{self.name}: no reply from {self.url} within {self.boot_timeout}s of connecting. "
            f"Is the firmware flashed, and is the baud rate ({self.baud}) right?"
        )

    def _drop_port(self) -> None:
        if self._port is not None:
            try:
                self._port.close()
            except serial.SerialException:
                pass
            finally:
                self._port = None

    def close(self) -> None:
        with self._lock:
            self._drop_port()

    # -- framing --------------------------------------------------------------
    def _new_id(self) -> int:
        rid = self._next_id
        self._next_id += 1
        return rid

    @staticmethod
    def _send(port: serial.SerialBase, message: dict[str, Any]) -> None:
        port.write(protocol.encode(message))
        port.flush()

    def _read_message(self, port: serial.SerialBase) -> dict[str, Any] | None:
        """Return the next complete JSON line, or None if none arrived within 0.1 s.

        Non-JSON lines (boot logs, debug prints) also return None.
        """
        chunk = port.readline()
        if not chunk:
            return None
        self._buf += chunk
        if not self._buf.endswith(b"\n"):
            return None  # partial line; the rest comes on a later call
        line, self._buf = self._buf, b""
        return protocol.decode(line)

    # -- request/response ---------------------------------------------------
    def _request(self, op: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            port = self._ensure_open()
            rid = self._new_id()
            try:
                self._send(port, {"id": rid, "op": op, **fields})
                deadline = time.monotonic() + self.timeout
                while time.monotonic() < deadline:
                    msg = self._read_message(port)
                    if msg is None or msg.get("id") != rid:
                        continue  # nothing yet, boot noise, or a stale reply
                    if not msg.get("ok", False):
                        raise DeviceError(str(msg.get("error", "device reported an error")))
                    return msg
            except serial.SerialException as exc:
                self._drop_port()
                raise DeviceError(f"{self.name}: serial error: {exc}") from exc
            raise DeviceError(f"{self.name}: no response to {op!r} within {self.timeout}s")

    # -- Device API ---------------------------------------------------------
    def ping(self) -> bool:
        return self._request("ping").get("value") == "pong"

    def describe(self) -> list[Channel]:
        if self._channels is None:
            msg = self._request("describe")
            self._channels = [Channel.from_dict(c) for c in msg.get("channels", [])]
        return self._channels

    def read(self, channel: str) -> Any:
        return self._request("read", channel=channel).get("value")

    def write(self, channel: str, value: Any) -> Any:
        return self._request("write", channel=channel, value=value).get("value")
