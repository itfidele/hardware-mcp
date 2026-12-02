"""Run the real CLI as a subprocess, exactly as Claude Desktop would."""

import json
import sys
from pathlib import Path

import pytest
from mcp import StdioServerParameters
from mcp.client import Client

from hardware_mcp.cli import main

pytestmark = pytest.mark.anyio
EXAMPLES = Path(__file__).parent.parent / "examples"


async def test_serve_over_stdio(tmp_path):
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text((EXAMPLES / "mock.yaml").read_text())
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "hardware_mcp", "serve", "--config", str(cfg)]
    )
    async with Client(params) as c:
        r = await c.call_tool("list_devices", {})
        assert json.loads(r.content[0].text)["devices"][0]["name"] == "mock"
        r = await c.call_tool("write_channel", {"device": "mock", "channel": "led", "value": 1})
        assert not r.is_error
    assert (tmp_path / "audit.jsonl").exists()


async def test_check_against_simulator(simulator, tmp_path, capsys):
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text((EXAMPLES / "simulator.yaml").read_text().replace("7777", str(simulator.port)))
    assert main(["check", "--config", str(cfg), "--read"]) == 0
    out = capsys.readouterr().out
    assert "[ok]   sim-esp32" in out and "relay1" in out


def test_check_reports_unreachable(tmp_path, capsys):
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text((EXAMPLES / "simulator.yaml").read_text().replace("7777", "1"))
    assert main(["check", "--config", str(cfg)]) == 1
    assert "[FAIL]" in capsys.readouterr().out


def test_init_writes_loadable_config(tmp_path):
    from hardware_mcp.config import load_config

    path = tmp_path / "hardware-mcp.yaml"
    assert main(["init", str(path)]) == 0
    assert load_config(path).devices[0].name == "mock"
    assert main(["init", str(path)]) == 1  # refuses to overwrite
