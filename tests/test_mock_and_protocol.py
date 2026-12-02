import pytest

from hardware_mcp import protocol
from hardware_mcp.devices import DeviceError


def test_mock_read_write(mock_device):
    assert isinstance(mock_device.read("temp"), float)
    assert mock_device.write("relay1", "on") == 1
    assert mock_device.read("relay1") == 1
    assert mock_device.write("fan", 40) == 40


@pytest.mark.parametrize(
    "channel,value", [("temp", 1), ("relay1", "maybe"), ("fan", 150), ("nope", 1)]
)
def test_mock_rejects_bad_writes(mock_device, channel, value):
    with pytest.raises(DeviceError):
        mock_device.write(channel, value)


def test_decode_ignores_noise():
    assert protocol.decode(b"ets Jun  8 2016 boot:0x13\r\n") is None
    assert protocol.decode(b"{not json\n") is None
    assert protocol.decode(b'{"id":1,"ok":true}\n') == {"id": 1, "ok": True}


def test_handle_request(mock_device):
    r = protocol.handle_request(mock_device, {"id": 1, "op": "describe"})
    assert r["ok"] and {c["name"] for c in r["channels"]} >= {"temp", "relay1"}
    assert (
        protocol.handle_request(
            mock_device, {"id": 2, "op": "write", "channel": "led", "value": 1}
        )["value"]
        == 1
    )
    bad = protocol.handle_request(mock_device, {"id": 3, "op": "explode"})
    assert bad == {"id": 3, "ok": False, "error": "unknown op 'explode'"}
    assert (
        protocol.handle_request(mock_device, {"id": 4, "op": "write", "channel": "led"})["ok"]
        is False
    )
