// Stetho test 3: join Wi-Fi and send a real temperature reading to the
// Railway server once a minute. Vibration, sound and power come later.
//
// Needs: the wiring and libraries from test 2, and a secrets.h file
// (copy secrets_example.h to secrets.h and fill it in).

#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <time.h>
#include <esp_mac.h>
#include "secrets.h"

const int PROBE_PIN = 4;
const unsigned long SEND_EVERY_MS = 60000;   // once a minute

OneWire oneWire(PROBE_PIN);
DallasTemperature probe(&oneWire);
String deviceId;
bool firstUpload = true;
unsigned long lastSend = 0;

const char* bootReason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "power_on";
    case ESP_RST_SW:      return "software";
    case ESP_RST_PANIC:   return "crash";
    case ESP_RST_BROWNOUT:return "brownout";
    default:              return "other";
  }
}

// Reads the ID straight from the chip, so it is right even before Wi-Fi starts
String readDeviceId() {
  uint8_t m[6];
  esp_read_mac(m, ESP_MAC_WIFI_STA);
  char buf[18];
  snprintf(buf, sizeof(buf), "%02X:%02X:%02X:%02X:%02X:%02X", m[0], m[1], m[2], m[3], m[4], m[5]);
  return String(buf);
}

bool timeReady() { return time(nullptr) > 1700000000; }

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Connecting to \"%s\"", WIFI_SSID);
  WiFi.disconnect();
  delay(100);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {   // up to 20 s
    delay(500);
    Serial.print(".");
  }
  wl_status_t st = WiFi.status();
  if (st == WL_CONNECTED) {
    Serial.printf(" connected! (signal %d dBm)\n", WiFi.RSSI());
  } else if (st == WL_NO_SSID_AVAIL) {
    Serial.println(" failed: network name not found. Check WIFI_SSID spelling and capitals, "
                   "and that the network is 2.4 GHz.");
  } else {
    Serial.printf(" failed (status %d): usually a wrong password. Will retry in a minute.\n", st);
  }
}

void waitForTime() {
  if (timeReady() || WiFi.status() != WL_CONNECTED) return;
  Serial.print("Getting the time");
  for (int i = 0; i < 20 && !timeReady(); i++) { delay(500); Serial.print("."); }
  Serial.println(timeReady() ? " done." : " not yet, will retry.");
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  WiFi.mode(WIFI_STA);
  deviceId = readDeviceId();
  Serial.printf("\nStetho puck %s starting (reason: %s)\n", deviceId.c_str(), bootReason());

  probe.begin();
  connectWiFi();
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");   // get the real time (UTC)
  waitForTime();
  lastSend = millis() - SEND_EVERY_MS;   // send the first reading right away
}

void loop() {
  if (millis() - lastSend < SEND_EVERY_MS) return;
  lastSend = millis();
  connectWiFi();
  if (WiFi.status() != WL_CONNECTED) return;   // try again next minute
  waitForTime();
  if (!timeReady()) return;                    // need the real time to stamp readings

  probe.requestTemperatures();
  float c = probe.getTempCByIndex(0);
  String temp = (c == DEVICE_DISCONNECTED_C) ? "null" : String(c, 2);  // missing = null, never 0

  String body = "{\"device_id\":\"" + deviceId + "\",";
  if (firstUpload) body += "\"boot_reason\":\"" + String(bootReason()) + "\",";
  body += "\"readings\":[{\"ts\":" + String((unsigned long)time(nullptr)) +
          ",\"temp_c\":" + temp + "}]}";

  WiFiClientSecure client;
  client.setInsecure();   // OK for testing; check the server certificate before pilots
  HTTPClient http;
  http.begin(client, String(SERVER_URL) + "/readings");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  int code = http.POST(body);
  Serial.printf("Sent %s -> server replied %d: %s\n", body.c_str(), code, http.getString().c_str());
  http.end();
  if (code == 200) firstUpload = false;
}
