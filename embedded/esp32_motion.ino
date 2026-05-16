#include <WiFi.h>
#include <HTTPClient.h>

const char* ssid = "YOUR_WIFI";
const char* password = "YOUR_PASSWORD";

const char* server = "http://YOUR_LAPTOP_IP:8000/motion"; // Changed to 8000 for FastAPI

int pirPin = 27;

void setup() {
  Serial.begin(115200);

  pinMode(pirPin, INPUT);

  WiFi.begin(ssid, password);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
  }
}

void loop() {
  if (digitalRead(pirPin) == HIGH) {
    HTTPClient http;
    http.begin(server);
    http.addHeader("Content-Type", "application/json");

    // Gather operational & analytics telemetry
    int rssi = WiFi.RSSI();
    int duration_ms = 500; // Time the PIR pin was HIGH (simulated)
    String location = "front_door";
    
    // Simulated Analytics data
    int light_level = 450; // e.g., Analog read from LDR
    float temp_c = 22.5;   // e.g., Read from DHT22
    int trigger_count = 3; // How many times PIR triggered in a window
    int quiet_time_ms = 120000; // Time since last motion event ended (2 mins)

    // Build JSON payload
    String payload = "{";
    payload += "\"location\": \"" + location + "\", ";
    payload += "\"duration_ms\": " + String(duration_ms) + ", ";
    payload += "\"rssi\": " + String(rssi) + ", ";
    payload += "\"light_level\": " + String(light_level) + ", ";
    payload += "\"temperature_c\": " + String(temp_c) + ", ";
    payload += "\"trigger_count\": " + String(trigger_count) + ", ";
    payload += "\"quiet_time_ms\": " + String(quiet_time_ms);
    payload += "}";

    int code = http.POST(payload);
    Serial.println("Motion Sent. HTTP Code: " + String(code));
    
    http.end();

    // Prevent rapid re-triggering
    delay(5000);
  }
}
