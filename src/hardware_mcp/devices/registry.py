"""Build Device objects from config."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import Device

if TYPE_CHECKING:
    from ..config import Config


def build_devices(config: Config) -> dict[str, Device]:
    from .homeassistant import HomeAssistantDevice
    from .mock import MockDevice
    from .serial_device import SerialDevice

    factories = {"mock": MockDevice, "serial": SerialDevice, "homeassistant": HomeAssistantDevice}
    devices: dict[str, Device] = {}
    for dc in config.devices:
        devices[dc.name] = factories[dc.type](name=dc.name, **dc.options)
    return devices
