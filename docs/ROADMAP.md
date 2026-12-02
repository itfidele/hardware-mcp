# Roadmap

## Direction

HardwareMCP is becoming the **hardware engineer for software engineers**. You write the software (the "brain") in Claude Code or Codex. HardwareMCP handles the electronics: which parts you need, how to wire them, what is connected, firmware, testing, and finally a PCB and an enclosure.

The knowledge lives in the MCP server as **tools**, so every MCP client gets it. Short workflow guides (a Claude skill, `AGENTS.md` for Codex) tell the AI how to use them.

A project is one file: the board, the parts and the rules.

```yaml
# projects/greenhouse.yaml
board: esp32-s3-devkitc-1
parts: [sht31, soil-moisture, relay]
```

From that file HardwareMCP plans pins, writes the wiring guide, builds the firmware, verifies each part, and later exports the PCB.

### Principles

- Tested data, not improvisation: a part enters the catalog only after a person has run it on a real board.
- The human approves anything physical: uploading firmware always needs approval, because firmware can drive any pin and bypass the policy.
- Read-only detection: HardwareMCP never drives a pin just to find out what is connected.
- Low voltage only (3.3 V / 5 V). Mains-powered designs are out of scope.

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
- [ ] Real-board test (doc 03), starting with an ESP32-S3-DevKitC-1
- [ ] Live Home Assistant test (doc 05)
- [ ] Client compatibility matrix, including Codex (doc 06)
- [ ] Demo GIF/video, PyPI release (doc 07)

## v0.2: "Any board"

- [ ] Board profiles: pins, safe pins, onboard LED type, USB type and upload settings per board. Done: ESP32 (WROOM-32), ESP32-S3. Next: ESP32-S2, ESP32-C3
- [ ] Upload loop: release the serial port for uploading, refresh the channel list after a reflash
- [ ] `upload_firmware` tool, always human-approved
- [x] Setup guides for Claude Code and Codex
- [ ] ESP32 Wi-Fi transport (`socket://esp32.local:7777`)

## v0.3: "Plug and play"

- [x] Parts catalog: wiring, voltage and expected reading range per part. 19 parts, plug-in first, including 24 and 60 GHz radars (doc 08)
- [ ] Verify each catalog part on a real board
- [x] Pin planner and power budget for a board plus parts
- [x] Wiring guide as step-by-step tables
- [ ] Wiring diagram image
- [x] Sensors not in the catalog: custom parts from a datasheet, your own catalog folders, `new-part` templates
- [x] Project files
- [x] ESPHome configuration generated from the plan, checked by ESPHome's validator in CI
- [ ] Direct ESPHome backend (native API), so ESPHome boards work without Home Assistant
- [ ] HardwareMCP USB firmware modules per part, built from the project file
- [ ] Detection: I2C scan with chip-ID checks, 1-Wire search
- [ ] `verify_project`: pass/fail per part, with the likely wiring fault
- [ ] Workflow guides: Claude skill and `AGENTS.md`

## v0.4: "Make it"

- [ ] Schematic and bill of materials (KiCad) from the project file
- [ ] Carrier-board PCB from a tested template, exported as Gerber files for JLCPCB / PCBWay
- [ ] 3D-printable enclosure sized to the board
- [ ] Human design-review checklist before ordering

## Hardening

- [ ] HTTP bearer auth
- [ ] Rate limits, time windows and value constraints in policy
- [ ] `hardware-mcp policy test` + shadowed-rule lint
- [ ] MCP resources + subscriptions for live sensor values
- [ ] Dry-run mode
- [ ] Browser flasher (ESP Web Tools)

## More hardware

- [ ] MicroPython firmware (Raspberry Pi Pico W)
- [ ] Other chip families via PlatformIO (RP2040, STM32)
- [ ] MQTT backend
- [ ] Raspberry Pi GPIO backend (`gpiozero`)

## Left to people

These need engineers or accredited labs, not software:

- PCB sign-off for anything beyond the carrier-board template
- Certification: FCC, CE (including the radio rules for Wi-Fi / Bluetooth), electrical safety
- Cybersecurity compliance (for example the EU Cyber Resilience Act, UK PSTI)
- Manufacturing and mass production

## Later / ideas

- Multi-step "scenes" that need one approval for several writes
- Approval from a phone (push notification) for headless agents
- Signed firmware command channel (HMAC) for Wi-Fi devices
- Integration with NEXTBUDDY and other Nexttek devices as reference deployments
