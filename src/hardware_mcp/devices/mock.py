"""In-memory device for development, tests and the simulator. No hardware needed."""

from __future__ import annotations

import random
import threading
from typing import Any

from .base import Channel, Device, DeviceError

DEFAULT_CHANNELS = [
    Channel("temp", "sensor", unit="C", description="Simulated temperature sensor"),
    Channel("humidity", "sensor", unit="%", description="Simulated humidity sensor"),
    Channel("button", "sensor", description="Simulated push button (0/1)"),
    Channel("led", "actuator", writable=True, description="Onboard LED (0/1)"),
    Channel("relay1", "actuator", writable=True, description="Relay output (0/1)"),
    Channel("fan", "actuator", writable=True, unit="%", description="Fan speed 0-100"),
]


def coerce_switch(value: Any) -> int:
    """Turn common on/off spellings into 0/1."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and value in (0, 1):
        return int(value)
    if isinstance(value, str) and value.strip().lower() in {"1", "on", "true", "high"}:
        return 1
    if isinstance(value, str) and value.strip().lower() in {"0", "off", "false", "low"}:
        return 0
    raise DeviceError(f"expected on/off (0/1), got {value!r}")


class MockDevice(Device):
    def __init__(self, name: str, seed: int | None = None, **_: Any) -> None:
        super().__init__(name)
        self._rng = random.Random(seed)
        self._lock = threading.Lock()
        self._channels = {c.name: c for c in DEFAULT_CHANNELS}
        self._state: dict[str, Any] = {
            "temp": 22.5,
            "humidity": 45.0,
            "button": 0,
            "led": 0,
            "relay1": 0,
            "fan": 0,
        }

    def describe(self) -> list[Channel]:
        return list(self._channels.values())

    def _channel(self, name: str) -> Channel:
        if name not in self._channels:
            raise DeviceError(f"unknown channel {name!r}")
        return self._channels[name]

    def read(self, channel: str) -> Any:
        self._channel(channel)
        with self._lock:
            if channel == "temp":
                self._state["temp"] = round(self._state["temp"] + self._rng.uniform(-0.2, 0.2), 2)
            elif channel == "humidity":
                h = self._state["humidity"] + self._rng.uniform(-0.5, 0.5)
                self._state["humidity"] = round(min(100.0, max(0.0, h)), 1)
            return self._state[channel]

    def write(self, channel: str, value: Any) -> Any:
        ch = self._channel(channel)
        if not ch.writable:
            raise DeviceError(f"channel {channel!r} is read-only")
        if channel == "fan":
            try:
                v = int(value)
            except (TypeError, ValueError) as exc:
                raise DeviceError(f"fan expects 0-100, got {value!r}") from exc
            if not 0 <= v <= 100:
                raise DeviceError(f"fan expects 0-100, got {v}")
        else:
            v = coerce_switch(value)
        with self._lock:
            self._state[channel] = v
        return v

    # test helper
    def set_sensor(self, channel: str, value: Any) -> None:
        self._channel(channel)
        with self._lock:
            self._state[channel] = value
