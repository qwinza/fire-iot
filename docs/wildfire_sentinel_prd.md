# Product Requirement Document (PRD) & Spesifikasi Arsitektur
**Proyek:** Wildfire Mesh & Smart Forest Sentinel (Pos Jaga Command Center)  
**Versi:** 1.1  
**Cakupan:** Firmware Master Gateway (ESP32 #2), Backend & Multi-Modal Fusion Engine (FastAPI), Computer Vision Pipeline (YOLO), dan Command Center Dashboard (React + TypeScript).

---

## 1. Ringkasan Eksekutif & Pembagian Domain

Sistem ini adalah prototipe deteksi dini kebakaran hutan berbasis **Multi-Modal Sensor-Vision Fusion**. Sistem menggabungkan telemetri lapangan secara nirkabel (**ESP-NOW**) dengan verifikasi visual kamera (**Computer Vision / YOLO**) di Pos Jaga untuk meminimalkan *false alarm*, sekaligus menyediakan kendali *manual override* jarak jauh untuk pompa pemadam dan sirine.

| Domain | Komponen & Tanggung Jawab | Status |
| :--- | :--- | :--- |
| **Field Node (Node 1)** | ESP32 #1, Baterai 3S + BMS, YL-69, DHT, Relay 1-Ch, Pompa 12V + Dioda, Buzzer, LED | Dikerjakan Rekan Tim |
| **Master Gateway (Node 2)** | ESP32 #2, Adaptor 12V 2A, Step-Down 5,3V, Kapasitor 16V, LED Indikator `D33` | Hardware Selesai |
| **Pos Jaga Server & CV** | Python `venv`, FastAPI, Dual-Ingest (Wi-Fi HTTP + Serial USB), YOLO Fire/Smoke, Fusion Engine, SQLite | Dikerjakan di Repo Ini |
| **Command Center UI** | React, TypeScript, Vite, Tailwind CSS (Live Feed, Metrik, Grafik, Kontrol, Log Insiden) | Dikerjakan di Repo Ini |

---

## 2. Isolasi Environment Proyek (Wajib `venv`)

Seluruh dependensi Python (Backend FastAPI, Computer Vision YOLO/OpenCV, Serial Bridge, dan Simulator) **wajib diisolasi** menggunakan Python Virtual Environment (`venv`) agar tidak mencemari instalasi Python global di sistem operasi (macOS maupun Windows).

### 2.1 Standar Penempatan & Versi
* **Versi Python:** Python 3.10 atau 3.11 (disarankan untuk kompatibilitas penuh PyTorch, Ultralytics, dan OpenCV).
* **Lokasi Virtual Environment:** `.venv/` di direktori root proyek (`wildfire-sentinel/.venv/`) atau khusus di `backend/.venv/`. Dalam proyek ini, gunakan **satu `.venv` terpusat di root proyek** (`wildfire-sentinel/.venv/`) agar `backend/`, `vision/`, dan `scripts/` memakai interpreter dan paket yang konsisten.
* **Aturan Git:** Folder `.venv/` wajib masuk ke dalam `.gitignore` dan **tidak boleh di-commit**.
* **Aturan Eksekusi Agent:** Semua perintah instalasi (`pip install`) dan eksekusi skrip Python (`uvicorn`, `pytest`, `python`) wajib menggunakan executable dari dalam `.venv` (atau setelah mengaktifkan `.venv`).

### 2.2 Perintah Setup `venv`

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

### 2.3 Isolasi Frontend (Node.js)
* Seluruh dependensi frontend terisolasi secara otomatis di dalam `frontend/node_modules/` dengan lockfile (`package-lock.json` atau `pnpm-lock.yaml`).

---

## 3. Arsitektur Sistem & Alur Data

```text
[NODE 1: LAPANGAN]                         [NODE 2: MASTER GATEWAY]
ESP32 #1 + Sensor + Pompa <---(ESP-NOW)---> ESP32 #2 + LED D33
                                                  |
                       +--------------------------+--------------------------+
                       | Jalur Utama: Wi-Fi HTTP POST (Adaptor 12V 2A)       |
                       | Jalur Cadangan: Serial USB JSON (115200 baud)       |
                       v                                                     v
+-------------------------------------------------------------------------------------+
|                    POS JAGA BACKEND (PYTHON .venv / FASTAPI)                        |
|                                                                                     |
|  [Ingest Service] ---> [State & Fusion Engine] <--- [Vision Worker: YOLO + Webcam]  |
|         |                    |         |                         |                  |
|         | (Downlink CMD)     |         v                         v                  |
|         +---> Queue <--------+   [SQLite DB]            [Auto-Snapshot .jpg]        |
|                              |                                   |                  |
|                              v                                   v                  |
|                     [WebSocket /ws]                     [MJPEG /video_feed]         |
+------------------------------+-----------------------------------+------------------+
                               |                                   |
                               v                                   v
+-------------------------------------------------------------------------------------+
|                 COMMAND CENTER DASHBOARD (REACT + TYPESCRIPT + VITE)                |
|   - Live Video + Bounding Box Overlay      - Telemetry Cards & Historical Charts    |
|   - 4-Level Fusion Alert Banner            - Manual Override Controls + ACK Status  |
|   - Node Heartbeat / Offline Monitor       - Incident History & Evidence Snapshots  |
+-------------------------------------------------------------------------------------+
```

### 3.1 Mekanisme Dual-Ingest & Downlink
1. **Dual-Ingest Telemetry:** Backend menerima paket telemetri melalui `POST /api/telemetry` (jalur utama Wi-Fi HTTP) dan mendukung *fallback* `SerialBridge` (`pyserial` via USB 115200 baud) yang dapat diaktifkan lewat konfigurasi `.env`. Keduanya bermuara ke satu fungsi inti `process_telemetry()`.
2. **Piggyback Downlink (HTTP):** Setiap kali Master Gateway mengirim `POST /api/telemetry` (setiap 2 detik), backend memeriksa antrean perintah dari Dashboard dan mengembalikan perintah terbaru langsung pada *HTTP Response Body* (contoh: `{"status": "ok", "pending_cmd": {"cmd": 1, "temp_thresh": 0.0}}`). Gateway langsung meneruskannya via ESP-NOW ke Node 1.
3. **Serial Downlink (Fallback):** Jika mode Serial aktif, backend mengirim 1 karakter perintah (`0`, `1`, `2`, atau `3`) langsung ke port Serial ESP32 Gateway.

---

## 4. Kontrak Data & Spesifikasi API

### 4.1 Kontrak Paket ESP-NOW (Wajib Identik antara Node 1 & Gateway)

```cpp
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
```

### 4.2 REST API Endpoints (FastAPI)

| Method | Endpoint | Fungsi | Request / Response Ringkas |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/telemetry` | Menerima data JSON dari Gateway atau Simulator | **Req:** JSON `TelemetryPacket`<br>**Res:** `{"status": "ok", "pending_cmd": {"cmd": 0, "temp_thresh": 0.0}}` |
| `POST` | `/api/command` | Menambahkan perintah override dari Dashboard ke antrean | **Req:** `{"target_id": 1, "cmd": 1, "temp_thresh": 0.0}`<br>**Res:** `{"queued": true, "command_id": 12}` |
| `GET` | `/api/state` | Mengambil *snapshot* status sistem terkini saat awal muat | Objek status *fusion*, telemetri terakhir, koneksi Node 1, status CV |
| `GET` | `/api/history` | Mengambil riwayat telemetri untuk grafik (`?limit=120`) | Array record dari tabel `telemetry_logs` |
| `GET` | `/api/incidents` | Mengambil log insiden beserta URL foto bukti | Array record dari tabel `incidents` + `/snapshots/<file>.jpg` |
| `POST` | `/api/snapshot` | Mengambil tangkapan layar kamera secara manual oleh operator | `{"saved": true, "snapshot_url": "/snapshots/MANUAL_...jpg"}` |
| `GET` | `/video_feed` | *Live stream* MJPEG kamera dengan anotasi bounding box | `multipart/x-mixed-replace; boundary=frame` |
| `GET` | `/api/health` | Status kesehatan sistem (kamera, model YOLO, serial, uptime) | `{"camera_ok": true, "model_loaded": true, "ingest_mode": "HTTP"}` |

### 4.3 WebSocket Payload (`/ws`)
Backend menyiarkan (*broadcast*) JSON berikut saat ada paket telemetri baru, perubahan status *fusion*, atau pembaruan deteksi CV (dibatasi maksimal 2-5 Hz agar UI responsif):

```json
{
  "timestamp": "2026-12-04T00:15:30+07:00",
  "system_status": "CRITICAL_FIRE",
  "ingest_mode": "HTTP",
  "node": {
    "node_id": 1,
    "online": true,
    "last_seen_sec": 1.2,
    "packet_id": 418,
    "temp_c": 44.5,
    "humidity": 28.0,
    "soil_raw": 3420,
    "soil_pct": 12,
    "bat_volt": 11.42,
    "bat_pct": 68,
    "fire_alert": true,
    "pump_on": true
  },
  "vision": {
    "camera_active": true,
    "fps": 24.5,
    "cv_alert": true,
    "fire_detected": true,
    "smoke_detected": true,
    "max_confidence": 0.84,
    "streak_sec": 2.4
  },
  "control": {
    "mode": "AUTO",
    "auto_suppress": false,
    "pending_cmd": null,
    "last_cmd_status": "CONFIRMED"
  }
}
```

---

## 5. Spesifikasi Computer Vision & Multi-Modal Fusion Engine

### 5.1 Computer Vision Pipeline (`vision_worker.py`)
* **Model Utama:** YOLO11n atau YOLOv8n (`.pt` atau `.onnx`) yang dilatih pada dataset api & asap (seperti dataset **D-Fire** dengan kelas `fire` dan `smoke`).
* **Fallback Pengembangan:** Jika file weights custom `.pt` belum tersedia saat tahap awal pengujian, `vision_worker.py` harus mendukung mode *mock/fallback* berbasis warna/gerak ringan atau *graceful degradation* (kamera tetap jalan tanpa crash sambil menampilkan status `MODEL_NOT_LOADED`).
* **Temporal Persistence Filter (Anti-False Positive):**
  * Deteksi dianggap valid pada satu frame jika `confidence >= 0.55` dan rasio area *bounding box* minimal `0.5%` dari total luas frame.
  * `cv_alert` baru aktif (`true`) jika deteksi valid muncul konsisten pada minimal $70\%$ frame dalam jendela waktu $1{,}5$ detik terakhir.
  * **Hysteresis / Cooldown:** Setelah aktif, `cv_alert` baru kembali `false` jika tidak ada deteksi valid selama $5{,}0$ detik berturut-turut agar alarm tidak berkedip.
* **Auto-Snapshot:** Setiap transisi menuju status `VISUAL_ALERT` atau `CRITICAL_FIRE` otomatis menyimpan frame ber-bounding box ke `backend/storage/snapshots/INC_<YYYYMMDD_HHMMSS>.jpg` (dengan cooldown 30 detik antar snapshot).

### 5.2 Multi-Modal State Machine & Heartbeat

| Status Sistem | `node.fire_alert` | `vision.cv_alert` | Deskripsi & Aksi Sistem |
| :--- | :--- | :--- | :--- |
| `NORMAL` | `false` | `false` | Kondisi aman, monitoring rutin berjalan. |
| `PRE_FIRE_WARNING` | `true` | `false` | Anomali suhu tinggi / tanah kering di Node 1, belum terkonfirmasi visual. |
| `VISUAL_ALERT` | `false` | `true` | Kamera mendeteksi api/asap sebelum sensor lokal melewati ambang; simpan snapshot. |
| `CRITICAL_FIRE` | `true` | `true` | Konfirmasi ganda (sensor + visual); simpan snapshot, bunyikan alarm UI, kirim `cmd=1` otomatis jika `auto_suppress` aktif. |

* **Node Offline Monitor:** Jika selisih waktu dari paket terakhir Node 1 melebihi $10$ detik (`last_seen_sec > 10`), `node.online` berubah menjadi `false` dan dashboard menampilkan peringatan koneksi terputus tanpa mematikan monitoring kamera.

---

## 6. Skema Database (SQLite)

File database disimpan di `backend/storage/sentinel.db` dan diinisialisasi otomatis saat startup FastAPI.

1. **Tabel `telemetry_logs`**
   * `id` (INTEGER PK AUTOINCREMENT)
   * `timestamp` (DATETIME)
   * `node_id` (INTEGER)
   * `packet_id` (INTEGER)
   * `temp_c` (FLOAT)
   * `humidity` (FLOAT)
   * `soil_raw` (INTEGER)
   * `soil_pct` (INTEGER)
   * `bat_volt` (FLOAT)
   * `fire_alert` (BOOLEAN)
   * `pump_on` (BOOLEAN)
   * `cv_alert` (BOOLEAN)
   * `cv_confidence` (FLOAT)
   * `fusion_status` (TEXT)
2. **Tabel `incidents`**
   * `id` (INTEGER PK AUTOINCREMENT)
   * `started_at` (DATETIME)
   * `resolved_at` (DATETIME, NULLABLE)
   * `severity` (TEXT: `PRE_FIRE_WARNING` | `VISUAL_ALERT` | `CRITICAL_FIRE`)
   * `trigger_source` (TEXT: `SENSOR` | `VISION` | `FUSION`)
   * `peak_temp_c` (FLOAT)
   * `max_confidence` (FLOAT)
   * `snapshot_path` (TEXT, NULLABLE)
   * `notes` (TEXT, NULLABLE)
3. **Tabel `command_logs`**
   * `id` (INTEGER PK AUTOINCREMENT)
   * `created_at` (DATETIME)
   * `dispatched_at` (DATETIME, NULLABLE)
   * `target_id` (INTEGER)
   * `cmd_code` (INTEGER)
   * `cmd_label` (TEXT)
   * `source` (TEXT: `OPERATOR` | `AUTO_FUSION`)
   * `status` (TEXT: `QUEUED` | `SENT` | `CONFIRMED`)

---

## 7. Spesifikasi UI/UX Command Center Dashboard

* **Tech Stack:** React 18+, TypeScript, Vite, Tailwind CSS, Lucide React, Recharts.
* **Standar Desain Visual (Light Engineering Workstation / Anti-Slop):**
  * Menggunakan estetika *Light Engineering Workstation* yang bersih dan presisi: *page canvas* `#F5F6F8`, permukaan panel/kartu `#FFFFFF`, garis batas tegas `1px solid #E2E6EC`, pemisah hairline `#EDF0F4`, dan radius tajam (`rounded-md`, maks `6px`) tanpa *drop shadow* berat (maksimal `0 1px 2px rgba(15,23,42,0.04)`).
  * Tipografi menggunakan `IBM Plex Sans` untuk UI dan `IBM Plex Mono` dengan `tabular-nums` untuk seluruh angka sensor, tegangan, FPS, packet ID, dan timestamp agar layout stabil.
  * **Dilarang** memakai gradasi warna, efek glow, blur berlebihan, emoji di label/header, tagline pemasaran, atau animasi memantul/pulse berlebihan (animasi halus hanya diperbolehkan pada status `CRITICAL_FIRE`).
  * Warna semantik berkontras tinggi (WCAG AA): Normal/Online (`#15803D` pada `#F0FDF4`, border `#BBF7D0`), Pre-Fire Warning (`#B45309` pada `#FFFBEB`, border `#FDE68A`), Visual Alert/Critical Fire (`#B91C1C` pada `#FEF2F2`, border `#FECACA`), Primer/Aktif (`#0F172A` teks `#FFFFFF`), Override Pompa ON (`#B91C1C` solid), dan Sekunder (`#FFFFFF` border `#CBD5E1`).
* **Komposisi Layar (Desktop-First Command Grid):**
  1. **Top Operational Header:** Top bar putih (`#FFFFFF`, `56px`) dengan judul "Wildfire Sentinel — Pos Jaga", pill status Fusion global, indikator Node 1 (`ONLINE` / `OFFLINE` + `last_seen_sec`), jalur ingest (`HTTP` / `SERIAL`), status WebSocket, dan jam monospace.
  2. **Kolom Kiri (60%):**
     * **Live Camera Feed:** Stream MJPEG 16:9 dengan viewport gelap (`#111827`) untuk kontras video, strip bar metadata deteksi rapi di bawah viewport (`CV Alert`, `Confidence`, `Streak`), serta tombol sekunder `Reload` & `Snapshot`.
     * **Telemetry Trend Chart:** Grafik garis ganda latar putih bersih (grid `#EDF0F4`, Suhu `#DC2626` dan Kelembapan Tanah `#0284C7` 1.75px tanpa fill area) dengan pemilih jendela data (50 / 120 / 300 titik).
  3. **Kolom Kanan (40%):**
     * **4 Metric Tiles:** Grid 2x2 seragam untuk Suhu Udara, Kelembapan Udara, Kelembapan Tanah (`soil_pct` & `soil_raw`), dan Baterai 3S (`bat_volt` + bar flat `6px` yang berubah warna saat `< 10.2V`).
     * **Override Controls:** Panel kontrol instrumen dengan 4 tombol aksi (`AUTO MODE`, `FORCE PUMP ON`, `FORCE PUMP OFF`, `TEST SIREN`), toggle `Auto-Suppress`, dan status siklus perintah satu baris (`IDLE / QUEUED / SENT / CONFIRMED`).
     * **Incident Log & Evidence:** Daftar insiden kronologis dengan pemisah `#EDF0F4`, thumbnail snapshot berbingkai, dan modal `<dialog>` terang (`#FFFFFF`, backdrop `rgba(15,23,42,0.45)`).

---

## 8. Struktur Folder Monorepo

```text
wildfire-sentinel/
├── .venv/                           # Python Virtual Environment (WAJIB di .gitignore)
├── .gitignore
├── README.md
├── docs/
│   ├── PRD.md                       # Dokumen spesifikasi utama
│   ├── AGENT_PROMPT.md              # Prompt eksekusi bertahap untuk AI coding agent
│   └── api-contract.md              # Ringkasan struct ESP-NOW untuk rekan Node 1
│
├── firmware/
│   └── gateway_esp32/
│       └── gateway_esp32.ino        # Firmware ESP32 #2 (ESP-NOW + HTTP POST + Downlink)
│
├── vision/
│   ├── weights/
│   │   └── .gitkeep                 # Tempat file fire_smoke_yolo11n.pt
│   └── test_webcam.py               # Skrip uji mandiri webcam & inferensi YOLO
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                  # Entry point FastAPI, CORS, lifespan workers
│   │   ├── config.py                # Konfigurasi via pydantic-settings (.env)
│   │   ├── database.py              # Engine & session SQLite
│   │   ├── models.py                # Model ORM SQLite
│   │   ├── schemas.py               # Pydantic request/response & WS schemas
│   │   ├── routers/
│   │   │   ├── telemetry.py         # POST /api/telemetry, GET /api/history, GET /api/state
│   │   │   ├── control.py           # POST /api/command
│   │   │   ├── incidents.py         # GET /api/incidents, POST /api/snapshot
│   │   │   └── stream.py            # GET /video_feed, WS /ws, GET /api/health
│   │   └── services/
│   │       ├── fusion_engine.py     # State machine 4-level, heartbeat, command queue
│   │       ├── vision_worker.py     # Thread webcam, YOLO, temporal filter, snapshot
│   │       ├── serial_bridge.py     # Fallback listener Serial USB (pyserial)
│   │       └── ws_manager.py        # WebSocket connection & broadcast manager
│   ├── storage/
│   │   └── snapshots/               # Bukti foto insiden (.jpg)
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── StatusHeader.tsx
│   │   │   ├── LiveCameraCard.tsx
│   │   │   ├── MetricGrid.tsx
│   │   │   ├── TelemetryChart.tsx
│   │   │   ├── OverridePanel.tsx
│   │   │   └── IncidentList.tsx
│   │   ├── hooks/
│   │   │   └── useSentinelSocket.ts
│   │   ├── types/
│   │   │   └── sentinel.ts
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts
│
└── scripts/
    └── simulate_node1.py            # Simulator interaktif Node 1 untuk uji tanpa hardware
```

---

## 9. Roadmap Implementasi per Fase (Isolated Phases)

Setiap fase **harus diselesaikan dan diverifikasi** sebelum lanjut ke fase berikutnya.

### Fase 1: Scaffold Proyek, Isolasi `venv`, Backend Core & Simulator
* **Deliverables:**
  * Struktur folder monorepo + `.gitignore` (mengecualikan `.venv/`, `node_modules/`, `*.db`, `*.pt`, `snapshots/*.jpg`).
  * Inisialisasi Python `.venv` dan `backend/requirements.txt`.
  * FastAPI Core (`config.py`, `database.py`, `models.py`, `schemas.py`, `fusion_engine.py`, `ws_manager.py`, routers REST + `/ws`).
  * Skrip `scripts/simulate_node1.py` dengan mode interaktif (1=Normal, 2=Pre-Fire/Kering, 3=Kebakaran, 4=Baterai Lemah) yang mengirim `POST /api/telemetry` tiap 2 detik dan mencetak `pending_cmd` yang diterima dari server.
* **Kriteria Selesai:** Server berjalan dari dalam `.venv`, simulator mengirim paket tiap 2 detik, data tercatat di SQLite, WebSocket mem-broadcast state, dan `POST /api/command` sukses terkirim balik di response `POST /api/telemetry`.

### Fase 2: Computer Vision Pipeline & Fusion Integration
* **Deliverables:**
  * `vision/test_webcam.py` untuk menguji indeks webcam USB (indeks `0` vs `1`) dan kecepatan inferensi.
  * `backend/app/services/vision_worker.py` dengan dukungan model YOLO (`.pt`/`.onnx`), *Temporal Persistence Filter* ($1{,}5\text{ detik}$ streak, $5{,}0\text{ detik}$ cooldown), auto-snapshot ke `backend/storage/snapshots/`, serta *graceful fallback* jika webcam/weights belum tersedia.
  * Endpoint `GET /video_feed` (MJPEG) dan `POST /api/snapshot` terintegrasi penuh dengan `fusion_engine.py`.
* **Kriteria Selesai:** `/video_feed` menampilkan live stream kamera stabil di browser, status `cv_alert` memicu transisi ke `VISUAL_ALERT` atau `CRITICAL_FIRE` sesuai aturan temporal, dan foto bukti tersimpan di database `incidents`.

### Fase 3: Command Center Dashboard (React + TypeScript)
* **Deliverables:**
  * Inisialisasi proyek Vite React + TypeScript + Tailwind CSS di `frontend/`.
  * Implementasi seluruh komponen (`StatusHeader`, `LiveCameraCard`, `MetricGrid`, `TelemetryChart`, `OverridePanel`, `IncidentList` + modal preview foto) dan hook `useSentinelSocket.ts` dengan *auto-reconnect*.
* **Kriteria Selesai:** Dashboard menampilkan live stream, grafik real-time, kartu metrik, status koneksi Node 1, log insiden + foto bukti, serta tombol override yang langsung memengaruhi simulator Node 1 tanpa error console dan sesuai panduan visual *Light Engineering Workstation*.

### Fase 4: Firmware Master Gateway Patch & Serial Fallback
* **Deliverables:**
  * Pembaruan `firmware/gateway_esp32/gateway_esp32.ino` agar mem-parsing respons JSON `pending_cmd` dari `HTTP POST` lalu otomatis memanggil `sendDownlink()`.
  * Implementasi `backend/app/services/serial_bridge.py` (`pyserial`) sebagai jalur cadangan jika Wi-Fi lokasi bermasalah.
* **Kriteria Selesai:** ESP32 #2 yang ditenagai Step-Down 5,3V (Adaptor 12V) berhasil mengirim data ke FastAPI via Wi-Fi dan mengeksekusi perintah downlink dari tombol Dashboard (atau lewat fallback Serial USB).

### Fase 5: Uji Integrasi End-to-End (Node 1 + Gateway + Pos Jaga)
* **Deliverables:**
  * Dokumen ringkas `docs/api-contract.md` untuk sinkronisasi dengan rekan pengembang Node 1.
  * Pengujian 4 skenario penuh (`NORMAL`, `PRE_FIRE_WARNING`, `VISUAL_ALERT`, `CRITICAL_FIRE`) beserta uji *Manual Override* pompa dan uji *Node Offline*.
* **Kriteria Selesai:** Seluruh alur sensor lapangan -> ESP-NOW -> Gateway -> FastAPI -> Dashboard -> Override Pompa berjalan stabil tanpa crash.