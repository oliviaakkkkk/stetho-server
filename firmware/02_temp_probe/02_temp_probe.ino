// Stetho test 2: read the DS18B20 temperature probe.
//
// Libraries (Sketch > Include Library > Manage Libraries):
//   "OneWire" by Paul Stoffregen
//   "DallasTemperature" by Miles Burton
//
// Wiring on the solderless breadboard (no soldering):
//   Probe red wire    -> ESP32 3V3
//   Probe black wire  -> ESP32 GND
//   Probe yellow (or white) data wire -> ESP32 GPIO 4
//   4.7 kOhm resistor between the data wire and 3V3  (required!)

#include <OneWire.h>
#include <DallasTemperature.h>

const int PROBE_PIN = 4;

OneWire oneWire(PROBE_PIN);
DallasTemperature probe(&oneWire);

void setup() {
  Serial.begin(115200);
  delay(1000);
  probe.begin();
  Serial.printf("\nFound %d temperature probe(s).\n", probe.getDeviceCount());
  if (probe.getDeviceCount() == 0) {
    Serial.println("None found: check the three wires and the 4.7 kOhm resistor.");
  }
}

void loop() {
  probe.requestTemperatures();          // takes about 0.75 s
  float c = probe.getTempCByIndex(0);
  if (c == DEVICE_DISCONNECTED_C) {
    Serial.println("Probe not responding (check wiring)");
  } else {
    Serial.printf("Temperature: %.2f C  (%.1f F)\n", c, c * 9.0 / 5.0 + 32);
  }
  delay(2000);
}
