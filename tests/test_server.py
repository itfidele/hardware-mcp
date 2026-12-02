"""MCP-level tests: a real MCP client talks to the server in-process."""

import json

import pytest
from mcp import types
from mcp.client import Client

from hardware_mcp.server import create_server

pytestmark = pytest.mark.anyio


def approve(answer: str = "accept", value: bool = True):
    prompts = []

    async def callback(context, params):
        prompts.append(params.message)
        if answer == "accept":
            return types.ElicitResult(action="accept", content={"approve": value})
        return types.ElicitResult(action=answer)

    callback.prompts = prompts
    return callback


def payload(result):
    assert not result.is_error, result.content
    return json.loads(result.content[0].text)


def audit_lines(config):
    if not config.audit_log.exists():
        return []
    return [json.loads(line) for line in config.audit_log.read_text().splitlines()]


@pytest.fixture
def server(config, mock_device):
    return create_server(config, devices={"mock": mock_device})


async def test_lists_tools_without_leaking_approval_param(server):
    async with Client(server) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == {
        "list_devices",
        "describe_device",
        "get_policy",
        "read_channel",
        "write_channel",
        "list_boards",
        "list_parts",
        "get_part",
        "plan_project",
        "esphome_config",
    }
    assert "approval" not in json.dumps(tools["write_channel"].input_schema)


async def test_discovery(server):
    async with Client(server) as c:
        r = await c.call_tool("list_devices", {})
        assert "mock" in r.content[0].text
        r = await c.call_tool("describe_device", {"device": "mock"})
        assert "relay1" in r.content[0].text


async def test_allowed_read_and_write(server, mock_device):
    async with Client(server) as c:
        assert isinstance(
            payload(await c.call_tool("read_channel", {"device": "mock", "channel": "temp"}))[
                "value"
            ],
            float,
        )
        assert (
            payload(
                await c.call_tool("write_channel", {"device": "mock", "channel": "led", "value": 1})
            )["value"]
            == 1
        )
    assert mock_device.read("led") == 1


async def test_denied_write_never_reaches_device(server, mock_device, config):
    # lock* is denied by policy, so the device is never called
    async with Client(server, elicitation_callback=approve()) as c:
        r = await c.call_tool(
            "write_channel", {"device": "mock", "channel": "lock_front", "value": 1}
        )
    assert r.is_error and "denies" in r.content[0].text
    assert audit_lines(config)[-1]["outcome"] == "denied"


async def test_confirm_approved(server, mock_device, config):
    cb = approve("accept", True)
    async with Client(server, elicitation_callback=cb) as c:
        assert (
            payload(
                await c.call_tool(
                    "write_channel", {"device": "mock", "channel": "relay1", "value": "on"}
                )
            )["value"]
            == 1
        )
    assert "relay1" in cb.prompts[0]
    assert mock_device.read("relay1") == 1
    assert audit_lines(config)[-1] | {"ts": None} == {
        "ts": None,
        "action": "write",
        "device": "mock",
        "channel": "relay1",
        "value": "on",
        "effect": "confirm",
        "outcome": "ok",
        "result": 1,
    }


@pytest.mark.parametrize("answer,value", [("decline", True), ("cancel", True), ("accept", False)])
async def test_confirm_rejected(server, mock_device, config, answer, value):
    async with Client(server, elicitation_callback=approve(answer, value)) as c:
        r = await c.call_tool("write_channel", {"device": "mock", "channel": "relay1", "value": 1})
    assert r.is_error
    assert mock_device.read("relay1") == 0
    assert audit_lines(config)[-1]["outcome"] == "declined"


async def test_confirm_fails_closed_without_elicitation_support(server, mock_device):
    async with Client(server) as c:  # no elicitation_callback -> no capability
        try:
            r = await c.call_tool(
                "write_channel", {"device": "mock", "channel": "relay1", "value": 1}
            )
            assert r.is_error
        except Exception:
            pass  # MCPError: missing elicitation capability. Also fine.
    assert mock_device.read("relay1") == 0


async def test_unknown_device(server):
    async with Client(server) as c:
        r = await c.call_tool("read_channel", {"device": "nope", "channel": "temp"})
        assert r.is_error and "Unknown device" in r.content[0].text


async def test_unknown_device_is_rejected_before_asking_the_human(server, config):
    # relay1 writes need confirmation, but the device doesn't exist: fail
    # before the approval prompt, so the human never approves a doomed call.
    cb = approve()
    async with Client(server, elicitation_callback=cb) as c:
        r = await c.call_tool("write_channel", {"device": "nope", "channel": "relay1", "value": 1})
    assert r.is_error and "Unknown device" in r.content[0].text
    assert cb.prompts == []
    assert audit_lines(config) == []


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_both_protocol_generations(server, mode):
    """Old clients (initialize handshake) and new ones (2026-07-28+) both work."""
    async with Client(server, elicitation_callback=approve(), mode=mode) as c:
        assert (
            payload(
                await c.call_tool(
                    "write_channel", {"device": "mock", "channel": "relay1", "value": 1}
                )
            )["value"]
            == 1
        )


async def test_device_error_becomes_tool_error(server):
    async with Client(server, elicitation_callback=approve()) as c:
        r = await c.call_tool("write_channel", {"device": "mock", "channel": "fan", "value": 999})
    assert r.is_error and "0-100" in r.content[0].text


async def test_planning_tools(server):
    async with Client(server) as c:
        radars = payload(await c.call_tool("list_parts", {"query": "60 GHz"}))
        assert {p["id"] for p in radars["parts"]} == {"xm125", "mr60bha1", "mr60fda1"}
        plug_in = payload(await c.call_tool("list_parts", {"plug_in_only": True}))
        assert all("plug-in" in p["connector"] for p in plug_in["parts"])
        part = payload(await c.call_tool("get_part", {"part": "bme280"}))
        assert part["i2c"]["addresses"] == ["0x77", "0x76"]
        plan = payload(
            await c.call_tool(
                "plan_project", {"board": "esp32-s3-devkitc-1", "parts": ["sht4x", "ld2410"]}
            )
        )
        assert plan["errors"] == [] and "# Wiring guide" in plan["wiring_guide"]
        r = await c.call_tool("plan_project", {"board": "esp32-s3-devkitc-1", "parts": ["nope"]})
        assert r.is_error and "Unknown part" in r.content[0].text


async def test_custom_parts_and_esphome_tools(server):
    custom = {
        "id": "ads1115",
        "name": "TI ADS1115 16-bit ADC",
        "category": "other",
        "interface": "i2c",
        "connector": "qwiic",
        "i2c": {"addresses": [0x48]},
        "power": {"rail": "3v3", "max_current_ma": 1},
    }
    async with Client(server) as c:
        plan = payload(
            await c.call_tool(
                "plan_project",
                {"board": "esp32-s3-devkitc-1", "parts": ["ads1115"], "custom_parts": [custom]},
            )
        )
        assert plan["i2c"]["devices"] == [{"part": "ads1115", "address": "0x48"}]
        out = payload(
            await c.call_tool(
                "esphome_config",
                {"board": "esp32-s3-devkitc-1", "parts": ["sht4x", "xm125"], "name": "My Room"},
            )
        )
        assert out["file_name"] == "my-room.yaml" and "platform: sht4x" in out["yaml"]
        assert out["unsupported_parts"] == ["xm125"] and out["next_steps"]
