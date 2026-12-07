# Prompt Master & Panduan Eksekusi Fase untuk AI Coding Agent

Gunakan **Prompt 1 (Inisialisasi & Audit PRD)** terlebih dahulu di awal sesi agent agar agent memahami seluruh spesifikasi sebelum menulis satu baris kode pun. Setelah itu, jalankan **Prompt Fase 1 s.d. Fase 5** satu per satu secara terisolasi.

---

## Prompt 1 — Baca PRD & Konfirmasi Rencana (Jalankan Pertama Kali)

```text
Baca seluruh dokumen spesifikasi di `docs/PRD.md` dengan teliti.

Aturan kerja wajib selama pengerjaan proyek ini:
1. ISOLASI ENVIRONMENT (WAJIB `venv`):
   - Jangan pernah menginstal paket Python secara global.
   - Semua paket Python (FastAPI, Uvicorn, Ultralytics/OpenCV, SQLAlchemy, PySerial, dll.) wajib diinstal dan dijalankan menggunakan Python virtual environment `.venv/` di direktori root proyek.
   - Pastikan `.venv/` masuk ke `.gitignore`.
   - Sebelum menjalankan perintah Python/pip apa pun, verifikasi terlebih dahulu bahwa interpreter yang dipakai adalah `.venv/bin/python` (macOS/Linux) atau `.venv\Scripts\python.exe` (Windows).
2. EKSEKUSI PER FASE (ISOLATED PHASES):
   - Kerjakan HANYA satu fase yang diminta pada setiap giliran. Jangan melompat ke fase berikutnya sebelum saya memverifikasi hasil fase saat ini.
3. KONTRAK DATA KETAT:
   - Pertahankan nama field JSON dan struktur `TelemetryPacket` / `CommandPacket` persis seperti di `docs/PRD.md` karena harus cocok dengan firmware ESP32 Node 1 dan Master Gateway.
4. STANDAR UI/UX (FASE 3):
   - Bangun antarmuka *tactical industrial telemetry* yang bersih, tajam, gelap (`#0A0D12` / `#11161F`), dengan garis batas tipis 1px dan font monospace (`tabular-nums`) untuk seluruh metrik. Hindari desain generik, gradasi neon berlebihan, atau komponen hiasan yang tidak fungsional.

Tugas kamu sekarang:
- Jangan menulis kode implementasi dulu.
- Ringkas pemahaman kamu terhadap arsitektur, kontrak data, dan strategi isolasi `.venv` dari `docs/PRD.md`.
- Sebutkan langkah detail yang akan kamu lakukan untuk **Fase 1**, lalu tunggu persetujuan saya untuk mulai mengeksekusi Fase 1.
```

---

## Prompt Fase 1 — Scaffold, Isolasi `.venv`, Backend Core & Simulator Node 1

```text
Setuju. Sekarang eksekusi **Fase 1** sesuai `docs/PRD.md`:

1. Buat struktur folder proyek dan `.gitignore` yang mengecualikan `.venv/`, `node_modules/`, file `.db`, `.env`, file weights `.pt`/`.onnx`, dan file gambar snapshot.
2. Buat virtual environment `.venv` di root proyek, buat `backend/requirements.txt`, dan instal seluruh dependensi Fase 1 (FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy/aiosqlite, Requests/HTTPX) HANYA di dalam `.venv`.
3. Implementasikan Backend Core di `backend/app/`:
   - `config.py`, `database.py`, `models.py`, `schemas.py`
   - `services/fusion_engine.py` (state machine 4-level, node heartbeat 10 detik, antrean downlink command)
   - `services/ws_manager.py`
   - Routers: `telemetry.py` (`POST /api/telemetry`, `GET /api/history`, `GET /api/state`), `control.py` (`POST /api/command`), `incidents.py` (`GET /api/incidents`), dan `stream.py` (`WS /ws`, `GET /api/health`).
4. Buat skrip simulator `scripts/simulate_node1.py` dengan kontrol interaktif terminal (Normal, Pre-Fire, Critical, Low Battery) yang mengirim `POST /api/telemetry` tiap 2 detik dan menampilkan `pending_cmd` yang dikembalikan server.
5. Verifikasi langsung di terminal menggunakan `.venv`: jalankan server FastAPI, tes endpoint `POST /api/telemetry` + `POST /api/command`, dan pastikan database `backend/storage/sentinel.db` terbuat serta mencatat data tanpa error.

Jangan lanjut ke Fase 2 dulu. Laporkan hasil verifikasi dan perintah untuk menjalankan server + simulator dari `.venv`.
```

---

## Prompt Fase 2 — Computer Vision Pipeline (YOLO + Temporal Filter + MJPEG)

```text
Fase 1 sudah diverifikasi. Sekarang eksekusi **Fase 2** sesuai `docs/PRD.md`:

1. Tambahkan dependensi CV (`opencv-python`, `ultralytics`, `numpy`) ke `backend/requirements.txt` dan instal HANYA di dalam `.venv`.
2. Buat `vision/test_webcam.py` sebagai skrip uji mandiri untuk mendeteksi indeks webcam yang tersedia dan mengecek FPS kamera.
3. Implementasikan `backend/app/services/vision_worker.py`:
   - Berjalan di background thread secara non-blocking agar tidak memblokir event loop FastAPI.
   - Mendukung loading model YOLO custom dari path di `.env` (`YOLO_WEIGHTS_PATH`), serta memiliki *graceful fallback* yang aman jika file weights belum ada atau webcam belum tercolok (server tidak boleh crash).
   - Terapkan *Temporal Persistence Filter* (confidence >= 0.55, rasio area >= 0.5%, konsisten >= 70% frame dalam 1.5 detik untuk aktivasi, dan 5.0 detik tanpa deteksi untuk reset).
   - Simpan auto-snapshot `.jpg` ke `backend/storage/snapshots/` saat terjadi transisi ke `VISUAL_ALERT` atau `CRITICAL_FIRE` (cooldown 30 detik) lalu catat ke tabel `incidents`.
4. Hubungkan `vision_worker.py` ke `fusion_engine.py`, aktifkan endpoint `GET /video_feed` (MJPEG), `POST /api/snapshot`, serta expose static files `/snapshots`.
5. Verifikasi jalannya server dari `.venv`, cek `/api/health`, dan pastikan `/video_feed` serta logging insiden berjalan bersih.

Jangan lanjut ke Fase 3 dulu. Laporkan hasil verifikasi.
```

---

## Prompt Fase 3 — Command Center Dashboard (React + TypeScript + Tailwind)

```text
Fase 2 sudah diverifikasi. Sekarang eksekusi **Fase 3** sesuai `docs/PRD.md`:

1. Inisialisasi proyek frontend di `frontend/` menggunakan Vite + React + TypeScript + Tailwind CSS + `lucide-react` + `recharts`.
2. Konfigurasikan proxy Vite (atau variabel environment `VITE_API_BASE` / `VITE_WS_URL`) agar frontend terhubung mulus ke FastAPI (`localhost:8000`).
3. Implementasikan seluruh tipe di `src/types/sentinel.ts`, hook WebSocket dengan auto-reconnect di `src/hooks/useSentinelSocket.ts`, dan komponen berikut:
   - `StatusHeader.tsx` (status Fusion 4-level, jalur ingest, status Online/Offline Node 1, status WebSocket)
   - `LiveCameraCard.tsx` (stream `/video_feed` 16:9, HUD tipis FPS/confidence/streak, tombol Manual Snapshot)
   - `MetricGrid.tsx` (4 kartu metrik: Suhu, Kelembapan Udara, Kelembapan Tanah, Baterai 3S dengan bar estimasi)
   - `TelemetryChart.tsx` (grafik real-time + historis Suhu & Kelembapan Tanah)
   - `OverridePanel.tsx` (tombol `AUTO MODE`, `FORCE PUMP ON`, `FORCE PUMP OFF`, `TEST SIREN`, toggle Auto-Suppress, dan status antrean perintah)
   - `IncidentList.tsx` (daftar kejadian kronologis dengan thumbnail snapshot + modal pratinjau penuh)
4. Ikuti standar desain di Bagian 7 `docs/PRD.md` secara ketat: tema *tactical dark operations*, kepadatan informasi seimbang dalam 1 layar desktop, border tegas 1px, angka monospace `tabular-nums`, tanpa efek generik/gradasi berlebihan.
5. Jalankan `npm run build` di dalam `frontend/` untuk memastikan nol TypeScript error dan nol build error.

Jangan lanjut ke Fase 4 dulu. Laporkan hasil build dan cara menjalankannya bersama backend `.venv`.
```

---

## Prompt Fase 4 — Patch Firmware Gateway ESP32 & Serial USB Fallback

```text
Fase 3 sudah diverifikasi. Sekarang eksekusi **Fase 4** sesuai `docs/PRD.md`:

1. Tambahkan `pyserial` ke `backend/requirements.txt` dan instal di dalam `.venv`.
2. Implementasikan `backend/app/services/serial_bridge.py` sebagai jalur ingest cadangan (diaktifkan lewat `ENABLE_SERIAL_BRIDGE=true` dan `SERIAL_PORT` di `.env`) yang membaca baris JSON dari Serial 115200 baud, meneruskannya ke `fusion_engine.process_telemetry()`, serta mengirim karakter downlink (`0`/`1`/`2`/`3`) saat ada perintah dari Dashboard.
3. Buat/perbarui `firmware/gateway_esp32/gateway_esp32.ino` berdasarkan firmware Master Gateway terakhir dengan tambahan:
   - Parsing response JSON `pending_cmd` dari `HTTP POST /api/telemetry` (tanpa library berat atau memakai parsing ringan/ArduinoJson) lalu otomatis memanggil `sendDownlink(cmd, temp_thresh)` ke Node 1 via ESP-NOW.
   - Pertahankan tes nyala LED `D33` 1,5 detik saat booting, cetak `GATEWAY_MAC` & `WIFI_CHANNEL`, serta kontrol manual via Serial Monitor.
4. Buat ringkasan kontrak struct dan checklist integrasi di `docs/api-contract.md` agar bisa langsung saya kirimkan ke rekan yang mengerjakan Node 1.

Verifikasi bahwa backend tetap berjalan normal baik saat `ENABLE_SERIAL_BRIDGE=false` maupun saat port serial tidak terpasang (tanpa crash).
```