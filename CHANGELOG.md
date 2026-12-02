# Changelog

## [0.1.0] - unreleased
### Added
- MCP server with `list_devices`, `describe_device`, `get_policy`, `read_channel`, `write_channel`
- Policy engine (allow / confirm / deny), human approval via MCP elicitation (fails closed)
- JSONL audit log
- Device backends: mock, serial (pyserial, including `socket://`), Home Assistant REST
- Wire protocol v1, TCP simulator, ESP32/ESP32-S3 reference firmware with desktop host build
- CLI: `serve` (stdio/http), `check`, `sim`, `init`
