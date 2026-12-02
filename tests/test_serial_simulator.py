"""End-to-end over a real socket: SerialDevice <-> simulator (no hardware needed)."""

import pytest

from hardware_mcp.devices import DeviceError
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
