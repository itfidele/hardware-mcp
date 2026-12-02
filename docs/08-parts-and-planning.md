# 8 · Parts catalog and project planning

**Goal:** the AI helps someone build a hardware project from tested data: it picks parts, plans safe pins, checks power, and writes the wiring guide. It never invents pin numbers.
**Status:** ✅ Catalog, board profiles, planner and MCP tools. ⏳ No part is verified on real hardware yet, and firmware for these parts is the next step ([ROADMAP](ROADMAP.md)).

## Use it

From Claude Code or Codex, ask something like: *"I want to detect whether someone is in the room and log the temperature. Use plug-in sensors where you can, on my ESP32-S3."* The AI calls these tools:

| Tool | What it does |
|---|---|
| `list_boards` | Boards with a profile |
| `list_parts` | Search by what a part measures, its category or its name (`presence`, `co2`, `60 GHz`); `plug_in_only` for Qwiic / STEMMA QT |
| `get_part` | One part's connection, power, I2C address, channels, libraries and notes |
| `plan_project` | Pins, I2C addresses, UART count, signal voltages, power budget, and a step-by-step `wiring_guide` |

The same from a terminal:

```bash
hardware-mcp parts                       # the whole catalog
hardware-mcp parts presence              # filter
hardware-mcp plan --board esp32-s3-devkitc-1 sht4x xm125 ld2410
hardware-mcp plan --board esp32-s3-devkitc-1 sht4x ld2410 --json
```

`plan` exits with code 1 if the plan has errors, so scripts can check it.

## Standards

The catalog follows existing standards instead of inventing its own:

| Area | Standard |
|---|---|
| Plug-in connector | **Qwiic / STEMMA QT**: JST-SH 4-pin, 3.3 V, I2C. Wire colours: black GND, red 3.3 V, blue SDA, yellow SCL. Parts with this connector daisy-chain port to port |
| Addresses | 7-bit I2C addresses, default first |
| Values | SI unit symbols (°C, %, hPa, lx, mm, ppm) and Home Assistant `device_class` names (`temperature`, `occupancy`, `motion`, `carbon_dioxide`...) |
| Firmware libraries | PlatformIO registry ids (`owner/name`) |
| Data format | One YAML file per part or board, validated by typed models; export the JSON Schema with `python -c "import json; from hardware_mcp.catalog import Part; print(json.dumps(Part.model_json_schema(), indent=2))"` |

Plug-in parts are the default. Parts without a plug-in version, such as the most common presence radars (HLK-LD2410, Seeed MR60 series), are wired with jumper wires using the plan's tables.

## What's in the catalog

Run `hardware-mcp parts` for the current list. It covers:

- **Temperature and humidity:** SHT4x, AHT20, BME280 (plus pressure), DS18B20 waterproof probe
- **Air:** SCD40 / SCD41 CO2
- **Presence and motion:** HLK-LD2410 24 GHz radar; 60 GHz radars Acconeer XM125 (plug-in), Seeed MR60BHA1 (breathing and heart rate), Seeed MR60FDA1 (fall detection); RCWL-0516 microwave radar; HC-SR501 PIR; MPU-6050 accelerometer
- **Distance and light:** VL53L1X time-of-flight, HC-SR04 ultrasonic, VEML7700 light
- **Power, soil, outputs:** INA219 current monitor, capacitive soil moisture, SSD1306 OLED, relay module

Boards: `esp32-s3-devkitc-1` (including N16R8 copies) and `esp32-devkitc` (classic ESP32-WROOM-32).

## What the planner checks

- **Pins:** never a reserved pin (strapping, USB, flash or PSRAM, onboard LED). Analog parts get ADC1 pins, because ADC2 stops working while Wi-Fi is on. Outputs never go on input-only pins. Scarce pins are spent last.
- **I2C:** every plug-in part shares the bus. A second copy of a part moves to its alternate address, with instructions; if none is left, the plan suggests a Qwiic I2C multiplexer.
- **UART:** no more serial parts than the board has free hardware UARTs.
- **Voltage:** a part whose signals are 5 V gets a warning and a level shifter or divider in the parts list.
- **Power:** estimated peak current per rail against a conservative budget.
- **Trust:** every part not yet verified on real hardware is listed in the warnings.

Problems come back in `errors` and `warnings`, not as failures, so the AI can adjust the plan with you.

## Add a part

1. Create `src/hardware_mcp/catalog/parts/<id>.yaml`; the file name must match `id`. Copy a similar part as a template.
2. Fill in the connection (`interface`, `connector`, `i2c` or `signals`), `power` (rail, peak current, signal voltage), `channels` with units and plausible ranges, `libraries` and practical `notes`. Use only facts from the part's datasheet or its maker's documentation.
3. Leave `verified: false`. Set it to `true` only after a person has run the part on a real board, and add a note saying which board.
4. Run `pytest tests/test_catalog.py`: it checks the conventions above.

## Add a board

Create `src/hardware_mcp/catalog/boards/<id>.yaml` with the header GPIOs in order of preference, every reserved pin with its reason, input-only and ADC1 pins, default I2C pins, free UARTs, a conservative power budget, and the PlatformIO environment that builds the firmware for it.
