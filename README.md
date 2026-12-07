# Wildfire Mesh & Smart Forest Sentinel (Pos Jaga Command Center)

Prototipe sistem deteksi dini kebakaran hutan berbasis **Multi-Modal Sensor-Vision Fusion**.

## Setup Isolasi `.venv` (Wajib)

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

## Menjalankan Backend, Computer Vision & Simulator (Fase 1 & 2)

1. **Jalankan FastAPI Backend + VisionWorker dari `.venv`:**
```bash
./.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```
   * Live stream MJPEG: `http://127.0.0.1:8000/video_feed`
   * Health check: `http://127.0.0.1:8000/api/health`
   * Manual snapshot: `POST http://127.0.0.1:8000/api/snapshot`

2. **Uji Webcam / Video File / YOLO secara mandiri (`vision/test_webcam.py`):**
```bash
# Scan indeks webcam (0..4)
./.venv/bin/python vision/test_webcam.py --scan

# Uji webcam index 0 dengan preview + fallback deteksi warna api sebelum weights .pt tersedia
./.venv/bin/python vision/test_webcam.py --source 0 --color-fallback --show

# Uji file video dengan weights YOLO
./.venv/bin/python vision/test_webcam.py --source path/to/video.mp4 --weights vision/weights/fire_smoke_yolo11n.pt --show
```

3. **Mode Fallback / Test Video di Backend (`.env`):**
   * Untuk menguji tanpa webcam atau dengan file video rekaman, salin `backend/.env.example` ke `backend/.env` dan atur `VIDEO_SOURCE=...`, `WEBCAM_INDEX=0`, serta `CV_ENABLE_COLOR_FALLBACK=true` (jika file weights `.pt` belum dipasang).

4. **Jalankan Command Center Dashboard (Fase 3, terminal terpisah):**
```bash
cd frontend
npm run dev
```
   * Akses dashboard di `http://localhost:5173` (proxy otomatis ke backend `http://127.0.0.1:8000` untuk `/api`, `/video_feed`, `/snapshots`, dan `/ws`).
   * Build produksi: `cd frontend && npm run build`

5. **Jalankan Simulator Node 1 (terminal terpisah):**
```bash
./.venv/bin/python scripts/simulate_node1.py
```

6. **Jalankan Automated Test Suite:**
```bash
./.venv/bin/pytest -v backend/tests/
```
