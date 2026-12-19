// Stetho test 1: is the ESP32 alive, and can it see Wi-Fi?
// No wiring needed. Open Serial Monitor at 115200 baud.

#include <WiFi.h>
#include <esp_mac.h>

void setup() {
  Serial.begin(115200);
  delay(3000);  // give Serial Monitor time to connect
  Serial.println();
  Serial.println("Stetho puck: ESP32 is alive!");

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  delay(100);

  // This is the puck's device ID. Write it down: you'll register it on the server.
  Serial.print("Device ID (MAC address): ");
  uint8_t m[6];
  esp_read_mac(m, ESP_MAC_WIFI_STA);
  Serial.printf("%02X:%02X:%02X:%02X:%02X:%02X\n", m[0], m[1], m[2], m[3], m[4], m[5]);
}

void loop() {
  // Repeated every scan, so you can't miss it
  Serial.println("\n=== Stetho puck is alive ===");
  Serial.print("Device ID (MAC address): ");
  uint8_t m[6];
  esp_read_mac(m, ESP_MAC_WIFI_STA);
  Serial.printf("%02X:%02X:%02X:%02X:%02X:%02X\n", m[0], m[1], m[2], m[3], m[4], m[5]);

  Serial.println("Scanning for Wi-Fi networks (2.4 GHz only)...");
  int n = WiFi.scanNetworks();
  Serial.printf("Found %d networks:\n", n);
  for (int i = 0; i < n; i++) {
    Serial.printf("  %-32s signal %4d dBm\n", WiFi.SSID(i).c_str(), WiFi.RSSI(i));
  }
  WiFi.scanDelete();
  delay(10000);  // scan again in 10 seconds
}
