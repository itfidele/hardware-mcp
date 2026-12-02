# Roadmap

## v0.1: "Safe hands" (current)
- [x] MCP server: 5 tools, stdio + streamable HTTP
- [x] Policy: allow / confirm / deny, first match wins, default deny
- [x] Human approval via MCP elicitation, fail closed
- [x] JSONL audit log
- [x] Backends: mock, serial (ESP32), Home Assistant
- [x] Wire protocol v1, TCP simulator, ESP32 firmware (+ desktop host build)
- [x] Automated tests that need no hardware
- [x] Secret and personal-data checks on every commit, push and release
- [x] Release workflow: PyPI trusted publishing plus firmware binaries
- [ ] Real-board and live-HA tests (docs 03, 05)
- [ ] Client compatibility matrix (doc 06)
- [ ] Demo GIF/video, PyPI release (doc 07)

## v0.2: "More hardware"
- [ ] ESP32 Wi-Fi transport (`socket://esp32.local:7777`)
- [ ] MicroPython firmware (Raspberry Pi Pico W)
- [ ] MQTT backend
- [ ] Raspberry Pi GPIO backend (`gpiozero`)
- [ ] Range/choices validation from `describe`
- [ ] Sensor channels: DHT22, SHT31, BME280

## v0.3: "Production-ish"
- [ ] HTTP bearer auth
- [ ] Rate limits, time windows and value constraints in policy
- [ ] `hardware-mcp policy test` + shadowed-rule lint
- [ ] MCP resources + subscriptions for live sensor values
- [ ] Dry-run mode
- [ ] Browser flasher (ESP Web Tools)

## Later / ideas
- Multi-step "scenes" that need one approval for several writes
- Approval from a phone (push notification) for headless agents
- Signed firmware command channel (HMAC) for Wi-Fi devices
- Integration with NEXTBUDDY and other Nexttek devices as reference deployments
