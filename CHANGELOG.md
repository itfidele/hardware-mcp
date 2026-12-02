# Changelog

## [0.1.0] - unreleased
### Added
- MCP server with `list_devices`, `describe_device`, `get_policy`, `read_channel`, `write_channel`
- Policy engine (allow / confirm / deny), human approval via MCP elicitation (fails closed)
- JSONL audit log
- Device backends: mock, serial (pyserial, including `socket://`), Home Assistant REST
- Wire protocol v1, TCP simulator, ESP32/ESP32-S3 reference firmware with desktop host build
- CLI: `serve` (stdio/http), `check`, `sim`, `init`
- Serial connect handshake: the host pings until the board answers (`boot_timeout`, default 3 s), so the first request isn't lost when opening the port resets the board
- Firmware `RELAY_ACTIVE_LOW` build flag (default 1, for optocoupler relay modules), so the relay is really off at boot
- Firmware replies `line too long` to oversized requests instead of dropping them silently
- Home Assistant `entities:` allowlist fails closed: `[]` or an empty key exposes nothing
- Unknown devices are rejected before the approval prompt is shown
