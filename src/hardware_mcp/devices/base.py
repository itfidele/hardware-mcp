"""Device abstraction shared by every backend (mock, serial, Home Assistant)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, Literal


class DeviceError(Exception):
    """A device could not complete a request (unreachable, bad channel, bad value)."""


@dataclass
class Channel:
    name: str
    kind: Literal["sensor", "actuator"]
    writable: bool = False
    unit: str | None = None
    description: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Channel:
        kind = data.get("kind", "sensor")
        return cls(
            name=str(data["name"]),
            kind="actuator" if kind == "actuator" else "sensor",
            writable=bool(data.get("writable", kind == "actuator")),
            unit=data.get("unit"),
            description=data.get("description"),
        )


class Device(ABC):
    """A piece of hardware exposing named channels.

    Implementations are synchronous; the MCP server runs them in worker threads.
    """

    def __init__(self, name: str) -> None:
        self.name = name

    @property
    def kind(self) -> str:
        return type(self).__name__

    @abstractmethod
    def describe(self) -> list[Channel]:
        """Return the channels this device exposes."""

    @abstractmethod
    def read(self, channel: str) -> Any:
        """Return the current value of a channel."""

    @abstractmethod
    def write(self, channel: str, value: Any) -> Any:
        """Set a channel and return the value it now holds."""

    def close(self) -> None:  # noqa: B027 - optional hook
        """Release resources (ports, HTTP clients)."""
