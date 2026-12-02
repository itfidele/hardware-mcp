# 5 · Home Assistant backend

**Goal:** expose selected Home Assistant entities to agents, with the same policy layer.
**Status:** ✅ Implemented (`devices/homeassistant.py`) and unit-tested against a mocked HA API. ⏳ It still needs a test against a live instance.

## Setup

1. In HA, go to **your profile → Security → Long-lived access tokens → Create token**.
2. Export the token, never putting it in YAML:

   ```bash
   export HA_TOKEN="eyJhbGciOi..."
   ```

3. Configure (see `examples/homeassistant.yaml`):

   ```yaml
   devices:
     - name: home
       type: homeassistant
       url: http://homeassistant.local:8123
       token_env: HA_TOKEN
       entities:                      # allowlist, strongly recommended
         - sensor.office_temperature
         - switch.desk_fan
         - lock.front_door
   ```

4. Run `hardware-mcp check -c examples/homeassistant.yaml --read`.

## Mapping

| HA domain | Channel kind | Write mapping (`value` truthy → / falsy →) |
|---|---|---|
| `sensor`, `binary_sensor`, `weather`, `sun`, `person`, `device_tracker` | sensor | read-only |
| `switch`, `light`, `fan`, `input_boolean`, `media_player` | actuator | `turn_on` / `turn_off` |
| `lock` | actuator | `lock` / `unlock` |
| `cover` | actuator | `open_cover` / `close_cover` |

Other domains (`automation`, `script` and so on) are hidden in v0.1 on purpose.

Without an `entities:` key, every supported entity is exposed. For a real home, always set the allowlist.

The allowlist fails closed: `entities: []`, or an `entities:` key whose items are all commented out, exposes nothing.

## Tasks

- [ ] **5.1 Live test.** Run against a real HA instance (or the HA dev container) and record the result in the testing matrix.
- [ ] **5.2 Attributes on write**: brightness, color and fan percentage (`value: {"brightness_pct": 40}`).
- [ ] **5.3 Area filter**: `areas: [office]` instead of listing entities.
- [ ] **5.4 WebSocket API** for push updates, paired with MCP resources (task 2.4).
- [ ] **5.5 Scripts as actions**: `script.*` exposed as writable, always `confirm` by default.

## How to test

```bash
pytest tests/test_homeassistant.py -v     # uses httpx.MockTransport, no HA needed
```

For a local HA without your production home:

```bash
docker run -d --name ha -p 8123:8123 ghcr.io/home-assistant/home-assistant:stable
# onboard at http://localhost:8123, add a "Demo" integration for fake entities
```
