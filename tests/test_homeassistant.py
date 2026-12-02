import json

import httpx
import pytest

from hardware_mcp.devices import DeviceError
from hardware_mcp.devices.homeassistant import HomeAssistantDevice

STATES = {
    "sensor.office_temp": {
        "entity_id": "sensor.office_temp",
        "state": "23.1",
        "attributes": {"unit_of_measurement": "°C", "friendly_name": "Office"},
    },
    "switch.desk_fan": {"entity_id": "switch.desk_fan", "state": "off", "attributes": {}},
    "lock.front_door": {"entity_id": "lock.front_door", "state": "locked", "attributes": {}},
    "automation.x": {"entity_id": "automation.x", "state": "on", "attributes": {}},
}


@pytest.fixture
def ha():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer t0k"
        path = request.url.path
        if request.method == "GET" and path == "/api/states":
            return httpx.Response(200, json=list(STATES.values()))
        if request.method == "GET" and path.startswith("/api/states/"):
            eid = path.rsplit("/", 1)[1]
            return httpx.Response(200, json=STATES[eid]) if eid in STATES else httpx.Response(404)
        if request.method == "POST" and path.startswith("/api/services/"):
            calls.append((path, json.loads(request.content)))
            return httpx.Response(200, json=[])
        return httpx.Response(400)

    dev = HomeAssistantDevice(
        "home", url="http://ha:8123", token="t0k", transport=httpx.MockTransport(handler)
    )
    dev.calls = calls
    return dev


def test_describe_skips_unsupported_domains(ha):
    chans = {c.name: c for c in ha.describe()}
    assert set(chans) == {"sensor.office_temp", "switch.desk_fan", "lock.front_door"}
    assert chans["switch.desk_fan"].writable and not chans["sensor.office_temp"].writable
    assert chans["sensor.office_temp"].unit == "°C"


def test_read_and_write(ha):
    assert ha.read("sensor.office_temp") == {"state": "23.1", "unit": "°C"}
    ha.write("switch.desk_fan", "on")
    ha.write("lock.front_door", 0)
    assert ha.calls == [
        ("/api/services/switch/turn_on", {"entity_id": "switch.desk_fan"}),
        ("/api/services/lock/unlock", {"entity_id": "lock.front_door"}),
    ]


def test_sensor_is_read_only(ha):
    with pytest.raises(DeviceError):
        ha.write("sensor.office_temp", 1)


def test_entity_allowlist(ha):
    ha.entities = ["switch.desk_fan"]
    with pytest.raises(DeviceError, match="not exposed"):
        ha.read("lock.front_door")
