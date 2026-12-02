import pytest

from hardware_mcp.config import ConfigError, load_config, parse_config
from hardware_mcp.devices import build_devices
from hardware_mcp.devices.homeassistant import HomeAssistantDevice


def test_env_secret_expansion(monkeypatch):
    monkeypatch.setenv("HA_TOKEN", "secret123")
    cfg = parse_config(
        {
            "devices": [
                {
                    "name": "home",
                    "type": "homeassistant",
                    "url": "http://ha",
                    "token_env": "HA_TOKEN",
                }
            ]
        }
    )
    assert cfg.devices[0].options["token"] == "secret123"
    devices = build_devices(cfg)
    assert isinstance(devices["home"], HomeAssistantDevice)


def test_missing_env_var_is_an_error(monkeypatch):
    monkeypatch.delenv("NOPE_TOKEN", raising=False)
    with pytest.raises(ConfigError):
        parse_config(
            {"devices": [{"name": "h", "type": "homeassistant", "token_env": "NOPE_TOKEN"}]}
        )


@pytest.mark.parametrize(
    "devices",
    [
        [{"name": "a", "type": "toaster"}],
        [{"type": "mock"}],
        [{"name": "a", "type": "mock"}, {"name": "a", "type": "mock"}],
    ],
)
def test_bad_devices(devices):
    with pytest.raises(ConfigError):
        parse_config({"devices": devices})


def test_example_configs_load(monkeypatch):
    from pathlib import Path

    monkeypatch.setenv("HA_TOKEN", "x")
    root = Path(__file__).parent.parent / "examples"
    for path in root.glob("*.yaml"):
        cfg = load_config(path)
        assert cfg.devices, path
