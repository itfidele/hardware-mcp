# 3 · ESP32 firmware

**Goal:** an ESP32 (classic or S3) running `firmware/esp32`, which the server controls over USB.
**Status:** ✅ The firmware compiles and passes the protocol tests on a desktop host (`tests/test_firmware_host.py`). ⏳ It still needs testing on a real board, which is your first hardware task.

## Hardware for the demo

| Part | Notes |
|---|---|
| ESP32 DevKit (CP2102 or CH340) or ESP32-S3 DevKitC-1 | any board works; adjust the pins in `platformio.ini` |
| 5 V relay module with **optocoupler** | IN → `RELAY_PIN` (26 on esp32dev, 4 on S3), VCC → 5V, GND → GND. Check its trigger level: see [Relay polarity](#relay-polarity) |
| USB fan or LED strip on the relay's low-voltage side | **Do not switch mains** for the demo |
| Optional: DHT22 / SHT31 | for a real room-temperature channel (task 3.3) |

Default channels: `chip_temp`, `button` (BOOT), `uptime`, `led`, `relay1`. The relay is **off at boot** for fail-safe behaviour, provided the firmware knows your module's polarity.

### Relay polarity

Relay modules come in two kinds. If the firmware is built for the wrong one, the relay is **on** at boot and `relay1 = 1` turns it off.

| Your module | Build flag | The relay energizes when IN is |
|---|---|---|
| Low-level trigger: most 5 V optocoupler modules, or a module with its H/L jumper on L | `-DRELAY_ACTIVE_LOW=1` (default) | LOW |
| High-level trigger, or your own transistor/MOSFET driver | `-DRELAY_ACTIVE_LOW=0` | HIGH |

The flag is in `build_flags` in `platformio.ini`. Either way, the agent sees `relay1 = 1` as on.

**Check it before you connect a load.** Flash, power-cycle the board, and watch the relay: it must stay released (its LED off) after boot and click on only when you write `relay1 = 1`. If it's the other way round, flip the flag and flash again.

## Flash

```bash
cd firmware/esp32
pio run -e esp32dev -t upload          # or: -e esp32-s3
pio device monitor                      # 115200 baud
```

In the monitor, type `{"id":1,"op":"describe"}` and press Enter. You should get a JSON reply listing the channels.

On boards without auto-reset, hold **BOOT** while the upload starts. On ESP32-S3 with native USB, the `esp32-s3` env already sets `ARDUINO_USB_CDC_ON_BOOT=1`.

### ESP32-S3 boards (built-in USB)

Tested on an ESP32-S3 with 16 MB flash and 8 MB PSRAM ("N16R8"), using the `esp32-s3` environment.

- The onboard LED is an RGB LED. The `esp32-s3` environment drives it on GPIO48 (`LED_RGB_PIN`). Board revision v1.1 uses GPIO38.
- On chips with 8 MB PSRAM ("R8"), GPIO35–37 belong to the PSRAM. Don't wire parts to them.
- Firmware that's already on a new board may not support automatic upload. Enter upload mode by hand: hold **BOOT**, press and release **RESET**, then release **BOOT**. The port name can change while the board is in upload mode.
- Back up the firmware that's on the board before your first upload, and keep the backup outside the repository: it can contain Wi-Fi passwords.

  ```bash
  esptool --port /dev/cu.usbmodemXXXX --after no-reset read-flash 0 ALL backup.bin
  ```

- If the board stays in upload mode after an upload (a serial monitor shows `waiting for download`), press RESET without holding BOOT, or restart it without the USB reset lines:

  ```bash
  esptool --port /dev/cu.usbmodemXXXX --before no-reset --after watchdog-reset chip-id
  ```

  A BOOT button that's held down, or anything else pulling GPIO0 low, sends every reset into upload mode.

## Connect the server

Find the port:
- macOS: `ls /dev/cu.usbserial-* /dev/cu.usbmodem*`
- Linux: `ls /dev/ttyUSB* /dev/ttyACM*` (add yourself to the `dialout` group if you get "permission denied")
- Windows: Device Manager → Ports → `COM5`

Then:

```bash
cp examples/esp32.yaml hardware-mcp.yaml     # edit `url:` to your port
hardware-mcp check --read
```

**Close the PlatformIO serial monitor first.** Only one program can hold the port at a time.

The server connects without restarting the board: it switches the serial reset lines off in an order that never resets an ESP32, so outputs keep their state when it reconnects. If a board does restart on connect, the server waits for it by pinging for up to `boot_timeout:` seconds (default 3). If your `setup()` takes longer, for example to join Wi-Fi, raise it.

The server locks the port while it's connected. **Before uploading firmware, end the Claude Code or Codex session that used the hardware tools**, or the upload fails with "port busy".

## Test without a board (desktop host build)

The real `src/main.cpp` compiles for your PC against a small Arduino shim (`test/host/Arduino.h`), with Serial mapped to stdin/stdout:

```bash
./firmware/esp32/test/host/build.sh
printf '%s\n' '{"id":1,"op":"describe"}' '{"id":2,"op":"write","channel":"relay1","value":"on"}' \
  | ./firmware/esp32/test/host/fw_host
pytest tests/test_firmware_host.py -v      # SerialDevice ↔ real firmware logic
```

## Add a channel (for example a DHT22)

1. Add an entry to `CHANNELS[]`: `{"room_temp", "sensor", false, "C", "DHT22 temperature"}`
2. Handle it in `readChannel()` (and in `writeChannel()` for actuators).
3. Add the library to `lib_deps` in `platformio.ini`.
4. For the host build, stub the sensor in `test/host/Arduino.h` or guard it with `#ifdef ARDUINO`.
5. Update the expected set in `tests/test_firmware_host.py`.

## Tasks

- [ ] **3.1 Real-board test.** Flash, run `check --read`, toggle `relay1` from Claude Desktop, and record the result in `docs/TESTING.md` → "hardware matrix".
- [ ] **3.2 PWM channel** (`fan` 0–100 with `ledcWrite`) and a range check in firmware.
- [ ] **3.3 DHT22/SHT31 `room_temp`** for the demo ("if it's above 26 °C…").
- [ ] **3.4 Watchdog / dead-man switch.** Optionally turn actuators off if no command arrives for N minutes.
- [ ] **3.5 Wi-Fi transport.** A TCP server on the ESP32 speaking the same protocol, so the config becomes `url: socket://esp32.local:7777`. No host changes are needed: pyserial already handles `socket://`.
- [ ] **3.6 MicroPython port** for the Raspberry Pi Pico (about 80 lines; it reaches more makers).

## ✅ Done when

- [ ] `hardware-mcp check --read` shows `[ok]` against a real board
- [ ] Claude Desktop toggles the relay, with an approval prompt
- [ ] There is a photo or GIF of the setup in `docs/assets/` for the README
