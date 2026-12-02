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


class SerialDevice(Device):
    def __init__(
        self,
        name: str,
        url: str,
        baud: int = 115200,
        timeout: float = 2.0,
        **_: Any,
    ) -> None:
        super().__init__(name)
        self.url = url
        self.baud = int(baud)
        self.timeout = float(timeout)
        self._port: serial.SerialBase | None = None
        self._lock = threading.Lock()
        self._next_id = 1
        self._channels: list[Channel] | None = None

    # -- connection -------------------------------------------------------
    def _ensure_open(self) -> serial.SerialBase:
        """Open lazily so the server starts even if the board is unplugged."""
        if self._port is None or not self._port.is_open:
            try:
                self._port = serial.serial_for_url(
                    self.url, baudrate=self.baud, timeout=0.1, do_not_open=False
                )
            except (serial.SerialException, ValueError) as exc:
                raise DeviceError(f"cannot open {self.url}: {exc}") from exc
        return self._port

    def close(self) -> None:
        with self._lock:
            if self._port is not None:
                try:
                    self._port.close()
                finally:
                    self._port = None

    # -- request/response ---------------------------------------------------
    def _request(self, op: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            port = self._ensure_open()
            rid = self._next_id
            self._next_id += 1
            try:
                port.write(protocol.encode({"id": rid, "op": op, **fields}))
                port.flush()
                deadline = time.monotonic() + self.timeout
                buf = b""
                while time.monotonic() < deadline:
                    chunk = port.readline()
                    if not chunk:
                        continue
                    buf += chunk
                    if not buf.endswith(b"\n"):
                        continue  # partial line; keep reading
                    msg = protocol.decode(buf)
                    buf = b""
                    if msg is None or msg.get("id") != rid:
                        continue  # boot noise, debug prints, or a stale reply
                    if not msg.get("ok", False):
                        raise DeviceError(str(msg.get("error", "device reported an error")))
                    return msg
            except serial.SerialException as exc:
                self._port = None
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
