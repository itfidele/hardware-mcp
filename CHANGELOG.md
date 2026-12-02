# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows
[Semantic Versioning](https://semver.org/).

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
- Firmware `LED_RGB_PIN` for boards with an RGB onboard LED; the `esp32-s3` environment uses GPIO48
- Connecting no longer restarts ESP32 boards (RTS is released before DTR), and the serial port is locked so two programs can't talk to one board at once
- Parts catalog (19 sensors, radars and outputs, plug-in first) and board profiles (ESP32, ESP32-S3)
- Pin planner with I2C address, UART, voltage and power checks, and a step-by-step wiring guide
- MCP tools `list_boards`, `list_parts`, `get_part`, `plan_project`; CLI commands `parts` and `plan`
- Sensors not in the catalog: `custom_parts` from a datasheet, your own catalog folders (`catalog_dirs`), `hardware-mcp new-part`
- Project files, and ESPHome configuration generation (`esphome_config` tool, `hardware-mcp esphome` and `esphome-secrets`), validated against ESPHome in CI
- Public-safety checks for secrets and personal data: pre-commit and pre-push hooks, and a GitHub Actions scan of the full history on every push
- Email findings in files and commit metadata warn by default. Enable strict email checks to make them block commits, pushes and releases.
- Release workflow: PyPI trusted publishing, firmware binaries and a GitHub release on `v*` tags
- `py.typed` marker, package classifiers, issue and pull request templates, Dependabot, code of conduct
