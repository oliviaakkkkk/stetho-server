# Puck firmware

Arduino sketches for the ESP32 DevKitC, in the order to try them.

| Sketch | What it tests | Wiring |
| --- | --- | --- |
| `01_hello_wifi_scan` | Board works, sees Wi-Fi, prints its device ID | None |
| `02_temp_probe` | DS18B20 temperature probe | Probe + 4.7 kΩ resistor on the breadboard |
| `03_send_to_server` | Sends real temperature to the Railway server every minute | Same as 02 |
| `04_sensor_test` | Prints temperature, vibration, tilt and sound once a second | Probe + LIS3DH + microphone (see the comments at the top) |

Arduino IDE settings: **Tools > Board > esp32 > ESP32 Dev Module**, upload speed 921600, Serial Monitor at **115200** baud.

For sketch 03, copy `secrets_example.h` to `secrets.h` and fill it in. `secrets.h` is ignored by git.
