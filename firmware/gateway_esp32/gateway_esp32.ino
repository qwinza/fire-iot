/*
 * Wildfire Mesh & Smart Forest Sentinel - Master Gateway (ESP32 #2)
 * Hardware: ESP32 #2 + LED Indikator D33 (GPIO 33), Adaptor 12V 2A -> Step-Down 5.3V
 *
 * Fitur:
 * - Menerima TelemetryPacket dari Node 1 via ESP-NOW
 * - Jalur Utama (USE_HTTP = true): HTTP POST JSON ke FastAPI /api/telemetry
 *   + otomatis parsing response JSON `pending_cmd` dan meneruskannya via sendDownlink()
 * - Jalur Cadangan (USE_HTTP = false atau Wi-Fi gagal): cetak JSON ke Serial 115200 baud
 *   + baca karakter '0'/'1'/'2'/'3' dari Serial Monitor / SerialBridge untuk sendDownlink()
 * - Tes boot LED D33 selama 1.5 detik & cetak GATEWAY_MAC + WIFI_CHANNEL
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <cstring>
#include <cstdlib>

// ==================== KONFIGURASI PENGGUNA ====================
#define USE_HTTP true

const char* WIFI_SSID  = "NAMA_WIFI_POS_JAGA";
const char* WIFI_PASS  = "PASSWORD_WIFI_POS_JAGA";
const char* SERVER_URL = "http://192.168.1.100:8000/api/telemetry";

// Ganti dengan MAC Address Node 1 (ESP32 #1) jika ingin unicast,
// atau biarkan broadcast {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF} saat uji awal.
uint8_t NODE1_MAC[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

constexpr int LED_PIN = 33;
constexpr unsigned long SERIAL_BAUD = 115200;
constexpr unsigned long WIFI_RECONNECT_INTERVAL_MS = 10000;

// ==================== KONTRAK STRUCT ESP-NOW ====================
// WAJIB IDENTIK antara Node 1 (ESP32 #1) dan Master Gateway (ESP32 #2)
typedef struct __attribute__((packed)) {
  uint8_t  node_id;      // ID node (default: 1)
  uint32_t packet_id;    // Counter inkremental untuk deteksi packet loss
  float    temp_c;       // Suhu udara (Celsius) dari DHT
  float    humidity;     // Kelembapan udara (%) dari DHT
  int      soil_raw;     // Nilai mentah ADC YL-69 (0-4095)
  int      soil_pct;     // Persentase kelembapan tanah (0=kering, 100=basah)
  float    bat_volt;     // Tegangan baterai 3S (Volt, rentang ~9.0V - 12.6V)
  bool     fire_alert;   // Trigger ambang kritis lokal dari Node 1
  bool     pump_on;      // Status aktual relay pompa di Node 1
} TelemetryPacket;

typedef struct __attribute__((packed)) {
  uint8_t target_id;     // Target node (1)
  uint8_t cmd;           // 0=AUTO, 1=FORCE_PUMP_ON, 2=FORCE_PUMP_OFF, 3=TEST_SIREN
  float   temp_thresh;   // Ambang suhu baru (0.0 jika tidak diubah)
} CommandPacket;

// ==================== STATE GLOBAL ====================
portMUX_TYPE rxMux = portMUX_INITIALIZER_UNLOCKED;
TelemetryPacket latestPacket;
volatile bool hasNewTelemetry = false;
unsigned long lastWifiAttemptMs = 0;

// ==================== HELPER PARSING JSON RINGAN ====================
bool parsePendingCmd(const String& jsonBody, uint8_t& outCmd, float& outThresh) {
  int keyIdx = jsonBody.indexOf("\"pending_cmd\"");
  if (keyIdx < 0) return false;

  int colonIdx = jsonBody.indexOf(':', keyIdx);
  if (colonIdx < 0) return false;

  int pos = colonIdx + 1;
  while (pos < (int)jsonBody.length() &&
         (jsonBody[pos] == ' ' || jsonBody[pos] == '\t' ||
          jsonBody[pos] == '\r' || jsonBody[pos] == '\n')) {
    pos++;
  }

  // Jika pending_cmd: null, tidak ada perintah yang harus diteruskan
  if (pos >= (int)jsonBody.length() || jsonBody.startsWith("null", pos)) {
    return false;
  }

  if (jsonBody[pos] != '{') return false;
  int objEnd = jsonBody.indexOf('}', pos);
  if (objEnd < 0) return false;

  String cmdObj = jsonBody.substring(pos, objEnd + 1);
  int cmdKeyIdx = cmdObj.indexOf("\"cmd\"");
  if (cmdKeyIdx < 0) return false;

  int cmdColon = cmdObj.indexOf(':', cmdKeyIdx);
  if (cmdColon < 0) return false;

  int cmdValStart = cmdColon + 1;
  while (cmdValStart < (int)cmdObj.length() &&
         (cmdObj[cmdValStart] == ' ' || cmdObj[cmdValStart] == '\t')) {
    cmdValStart++;
  }
  if (cmdValStart >= (int)cmdObj.length() || !isDigit(cmdObj[cmdValStart])) {
    return false;
  }

  int parsedCmd = cmdObj.substring(cmdValStart).toInt();
  if (parsedCmd < 0 || parsedCmd > 3) return false;
  outCmd = static_cast<uint8_t>(parsedCmd);

  outThresh = 0.0f;
  int threshKeyIdx = cmdObj.indexOf("\"temp_thresh\"");
  if (threshKeyIdx >= 0) {
    int threshColon = cmdObj.indexOf(':', threshKeyIdx);
    if (threshColon >= 0) {
      int tStart = threshColon + 1;
      while (tStart < (int)cmdObj.length() &&
             (cmdObj[tStart] == ' ' || cmdObj[tStart] == '\t')) {
        tStart++;
      }
      outThresh = cmdObj.substring(tStart).toFloat();
    }
  }

  return true;
}

// ==================== DOWNLINK ESP-NOW ====================
void blinkLed(int durationMs = 80) {
  digitalWrite(LED_PIN, HIGH);
  delay(durationMs);
  digitalWrite(LED_PIN, LOW);
}

bool sendDownlink(uint8_t cmd, float temp_thresh = 0.0f) {
  CommandPacket pkt;
  pkt.target_id = 1;
  pkt.cmd = cmd;
  pkt.temp_thresh = temp_thresh;

  esp_err_t result = esp_now_send(NODE1_MAC, reinterpret_cast<const uint8_t*>(&pkt), sizeof(pkt));
  if (result == ESP_OK) {
    Serial.printf("[DOWNLINK] ESP-NOW sent -> target=%u cmd=%u temp_thresh=%.2f\n",
                  pkt.target_id, pkt.cmd, pkt.temp_thresh);
    blinkLed(60);
    return true;
  }

  Serial.printf("[DOWNLINK ERROR] esp_now_send failed (err=%d)\n", static_cast<int>(result));
  return false;
}

// ==================== CALLBACK ESP-NOW ====================
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
void onEspNowRecv(const esp_now_recv_info_t* recvInfo, const uint8_t* incomingData, int len) {
  (void)recvInfo;
#else
void onEspNowRecv(const uint8_t* macAddr, const uint8_t* incomingData, int len) {
  (void)macAddr;
#endif
  if (len != static_cast<int>(sizeof(TelemetryPacket))) {
    return;
  }
  portENTER_CRITICAL_ISR(&rxMux);
  memcpy(&latestPacket, incomingData, sizeof(TelemetryPacket));
  hasNewTelemetry = true;
  portEXIT_CRITICAL_ISR(&rxMux);
}

void onEspNowSent(const uint8_t* macAddr, esp_now_send_status_t status) {
  (void)macAddr;
  if (status != ESP_NOW_SEND_SUCCESS) {
    Serial.println("[ESP-NOW] Downlink delivery failed (no ACK from Node 1)");
  }
}

// ==================== WIFI & SERIAL HELPERS ====================
void connectWiFiIfEnabled() {
#if USE_HTTP
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.printf("[WIFI] Connecting to %s", WIFI_SSID);

  unsigned long startMs = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - startMs) < 12000) {
    delay(250);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[WIFI] Connected | IP=%s\n", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("[WIFI WARN] Initial connection timeout; will retry in background.");
  }
#else
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
#endif

  Serial.printf("GATEWAY_MAC=%s\n", WiFi.macAddress().c_str());
  Serial.printf("WIFI_CHANNEL=%d\n", WiFi.channel());
}

void initEspNow() {
  if (esp_now_init() != ESP_OK) {
    Serial.println("[FATAL] esp_now_init failed! Restarting in 3s...");
    delay(3000);
    ESP.restart();
  }

  esp_now_register_recv_cb(onEspNowRecv);
  esp_now_register_send_cb(onEspNowSent);

  esp_now_peer_info_t peerInfo = {};
  memcpy(peerInfo.peer_addr, NODE1_MAC, 6);
  peerInfo.channel = 0;  // Ikuti channel Wi-Fi STA saat ini
  peerInfo.encrypt = false;

  if (esp_now_add_peer(&peerInfo) != ESP_OK) {
    Serial.println("[WARN] Failed to add Node 1 peer (may already exist).");
  }
}

String buildTelemetryJson(const TelemetryPacket& pkt) {
  String json = "{";
  json += "\"node_id\":" + String(pkt.node_id) + ",";
  json += "\"packet_id\":" + String(pkt.packet_id) + ",";
  json += "\"temp_c\":" + String(pkt.temp_c, 2) + ",";
  json += "\"humidity\":" + String(pkt.humidity, 2) + ",";
  json += "\"soil_raw\":" + String(pkt.soil_raw) + ",";
  json += "\"soil_pct\":" + String(pkt.soil_pct) + ",";
  json += "\"bat_volt\":" + String(pkt.bat_volt, 2) + ",";
  json += "\"fire_alert\":" + String(pkt.fire_alert ? "true" : "false") + ",";
  json += "\"pump_on\":" + String(pkt.pump_on ? "true" : "false");
  json += "}";
  return json;
}

void postTelemetryHttp(const String& jsonPayload) {
  if (WiFi.status() != WL_CONNECTED) {
    // Fallback ke Serial JSON jika Wi-Fi sedang putus
    Serial.println(jsonPayload);
    return;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(3000);

  int httpCode = http.POST(jsonPayload);
  if (httpCode > 0) {
    String responseBody = http.getString();
    Serial.printf("[HTTP %d] %s\n", httpCode, responseBody.c_str());

    if (httpCode == 200) {
      uint8_t cmd = 0;
      float tempThresh = 0.0f;
      if (parsePendingCmd(responseBody, cmd, tempThresh)) {
        sendDownlink(cmd, tempThresh);
      }
    }
  } else {
    Serial.printf("[HTTP ERR] code=%d (%s) -> fallback Serial JSON\n",
                  httpCode, http.errorToString(httpCode).c_str());
    Serial.println(jsonPayload);
  }

  http.end();
}

void handleSerialDownlink() {
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c >= '0' && c <= '3') {
      uint8_t cmd = static_cast<uint8_t>(c - '0');
      Serial.printf("[SERIAL CMD] Received '%c' -> sendDownlink(%u)\n", c, cmd);
      sendDownlink(cmd, 0.0f);
    }
  }
}

// ==================== SETUP & LOOP ====================
void setup() {
  Serial.begin(SERIAL_BAUD);
  delay(200);

  // Tes boot LED D33 selama 1.5 detik sesuai spesifikasi hardware
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH);
  delay(1500);
  digitalWrite(LED_PIN, LOW);

  Serial.println("\n=== Wildfire Sentinel Master Gateway (ESP32 #2) ===");
  Serial.printf("sizeof(TelemetryPacket)=%u | sizeof(CommandPacket)=%u\n",
                static_cast<unsigned>(sizeof(TelemetryPacket)),
                static_cast<unsigned>(sizeof(CommandPacket)));

  connectWiFiIfEnabled();
  initEspNow();

  Serial.println("[READY] Menunggu paket ESP-NOW dari Node 1...");
  Serial.println("[INFO] Kontrol manual Serial Monitor: 0=AUTO, 1=PUMP_ON, 2=PUMP_OFF, 3=TEST_SIREN");
}

void loop() {
#if USE_HTTP
  if (WiFi.status() != WL_CONNECTED) {
    unsigned long nowMs = millis();
    if (nowMs - lastWifiAttemptMs >= WIFI_RECONNECT_INTERVAL_MS) {
      lastWifiAttemptMs = nowMs;
      Serial.println("[WIFI] Attempting reconnect...");
      WiFi.reconnect();
    }
  }
#endif

  // Selalu terima perintah fallback ('0'/'1'/'2'/'3') dari Serial Monitor / SerialBridge
  handleSerialDownlink();

  if (hasNewTelemetry) {
    TelemetryPacket pkt;
    portENTER_CRITICAL(&rxMux);
    memcpy(&pkt, &latestPacket, sizeof(TelemetryPacket));
    hasNewTelemetry = false;
    portEXIT_CRITICAL(&rxMux);

    blinkLed(40);
    String jsonPayload = buildTelemetryJson(pkt);

#if USE_HTTP
    postTelemetryHttp(jsonPayload);
#else
    // Mode Serial Bridge: kirim tepat 1 baris JSON ke USB Serial
    Serial.println(jsonPayload);
#endif
  }

  delay(10);
}

