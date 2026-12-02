# Testing guide

There are four layers. Run the cheap ones constantly and the hardware layer before every release.

```
Layer 1  unit            pytest, no I/O                         < 1 s
Layer 2  integration     simulator, firmware-on-host, MCP client  ~ 5 s
Layer 3  client          MCP Inspector, Claude Desktop          manual, 5 min
Layer 4  hardware        real ESP32 / Home Assistant            manual, 15 min
```

## Layer 1 + 2: automated (run before every commit)

```bash
pytest                       # everything
pytest -v -k permissions     # one area
pytest -x --lf               # rerun the last failures, stop at the first
ruff check . && ruff format --check .
```

| File | What it proves |
|---|---|
| `test_permissions.py` | first-match-wins, default deny, wildcards, invalid rules rejected |
| `test_config.py` | YAML parsing, `*_env` secrets, the example configs load |
| `test_mock_and_protocol.py` | mock device behaviour, protocol encode/decode, noise ignored |
| `test_serial_simulator.py` | `SerialDevice` ↔ TCP simulator over a real socket, boot banner skipped, unreachable device errors cleanly |
| `test_firmware_host.py` | the **real `main.cpp`**, compiled for your PC, ↔ `SerialDevice`. Needs g++ and git; skips otherwise. |
| `test_homeassistant.py` | the HA backend against a mocked REST API |
| `test_server.py` | a real MCP client ↔ server: allow, deny, confirm (approve, decline, cancel, false), fail closed without elicitation, both protocol generations, audit log contents |
| `test_cli.py` | `hardware-mcp serve` as a subprocess over stdio (as Claude Desktop runs it), `check`, `init` |

### Writing tests

- **No network, no hardware** in automated tests. Use `MockDevice`, the `simulator` fixture or `httpx.MockTransport`.
- For MCP behaviour, use the in-process client:

  ```python
  async with Client(server, elicitation_callback=approve("accept")) as c:
      r = await c.call_tool("write_channel", {"device": "mock", "channel": "relay1", "value": 1})
  ```

- Every bug fix gets a regression test first.

## Layer 3: client (before merging tool changes)

```bash
npx @modelcontextprotocol/inspector hardware-mcp serve -c examples/mock.yaml
```

Checklist:
- [ ] 5 tools are listed, and `write_channel`'s schema has **no** `approval` field
- [ ] `write_channel mock led 1` → ok
- [ ] `write_channel mock relay1 1` → approval form → Approve → ok; Decline → error
- [ ] `audit.jsonl` has one line per write attempt

Then repeat the 5 demo prompts from [06-connect-clients.md](06-connect-clients.md) in Claude Desktop.

## Layer 4: hardware (before every release)

**Serial / ESP32**
- [ ] Flash, then `hardware-mcp check --read` → `[ok]` with 5 channels
- [ ] Press BOOT → `button` reads 1
- [ ] Claude toggles the `led` with no prompt and `relay1` with a prompt; the relay clicks
- [ ] Unplug USB → `read_channel` returns a clean error (no hang or crash); replug → works again without restarting the server
- [ ] Reset the board mid-session → the server recovers
- [ ] Power cycle → the relay is **off** at boot (if not, fix `RELAY_ACTIVE_LOW`: see doc 03)
- [ ] Right after plugging in, the first `check --read` succeeds (the connect handshake waits out the reset)

**Serial results**

| Date | Board | Host | Result |
|---|---|---|---|
| 2026-12-02 | ESP32-S3 N16R8, built-in USB, `esp32-s3` env | macOS, Apple silicon | `check --read` ok (5 channels). Through the MCP server: reads ok, `led` write allowed, `relay1` write denied by policy and audited. Reconnecting doesn't restart the board. Not yet tested: relay, unplug/replug, Claude/Codex chat |

**Home Assistant**
- [ ] `check --read` lists only the allowlisted entities; `entities: []` lists none
- [ ] A switch toggles; a lock with a `deny` rule is refused and the audit log says `denied`
- [ ] A wrong token → a clear HTTP 401 error

### Hardware matrix (record results)

| Date | Board | Firmware rev | OS / port | Result | Tester |
|---|---|---|---|---|---|
| | ESP32 DevKit (CP2102) | | | | |
| | ESP32-S3 DevKitC-1 | | | | |

## CI

`.github/workflows/ci.yml` runs ruff and pytest on Python 3.10–3.13 (Ubuntu, including the firmware host test), plus pytest on macOS and Windows, and a PlatformIO firmware build for both boards.
