# HardwareMCP ESP32 firmware

Reference firmware for the HardwareMCP protocol. See [docs/03-esp32-firmware.md](../../docs/03-esp32-firmware.md).

| Channel     | Kind     | Notes                          |
|-------------|----------|--------------------------------|
| `chip_temp` | sensor   | internal die temp, approximate |
| `button`    | sensor   | BOOT button, active-low        |
| `uptime`    | sensor   | seconds                        |
| `led`       | actuator | `LED_PIN`, or `LED_RGB_PIN` for an RGB LED (ESP32-S3-DevKitC-1) |
| `relay1`    | actuator | `RELAY_PIN`, off at boot. Set `RELAY_ACTIVE_LOW` for your module |

```bash
pio run -e esp32dev -t upload      # or -e esp32-s3
pio device monitor                  # type: {"id":1,"op":"describe"}
```
