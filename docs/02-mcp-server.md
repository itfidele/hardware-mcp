# 2 · MCP server core

**Goal:** a stable, well-tested MCP server with five tools, three backends and policy enforcement.
**Status:** ✅ v0.1 implemented in `src/hardware_mcp/server.py`. This guide explains the code and lists the next tasks.

## How a tool is built (mcp SDK 2.x)

```python
from typing import Annotated
from mcp.server.mcpserver import MCPServer, Resolve, Elicit, ElicitationResult


def write_gate(device: str, channel: str, value: Value):
    if policy.decide("write", device, channel) is Effect.CONFIRM:
        return Elicit(f"AI agent wants to set {channel}...", Approval)  # ask the human
    return Approval(approve=True)  # no question


@server.tool(description="...")
async def write_channel(
    device: str,
    channel: str,
    value: Value,
    approval: Annotated[ElicitationResult[Approval], Resolve(write_gate)],
):
    effect = enforce("write", device, channel, approval, value=value)
    result = await run(dev.write, channel, value)
    ...
```

Rules for every new tool:

1. Parameters the agent fills in are plain typed arguments. `approval` is filled by the resolver, so it never appears in the tool's input schema (a test checks this).
2. **Anything with a real-world effect** goes through `enforce()` and `audit.record()`.
3. Device calls go through `run()`, which moves them to a worker thread and turns `DeviceError` into `ToolError`.
4. Return a **dict**, not a list. Lists become several content blocks, which agents handle badly.
5. Do **not** `from __future__ import annotations` in `server.py`: the SDK evaluates annotations, and the closures (`Resolve(write_gate)`) can't be resolved as strings.

## Add a device backend

Example: an MQTT backend.

1. Create `src/hardware_mcp/devices/mqtt_device.py`:

   ```python
   class MqttDevice(Device):
       def __init__(self, name, broker, topics, **_): ...
       def describe(self) -> list[Channel]: ...
       def read(self, channel): ...  # raise DeviceError on failure, never return None silently
       def write(self, channel, value): ...
       def close(self): ...
   ```

2. Register it in `devices/registry.py` (`factories`) and in `config.DEVICE_TYPES`.
3. Add `tests/test_mqtt_device.py`, using a fake broker or by monkeypatching the client. Tests must not need the network.
4. Add `examples/mqtt.yaml` and a section in the docs.
5. Add any optional dependency under `[project.optional-dependencies] mqtt = [...]`.

## Tasks: next iterations (do them in order)

- [ ] **2.1 Range validation from describe.** Let `Channel` carry `min`/`max`/`choices` and validate in `write_channel` *before* calling the device. Test: an out-of-range write gets a ToolError and the device isn't called.
- [ ] **2.2 Rate limiting.** Add a policy option such as `max_writes_per_minute: 10` per rule. It stops a looping agent from hammering a relay. Test with a frozen clock.
- [ ] **2.3 `read_all` tool.** Return a snapshot of every readable channel on a device in one call (respecting read policy per channel).
- [ ] **2.4 MCP resources.** Expose `hardware://{device}/{channel}` as resources so clients can subscribe to sensor values.
- [ ] **2.5 Graceful shutdown.** Use the `lifespan=` hook on `MCPServer` to call `device.close()` for all devices.
- [ ] **2.6 Structured logging.** Send logs to stderr only (stdout is the stdio transport), with a `--log-level` flag.
- [ ] **2.7 MQTT backend**, following the recipe above.

## How to test this phase

```bash
pytest tests/test_server.py -v        # MCP client ↔ server in-process, including approvals
pytest tests/test_cli.py -v           # real subprocess over stdio, as Claude Desktop runs it
npx @modelcontextprotocol/inspector hardware-mcp serve -c examples/mock.yaml
```

## ✅ Done when

- [ ] Every new tool has an in-process test (`Client(server)`) covering allow, deny and confirm
- [ ] `ruff check` is clean, and `pytest` is green in CI on Python 3.10–3.13
