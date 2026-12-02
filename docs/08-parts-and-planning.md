# 8 · Parts catalog and project planning

**Goal:** the AI helps someone build a hardware project from tested data: it picks parts, plans safe pins, checks power, and writes the wiring guide. It never invents pin numbers.
**Status:** ✅ Catalog, board profiles, planner, sensors not in the catalog, project files, and ESPHome firmware configs (validated with ESPHome 2026.11). ⏳ No part is verified on real hardware yet; HardwareMCP's own USB firmware modules for these parts come next ([ROADMAP](ROADMAP.md)).

## Use it

From Claude Code or Codex, ask something like: *"I want to detect whether someone is in the room and log the temperature. Use plug-in sensors where you can, on my ESP32-S3."* The AI calls these tools:

| Tool | What it does |
|---|---|
| `list_boards` | Boards with a profile |
| `list_parts` | Search by what a part measures, its category or its name (`presence`, `co2`, `60 GHz`); `plug_in_only` for Qwiic / STEMMA QT |
| `get_part` | One part's connection, power, I2C address, channels, libraries and notes |
| `plan_project` | Pins, I2C addresses, UART count, signal voltages, power budget, and a step-by-step `wiring_guide` |
| `esphome_config` | An ESPHome configuration for the plan: firmware with community-tested drivers ([below](#firmware-with-esphome)) |

`plan_project` and `esphome_config` also take `custom_parts`: sensors the AI describes from a datasheet ([below](#sensors-not-in-the-catalog)).

The same from a terminal:

```bash
hardware-mcp parts                       # the whole catalog
hardware-mcp parts presence              # filter
hardware-mcp plan --board esp32-s3-devkitc-1 sht4x xm125 ld2410
hardware-mcp plan --board esp32-s3-devkitc-1 sht4x ld2410 --json
hardware-mcp plan --project greenhouse.yaml           # from a project file
hardware-mcp esphome --project greenhouse.yaml -o greenhouse-esphome.yaml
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

## Sensors not in the catalog

Any sensor that speaks I2C, UART, 1-Wire, a digital or analog signal, or PWM can be planned. There are three ways, from quickest to most reusable:

1. **Ask the AI.** Give it the sensor's name or datasheet. It describes the part in `custom_parts`, using a similar catalog part from `get_part` as the template, and plans with it. The plan marks custom parts so you double-check them.
2. **Your own catalog folder.** For parts you reuse, write one file per part:

   ```bash
   hardware-mcp new-part my-ph-probe --interface analog --dir ./catalog
   ```

   Replace every `TODO` with values from the datasheet; the part won't load until you do. Then use the folder with `--catalog ./catalog` on the command line, `catalog_dirs: [./catalog]` in a project file, or `catalog_dirs:` in `hardware-mcp.yaml` for the MCP server. A folder can also hold `boards/`.
3. **The built-in catalog,** so everyone gets it: add the file to `src/hardware_mcp/catalog/parts/` in a pull request and run `pytest tests/test_catalog.py tests/test_universal.py`.

The rules are the same everywhere: use only facts from the datasheet or the maker's documentation, and leave `verified: false` until a person has run the part on a real board (then add a note saying which board). Ids must be unique across all sources: a folder or custom part can't silently replace a built-in one.

## Project files

```yaml
# greenhouse.yaml
name: greenhouse
board: esp32-s3-devkitc-1
parts: [sht4x, scd40, ld2410, soil-moisture, relay]
catalog_dirs: [./catalog]     # optional, relative to this file
custom_parts: []              # optional, same fields as a part file
```

## Firmware with ESPHome

[ESPHome](https://esphome.io) builds firmware with community-tested drivers for hundreds of sensors. HardwareMCP turns a plan into an ESPHome configuration; ESPHome builds and uploads it.

```bash
pip install esphome
hardware-mcp esphome --project greenhouse.yaml -o greenhouse-esphome.yaml
hardware-mcp esphome-secrets .        # secrets.yaml: random API and OTA keys, your Wi-Fi to fill in
esphome run greenhouse-esphome.yaml   # first upload over USB, later ones over Wi-Fi
```

- 16 of the 19 catalog parts have an ESPHome snippet (`hardware-mcp parts` shows which). The generator lists any part without one; use HardwareMCP's firmware for those.
- Every generated config is checked against ESPHome's own validator in CI. Snippets only use component and option names from the pinned ESPHome release; bump that pin deliberately.
- `secrets.yaml` holds your Wi-Fi password. It's git-ignored, the public-safety check refuses to commit it, and HardwareMCP never fills in real values.
- An ESPHome board talks over Wi-Fi, not USB. To read it from the MCP server today, add it to Home Assistant and use the [Home Assistant backend](05-home-assistant.md). A direct ESPHome backend is on the [roadmap](ROADMAP.md).
- Relays start off at every boot (`restore_mode: ALWAYS_OFF`), like HardwareMCP's own firmware.

## Add a board

Create `src/hardware_mcp/catalog/boards/<id>.yaml` with the header GPIOs in order of preference, every reserved pin with its reason, input-only and ADC1 pins, default I2C pins, free UARTs, a conservative power budget, the PlatformIO board id (`pio_board`, also used by ESPHome), and the PlatformIO environment that builds HardwareMCP's firmware for it.
