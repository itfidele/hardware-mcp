import pytest

from hardware_mcp.config import parse_config
from hardware_mcp.devices.mock import MockDevice
from hardware_mcp.sim import SimulatorServer


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def simulator():
    """A fake ESP32 on a random free TCP port."""
    srv = SimulatorServer("127.0.0.1", 0, seed=1)
    srv.start_background()
    yield srv
    srv.shutdown()
    srv.server_close()


POLICY = {
    "default": "deny",
    "rules": [
        {"action": "read", "effect": "allow"},
        {"action": "write", "channel": "led", "effect": "allow"},
        {"action": "write", "channel": "lock*", "effect": "deny"},
        {"action": "write", "effect": "confirm"},
    ],
}


@pytest.fixture
def config(tmp_path):
    return parse_config(
        {"audit_log": str(tmp_path / "audit.jsonl"), "devices": [], "policy": POLICY}
    )


@pytest.fixture
def mock_device():
    return MockDevice("mock", seed=1)
