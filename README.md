# HardwareMCP

[![CI](https://github.com/itfidele/hardware-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/itfidele/hardware-mcp/actions/workflows/ci.yml)
[![Public safety](https://github.com/itfidele/hardware-mcp/actions/workflows/public-safety.yml/badge.svg)](https://github.com/itfidele/hardware-mcp/actions/workflows/public-safety.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Give AI agents safe hands on real hardware.**

HardwareMCP is an open-source [Model Context Protocol](https://modelcontextprotocol.io) server that lets Claude, local LLMs and any other MCP client read sensors and control actuators on ESP32 boards, serial microcontrollers and Home Assistant, with a permission layer between the agent and the physical world.

```
You:    "If the office is above 26°C, turn on the fan."
Claude: read_channel(desk-esp32, temp)       → 27.4 °C
        write_channel(desk-esp32, relay1, on) → ⚠ approval requested in client
You:    [Approve]
Claude: "Done. It was 27.4 °C, and the fan is on."
```

## Why

Agents can already write code and send email. Flipping a relay is different: it has physical consequences. HardwareMCP is built around one idea: **the agent never touches a pin without a policy that says it may.**

- **Allow / confirm / deny per device and channel**, set in YAML. Unmatched actions are denied by default.
- **Human-in-the-loop approvals** use MCP elicitation, and they fail closed: if the client can't ask the user, the action doesn't run.
- **An audit log** records every write, and every denied or declined action, as JSON Lines.
- **A tiny wire protocol** (one JSON object per line) works on any microcontroller that has a UART.
- **A simulator** lets you build and test the whole stack with no board.

## Quickstart (5 minutes, no hardware)

```bash
git clone https://github.com/itfidele/hardware-mcp && cd hardware-mcp
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

hardware-mcp check -c examples/mock.yaml --read        # see the fake device
pytest                                                  # every test should pass
```

To simulate an ESP32 over a socket, use two terminals:

```bash
hardware-mcp sim --port 7777                            # terminal 1: fake ESP32
hardware-mcp check -c examples/simulator.yaml --read    # terminal 2
```

## Connect to Claude Desktop

Add the following to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows: `%APPDATA%\Claude\`):

```json
{
  "mcpServers": {
    "hardware": {
      "command": "/ABSOLUTE/PATH/TO/.venv/bin/hardware-mcp",
      "args": ["serve", "--config", "/ABSOLUTE/PATH/TO/examples/mock.yaml"]
    }
  }
}
```

Restart Claude Desktop and ask: *"What hardware do you have access to? Turn the LED on."*
More detail is in [docs/06-connect-clients.md](docs/06-connect-clients.md).

## Real hardware

```bash
cd firmware/esp32 && pio run -e esp32dev -t upload     # flash the reference firmware
hardware-mcp check -c examples/esp32.yaml --read        # edit url: to your port first
```

See [docs/03-esp32-firmware.md](docs/03-esp32-firmware.md).

## Tools exposed to the agent

| Tool | What it does |
|---|---|
| `list_devices` | Lists the configured devices |
| `describe_device` | Lists a device's channels: sensors and actuators, units, writable or not |
| `get_policy` | Shows what the agent may do, so it doesn't waste calls on denied actions |
| `read_channel` | Reads a value (policy-checked) |
| `write_channel` | Sets a value (policy-checked, may need human approval, always audited) |

## Permission policy

```yaml
policy:
  default: deny                  # anything unmatched is denied
  rules:                         # first match wins
    - { action: read,  effect: allow }
    - { action: write, channel: led,      effect: allow }
    - { action: write, channel: "lock*",  effect: deny }
    - { action: write, effect: confirm }  # everything else needs a human
```

The full language is described in [docs/04-permissions.md](docs/04-permissions.md).

## Architecture

```
 MCP client (Claude Desktop, Claude Code, local LLM)
        │  stdio or streamable HTTP
        ▼
 ┌────────────────────── hardware-mcp ──────────────────────┐
 │  tools ─► policy (allow/confirm/deny) ─► audit log       │
 │                 │ confirm → elicitation → human          │
 │                 ▼                                        │
 │  devices:  MockDevice │ SerialDevice │ HomeAssistantDevice│
 └──────────────────┬──────────────┬─────────────┬──────────┘
                    │ in-memory    │ JSON lines  │ REST
                    ▼              ▼             ▼
                 tests        ESP32 / sim    Home Assistant
```

Details are in [docs/00-architecture.md](docs/00-architecture.md).

## Developer guides (work through them in order)

| # | Guide | Status |
|---|---|---|
| 0 | [Architecture](docs/00-architecture.md) | ✅ |
| 1 | [Dev environment setup](docs/01-dev-setup.md) | ✅ |
| 2 | [MCP server core](docs/02-mcp-server.md) | ✅ v0.1 done, extensions listed |
| 3 | [ESP32 firmware](docs/03-esp32-firmware.md) | ✅ compiled, needs a test on a real board |
| 4 | [Permissions & audit](docs/04-permissions.md) | ✅ |
| 5 | [Home Assistant](docs/05-home-assistant.md) | ✅ needs a test against a live HA |
| 6 | [Connect MCP clients](docs/06-connect-clients.md) | ⏳ manual testing |
| 7 | [Release & launch](docs/07-release.md) | ⏳ |
| – | [Wire protocol](docs/PROTOCOL.md) · [Testing](docs/TESTING.md) · [Roadmap](docs/ROADMAP.md) | |

## Safety

HardwareMCP controls physical devices, so read [SECURITY.md](SECURITY.md). Never put mains-voltage loads on a relay without proper isolation, and never expose door locks, heaters or anything else that could hurt someone as `allow`.

## License

MIT © 2026 Nexttek Solutions LLC. Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md).
