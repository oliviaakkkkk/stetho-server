// Stetho test 4: read all three sensors together and print them once a second.
// Temperature (DS18B20), vibration (LIS3DH) and sound (ICS-43434). No Wi-Fi yet.
//
// Libraries (Sketch > Include Library > Manage Libraries):
//   "Adafruit LIS3DH" (say yes to installing its extra libraries)
//   "OneWire" by Paul Stoffregen, "DallasTemperature" by Miles Burton
// Needs the "esp32 by Espressif" boards package version 3.x (for ESP_I2S.h).
//
// Wiring (put ESP32 3V3 on the breadboard + rail and GND on the - rail first):
//   LIS3DH  VIN -> +rail   GND -> -rail   SCL -> GPIO 22   SDA -> GPIO 21
//   Mic     3V  -> +rail   GND -> -rail   BCLK -> GPIO 14  LRCL -> GPIO 15
//           DOUT -> GPIO 32   SEL -> -rail
//   Probe   red -> +rail   black -> -rail   yellow -> GPIO 4
//           4.7 kOhm resistor from GPIO 4's row to the +rail

#include <Wire.h>
#include <Adafruit_LIS3DH.h>
#include <ESP_I2S.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <math.h>

const int PROBE_PIN = 4;
const int MIC_BCLK = 14, MIC_LRCL = 15, MIC_DOUT = 32;
const int ACCEL_SAMPLES = 200;     // about 0.15 s at 1,344 Hz
const int MIC_SAMPLES = 1024;      // 64 ms of sound at 16 kHz

Adafruit_LIS3DH accel;
I2SClass mic;
OneWire oneWire(PROBE_PIN);
DallasTemperature probe(&oneWire);
bool accelOk = false, micOk = false;
int32_t micBuf[MIC_SAMPLES];

void setup() {
  Serial.begin(115200);
  delay(3000);
  Serial.println("\n=== Stetho sensor test ===");

  probe.begin();
  probe.setWaitForConversion(false);   // don't freeze 0.75 s per reading
  probe.requestTemperatures();
  Serial.printf("Temperature probe: %s\n", probe.getDeviceCount() ? "found" : "NOT found (check wires + resistor)");

  accelOk = accel.begin(0x18);
  if (accelOk) {
    accel.setRange(LIS3DH_RANGE_2_G);
    accel.setDataRate(LIS3DH_DATARATE_LOWPOWER_1K6HZ);
  }
  Serial.printf("Accelerometer: %s\n", accelOk ? "found" : "NOT found (check VIN, GND, SDA->21, SCL->22)");

  mic.setPins(MIC_BCLK, MIC_LRCL, -1, MIC_DOUT);   // bclk, ws, dout (unused), din
  micOk = mic.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO, I2S_STD_SLOT_LEFT);
  Serial.printf("Microphone: %s\n\n", micOk ? "started" : "FAILED to start");
  Serial.println("temp_C   vib_rms_g   tilt_deg   sound_dB");
}

void loop() {
  // --- Temperature ---
  float tempC = probe.getTempCByIndex(0);
  probe.requestTemperatures();              // start the next reading for next loop

  // --- Vibration: shaking around the average (gravity removed), plus tilt ---
  float vibRms = NAN, tiltDeg = NAN;
  if (accelOk) {
    float mx = 0, my = 0, mz = 0, mags[ACCEL_SAMPLES];
    for (int i = 0; i < ACCEL_SAMPLES; i++) {
      accel.read();
      mx += accel.x_g; my += accel.y_g; mz += accel.z_g;
      mags[i] = sqrtf(accel.x_g * accel.x_g + accel.y_g * accel.y_g + accel.z_g * accel.z_g);
      delayMicroseconds(700);
    }
    mx /= ACCEL_SAMPLES; my /= ACCEL_SAMPLES; mz /= ACCEL_SAMPLES;
    float mean = 0, var = 0;
    for (int i = 0; i < ACCEL_SAMPLES; i++) mean += mags[i];
    mean /= ACCEL_SAMPLES;
    for (int i = 0; i < ACCEL_SAMPLES; i++) var += (mags[i] - mean) * (mags[i] - mean);
    vibRms = sqrtf(var / ACCEL_SAMPLES);
    tiltDeg = acosf(fminf(1.0f, fabsf(mz) / sqrtf(mx * mx + my * my + mz * mz))) * 180.0f / PI;
  }

  // --- Sound loudness (relative dB; higher = louder) ---
  float soundDb = NAN;
  if (micOk) {
    size_t got = mic.readBytes((char*)micBuf, sizeof(micBuf)) / sizeof(int32_t);
    if (got > 0) {
      double sum = 0, sumSq = 0;
      for (size_t i = 0; i < got; i++) sum += (micBuf[i] >> 8);      // 24-bit sample
      double avg = sum / got;
      for (size_t i = 0; i < got; i++) { double s = (micBuf[i] >> 8) - avg; sumSq += s * s; }
      double rms = sqrt(sumSq / got);
      soundDb = (rms > 0) ? 20.0 * log10(rms / 8388608.0) + 120.0 : 0;  // shifted so quiet is ~30-50
    }
  }

  Serial.printf("%6.2f   %9.4f   %8.1f   %8.1f\n",
                tempC == DEVICE_DISCONNECTED_C ? NAN : tempC, vibRms, tiltDeg, soundDb);
  delay(800);
}
