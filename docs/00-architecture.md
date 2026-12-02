# 0 · Architecture

## Goal of the project

Let an MCP client (an AI agent) read and control physical hardware **through a policy layer the human owns**. v0.1 supports three device backends (mock, serial/ESP32, Home Assistant), one wire protocol and five tools.

## Request flow

```
agent calls write_channel(device="desk", channel="relay1", value="on")
   │
   ├─ 1. resolver `write_gate` runs BEFORE the tool body
   │      policy.decide("write","desk","relay1") == confirm ?
   │        yes → return Elicit(...)  → the client shows the human an Approve form
   │        no  → return Approval(approve=True) (a no-op)
   │
   ├─ 2. tool body: enforce()
   │      deny     → audit "denied",   ToolError
   │      confirm  → not approved? audit "declined", ToolError
   │
   ├─ 3. device call in a worker thread (anyio.to_thread)
   │      DeviceError → audit "error", ToolError
   │
   └─ 4. audit "ok", return {"device","channel","value"}
```

Confirm rules **fail closed**. If the client never declared elicitation support, the MCP SDK rejects the call before the tool body runs, so the device is never touched.

## Source layout

```
src/hardware_mcp/
  cli.py            serve | check | sim | init
  server.py         MCP tools, resolvers, enforcement, audit hooks
  permissions.py    Rule, Policy, Effect (first-match-wins, default deny)
  config.py         YAML loading, *_env secret expansion, validation
  audit.py          append-only JSON Lines log
  protocol.py       wire format: encode/decode plus the reference device-side handler
  sim.py            TCP fake ESP32 (reuses MockDevice and protocol.handle_request)
  devices/
    base.py         Device ABC, Channel, DeviceError
    mock.py         in-memory device and coerce_switch()
    serial_device.py  pyserial client (real ports or socket:// URLs)
    homeassistant.py  REST API client
    registry.py     config → Device objects
firmware/esp32/     PlatformIO project + desktop host harness (test/host)
tests/              pytest: unit, protocol, simulator, firmware-on-host, MCP client, CLI/stdio
examples/           ready-to-use configs
```

## Key design decisions

| Decision | Why |
|---|---|
| **Python + official `mcp` SDK 2.x** | It's the reference SDK, has first-class elicitation, and gets new protocol features first. |
| **Synchronous device interface, run in threads** | pyserial and simple drivers are blocking. Threads keep backends trivial to write. |
| **Newline-delimited JSON wire protocol** | It's debuggable in any serial monitor, works on any MCU with a UART, and has no codegen. |
| **Non-JSON lines are ignored** | ESP32s print boot logs, and contributors leave debug prints in. The host must survive both. |
| **Lazy serial open** | The server starts even when a board is unplugged, and the error comes back as a tool error. |
| **First-match-wins policy, default deny** | It's easy to reason about, the same model as firewalls. |
| **Secrets only via `*_env` keys** | Configs can be committed and shared safely. |
| **Elicitation via `Resolve` + `Elicit`** | In SDK 2.x, `ctx.elicit()` inside a tool body has no back-channel on 2026-07-28+ connections. Resolvers work for both old and new protocol generations (tested in `test_both_protocol_generations`). |

## Extension points

- **A new device backend**: subclass `Device` and register it in `devices/registry.py` and `config.DEVICE_TYPES`. See [02-mcp-server.md](02-mcp-server.md#add-a-device-backend).
- **A new MCU**: implement [PROTOCOL.md](PROTOCOL.md) on it, about 150 lines in C or MicroPython.
- **New tools**: add them in `server.create_server`, and route anything with side effects through `enforce()` and `audit`.
