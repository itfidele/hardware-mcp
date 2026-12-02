# 1 · Dev environment setup

**Goal:** get a working checkout where `pytest` passes and `hardware-mcp check` talks to the simulator. This takes about 15 minutes.

## Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Python | 3.10+ | everything |
| git | any | clone; the firmware host test fetches ArduinoJson |
| g++ / clang++ | C++17 | *optional*: runs the real firmware on your PC in tests |
| [PlatformIO](https://platformio.org/install/cli) (`pip install platformio`) or the VS Code extension | latest | *Phase 3*: flashing the ESP32 |
| Claude Desktop or another MCP client | latest | *Phase 6* |

## Steps

```bash
git clone https://github.com/itfidele/hardware-mcp && cd hardware-mcp
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pre-commit install                   # checks for secrets and personal data on every commit and push
```

Check the install:

```bash
hardware-mcp --version               # hardware-mcp 0.1.0
pytest                               # all pass (the firmware host tests skip without g++)
ruff check . && ruff format --check .
```

Try the simulator:

```bash
# terminal 1
hardware-mcp sim --port 7777
# terminal 2
hardware-mcp check -c examples/simulator.yaml --read
```

Expected output:

```
[ok]   sim-esp32 (SerialDevice): 6 channels
         - temp                     sensor   r   [C]  = 22.57
         - relay1                   actuator rw
         ...
policy: default=deny, 3 rules
```

Create your own config (it's git-ignored):

```bash
hardware-mcp init            # writes ./hardware-mcp.yaml
hardware-mcp check --read    # uses ./hardware-mcp.yaml or $HARDWARE_MCP_CONFIG
```

## Inspect it like an MCP client

The official MCP Inspector is a web UI that calls your tools by hand:

```bash
npx @modelcontextprotocol/inspector hardware-mcp serve -c examples/mock.yaml
```

## Editor

In VS Code, install the Python, Ruff and PlatformIO IDE extensions. Set the interpreter to `.venv`.

## ✅ Done when

- [ ] `pytest` is green
- [ ] `hardware-mcp check -c examples/simulator.yaml --read` shows `[ok]`
- [ ] The MCP Inspector lists 5 tools, and `write_channel` on `led` works
