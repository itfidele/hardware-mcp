# HardwareMCP wire protocol (v1)

The link between the host (`SerialDevice`) and a microcontroller. It's deliberately simple, so you can implement it on any MCU with a UART, or over TCP.

## Framing

- UTF-8, **one JSON object per line**, terminated by `\n` (a `\r` before it is tolerated).
- Max line length: **512 bytes**, including the `\n`. A device that gets a longer line replies `{"id": <id>, "ok": false, "error": "line too long (max 511 bytes)"}`, so the host gets an error instead of a timeout. The host sends `id` first in every request so a device can recover it from a truncated line; if it can't, it replies with `"id": null`.
- Default serial settings: 115200 baud, 8N1.
- The host **ignores any line that isn't a JSON object** (boot logs, debug prints). Devices should ignore non-JSON input too.
- One request in flight at a time. The host matches replies by `id` and discards replies with other ids.
- The host's default timeout is 2 s per request (`timeout:` in the config).
- **Connecting.** On ESP32 boards the serial control lines drive reset and boot mode: "RTS on, DTR off" resets the chip. The OS turns both on when a port opens, so the host turns RTS off first, then DTR, which never passes through the reset state. Boards that restart on connect anyway lose anything sent while they boot, so after opening the port, the host sends `ping` every 0.25 s until a reply to one of those ids arrives, for up to `boot_timeout:` seconds (default 3; `0` turns it off). Any reply counts, even an error, so a device without `ping` still works, as long as it replies to every request that has an `id`.

## Requests (host → device)

| op | Fields | Meaning |
|---|---|---|
| `ping` | `id` | liveness check |
| `describe` | `id` | list channels |
| `read` | `id`, `channel` | get a value |
| `write` | `id`, `channel`, `value` | set a value |

`id` is an integer chosen by the host. Echo it back unchanged.

## Responses (device → host)

Success:
```json
{"id": 7, "ok": true, "value": 1}
```

Failure:
```json
{"id": 7, "ok": false, "error": "unknown channel 'relay9'"}
```

`describe` success:
```json
{"id": 1, "ok": true, "protocol": 1, "channels": [
  {"name": "chip_temp", "kind": "sensor",   "writable": false, "unit": "C", "description": "..."},
  {"name": "relay1",    "kind": "actuator", "writable": true,  "description": "..."}
]}
```

`ping` success: `{"id": 1, "ok": true, "value": "pong", "protocol": 1}`

## Channels

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | string | yes | `[a-z0-9_.]` recommended |
| `kind` | `"sensor"` \| `"actuator"` | yes | |
| `writable` | bool | no | defaults to `kind == "actuator"` |
| `unit` | string | no | `C`, `%`, `s`, `lux`… |
| `description` | string | no | shown to the agent, so make it helpful |

## Values

- Switches accept `0/1`, `true/false`, and `"on"/"off"`, `"high"/"low"`. The device replies with the normalized `0` or `1`.
- Numeric channels reply with numbers. Strings are allowed for enums.
- On a write, reply with the value the channel **now holds**, not just what was sent.

## Standard error strings

The host shows these to the agent, so keep them human-readable:

- `unknown channel '<name>'`
- `unknown op '<op>'`
- `channel is read-only`
- `write requires 'value'`
- `expected on/off (0/1)`
- `line too long (max 511 bytes)`

## Safety requirements for device implementations

1. **All actuators go to their safe state (off) at boot.**
2. Validate every write, and never trust the host blindly.
3. Never block for longer than the host timeout inside a request.

## Reference implementations

- C++/Arduino: `firmware/esp32/src/main.cpp`
- Python: `src/hardware_mcp/protocol.py` → `handle_request()` (used by the simulator)

## Versioning

`protocol` in `describe` and `ping` replies is the version (currently `1`). New optional fields and ops can be added without a bump. Breaking changes bump the number.
