# Kontrak Data & Checklist Integrasi Node 1 <-> Master Gateway

Dokumen ringkas ini digunakan untuk sinkronisasi antara pengembang **Node 1 (ESP32 #1)** dan **Master Gateway (ESP32 #2)** serta **Backend Pos Jaga**.

---

## 1. Kontrak Struct ESP-NOW (Wajib 100% Identik)

Gunakan `__attribute__((packed))` pada kedua ESP32 agar ukuran dan alignment byte identik (hindari padding compiler).

```cpp
typedef struct __attribute__((packed)) {
  uint8_t  node_id;      // ID node (default: 1)
  uint32_t packet_id;    // Counter inkremental (1, 2, 3, ...) untuk deteksi packet loss
  float    temp_c;       // Suhu udara (Celsius) dari DHT
  float    humidity;     // Kelembapan udara (%) dari DHT
  int      soil_raw;     // Nilai mentah ADC YL-69 (0 - 4095)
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
```

---

## 2. Daftar Kode Perintah Downlink (`cmd`)

| Kode | Konstanta | Aksi Wajib di Node 1 (ESP32 #1) |
| :--- | :--- | :--- |
| `0` | `AUTO` | Kembalikan kontrol pompa ke mode otomatis berdasarkan ambang sensor lokal (`fire_alert`). |
| `1` | `FORCE_PUMP_ON` | Paksa relay pompa 12V **ON** (override manual dari Pos Jaga / Auto-Suppress). |
| `2` | `FORCE_PUMP_OFF` | Paksa relay pompa 12V **OFF** (override manual dari Pos Jaga). |
| `3` | `TEST_SIREN` | Aktifkan buzzer/sirine uji coba sesaat pada Node 1 tanpa mengubah mode pompa. |

* Jika `temp_thresh > 0.0`, perbarui batas suhu kritis lokal Node 1 sesuai nilai tersebut.

---

## 3. Checklist Sinkronisasi Node 1 & Master Gateway

1. **Verifikasi Ukuran Struct:** Pastikan nilai `sizeof(TelemetryPacket)` dan `sizeof(CommandPacket)` yang tercetak di Serial Monitor Node 1 sama persis dengan Master Gateway (`ESP32 #2`).
2. **MAC Address & Wi-Fi Channel:**
   * Nyalakan Master Gateway (`gateway_esp32.ino`) dan catat output Serial:
     * `GATEWAY_MAC=XX:XX:XX:XX:XX:XX`
     * `WIFI_CHANNEL=N`
   * Daftarkan `GATEWAY_MAC` sebagai peer ESP-NOW di firmware Node 1 dengan channel `N` (saat `USE_HTTP = true`, ESP-NOW berjalan di channel router Wi-Fi yang aktif).
   * Isi `NODE1_MAC` di `gateway_esp32.ino` (atau gunakan broadcast `FF:FF:FF:FF:FF:FF` saat uji awal).
3. **Interval Pengiriman:** Node 1 mengirim `TelemetryPacket` setiap **2 detik** (`node.online` di Pos Jaga dianggap `OFFLINE` jika > `10` detik tanpa paket).
4. **Konfirmasi Eksekusi (`CONFIRMED`):** Node 1 langsung memperbarui field `pump_on` pada `TelemetryPacket` berikutnya setelah mengeksekusi `cmd=1` / `cmd=2` agar status perintah di Dashboard bertransisi `QUEUED -> SENT -> CONFIRMED`.
5. **Fallback USB Serial:** Jika Wi-Fi bermasalah, set `#define USE_HTTP false` pada `gateway_esp32.ino` dan `ENABLE_SERIAL_BRIDGE=true` + `SERIAL_PORT=...` pada `backend/.env`.

