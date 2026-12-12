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

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Connecting to %s", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  for (int i = 0; i < 30 && WiFi.status() != WL_CONNECTED; i++) {
    delay(500);
    Serial.print(".");
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? " connected!" : " failed, will retry.");
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  WiFi.mode(WIFI_STA);
  deviceId = WiFi.macAddress();
  Serial.printf("\nStetho puck %s starting (reason: %s)\n", deviceId.c_str(), bootReason());

  probe.begin();
  connectWiFi();
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");   // get the real time (UTC)
  Serial.print("Getting the time");
  while (time(nullptr) < 1700000000) { delay(500); Serial.print("."); }
  Serial.println(" done.");
  lastSend = millis() - SEND_EVERY_MS;   // send the first reading right away
}

void loop() {
  if (millis() - lastSend < SEND_EVERY_MS) return;
  lastSend = millis();
  connectWiFi();
  if (WiFi.status() != WL_CONNECTED) return;   // try again next minute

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
