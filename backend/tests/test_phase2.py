import asyncio
from pathlib import Path
import sys
import time

import cv2
import httpx
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.main import app
from app.services.vision_worker import TemporalPersistenceFilter


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Isolate SQLite DB and snapshot files per test."""
    test_db = tmp_path / "test_phase2.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{test_db}")

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    import app.database as db_mod
    import app.services.fusion_engine as fe_mod

    temp_engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True)
    temp_session_maker = async_sessionmaker(
        bind=temp_engine, class_=AsyncSession, expire_on_commit=False
    )
    monkeypatch.setattr(db_mod, "engine", temp_engine)
    monkeypatch.setattr(db_mod, "AsyncSessionLocal", temp_session_maker)
    monkeypatch.setattr(fe_mod, "AsyncSessionLocal", temp_session_maker)

    snap_dir = BACKEND_DIR / "storage" / "snapshots"
    existing_snaps = set(snap_dir.glob("*.jpg"))
    yield
    for p in snap_dir.glob("*.jpg"):
        if p not in existing_snaps:
            p.unlink(missing_ok=True)
    temp_engine.sync_engine.dispose()


def test_temporal_persistence_filter_trigger_and_cooldown():
    tpf = TemporalPersistenceFilter(
        window_sec=1.5,
        min_ratio=0.70,
        reset_cooldown_sec=5.0,
        min_samples=3,
    )

    # Brief 0.6s spike must NOT trigger cv_alert
    for i in range(6):
        alert, _ = tpf.update(True, now_mono=0.1 * i)
        assert alert is False

    # Drop detections -> remains False
    alert, _ = tpf.update(False, now_mono=0.7)
    assert alert is False

    # Consistent valid detections >= 70% across >= 1.5s starting at t=10.0
    t = 10.0
    triggered_at = None
    for i in range(20):
        # 18/20 valid = 90% >= 70%
        valid = i not in (4, 11)
        alert, streak = tpf.update(valid, now_mono=t + i * 0.1)
        if alert and triggered_at is None:
            triggered_at = t + i * 0.1
    assert triggered_at is not None
    assert triggered_at >= 11.5

    # Stop valid detections at t=12.0 -> must stay True before 5.0s cooldown elapses
    for dt in (1.0, 2.5, 4.9):
        alert, _ = tpf.update(False, now_mono=11.9 + dt)
        assert alert is True

    # At >= 5.0s after last valid frame (11.9 + 5.0 = 16.9), must reset to False
    alert, streak = tpf.update(False, now_mono=17.0)
    assert alert is False
    assert streak == 0.0


def _create_flame_test_video(path: Path, frames: int = 45, fps: float = 15.0) -> None:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (320, 240))
    assert writer.isOpened()
    for _ in range(frames):
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        # Bright orange/red rectangle in BGR: B=20, G=120, R=255 -> HSV H~14, S~235, V=255
        cv2.rectangle(frame, (80, 60), (240, 180), (20, 120, 255), -1)
        writer.write(frame)
    writer.release()


def test_video_fallback_fusion_autosnapshot_and_manual_snapshot(tmp_path, monkeypatch):
    video_file = tmp_path / "flame_test.mp4"
    _create_flame_test_video(video_file)

    monkeypatch.setattr(settings, "VIDEO_SOURCE", str(video_file))
    monkeypatch.setattr(settings, "YOLO_WEIGHTS_PATH", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(settings, "CV_ENABLE_COLOR_FALLBACK", True)
    monkeypatch.setattr(settings, "CV_TRIGGER_WINDOW_SEC", 0.5)
    monkeypatch.setattr(settings, "CV_TARGET_FPS", 20.0)

    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        # Wait up to 4s for VisionWorker background thread to trigger VISUAL_ALERT
        state = None
        for _ in range(20):
            state = client.get("/api/state").json()
            if state["vision"]["cv_alert"] and state["system_status"] == "VISUAL_ALERT":
                break
            time.sleep(0.2)

        assert state is not None
        assert state["vision"]["camera_active"] is True
        assert state["vision"]["cv_alert"] is True
        assert state["vision"]["fire_detected"] is True
        assert state["system_status"] == "VISUAL_ALERT"

        # Health check reflects camera_ok=True and MODEL_NOT_LOADED graceful fallback
        health = client.get("/api/health").json()
        assert health["camera_ok"] is True
        assert health["model_loaded"] is False
        assert health["model_status"] == "MODEL_NOT_LOADED"

        # Auto-snapshot should be attached to the incident
        incidents = client.get("/api/incidents").json()
        assert len(incidents) >= 1
        assert incidents[0]["severity"] == "VISUAL_ALERT"
        assert incidents[0]["snapshot_url"] is not None
        assert incidents[0]["snapshot_url"].startswith("/snapshots/INC_")

        # Telemetry with fire_alert=True escalates VISUAL_ALERT -> CRITICAL_FIRE
        res = client.post(
            "/api/telemetry",
            json={
                "node_id": 1,
                "packet_id": 1,
                "temp_c": 46.2,
                "humidity": 24.0,
                "soil_raw": 3600,
                "soil_pct": 10,
                "bat_volt": 11.5,
                "fire_alert": True,
                "pump_on": True,
            },
        )
        assert res.status_code == 200
        state2 = client.get("/api/state").json()
        assert state2["system_status"] == "CRITICAL_FIRE"

        # Manual snapshot endpoint
        snap = client.post("/api/snapshot").json()
        assert snap["saved"] is True
        assert snap["snapshot_url"].startswith("/snapshots/MANUAL_")

        img_resp = client.get(snap["snapshot_url"])
        assert img_resp.status_code == 200
        assert img_resp.content[:2] == b"\xff\xd8"  # JPEG magic bytes


@pytest.mark.asyncio
async def test_mjpeg_stream_and_non_blocking_event_loop(tmp_path, monkeypatch):
    import socket
    import uvicorn

    monkeypatch.setattr(settings, "VIDEO_SOURCE", "")
    monkeypatch.setattr(settings, "WEBCAM_INDEX", 99)  # force standby fallback cleanly
    monkeypatch.setattr(settings, "YOLO_WEIGHTS_PATH", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(settings, "CV_TARGET_FPS", 15.0)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server_task = asyncio.create_task(server.serve())

    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            for _ in range(40):
                if server.started:
                    break
                await asyncio.sleep(0.05)
            assert server.started

            async with client.stream("GET", "/video_feed") as stream_resp:
                assert stream_resp.status_code == 200
                assert "multipart/x-mixed-replace" in stream_resp.headers["content-type"]

                chunks = b""
                async for chunk in stream_resp.aiter_bytes():
                    chunks += chunk
                    if b"\xff\xd8" in chunks and b"\xff\xd9" in chunks:
                        break

                assert b"--frame" in chunks
                assert b"Content-Type: image/jpeg" in chunks

                # Event loop stays responsive while MJPEG stream & VisionWorker run concurrently
                t0 = time.monotonic()
                health = await client.get("/api/health")
                dt = time.monotonic() - t0
                assert health.status_code == 200
                assert dt < 0.5
    finally:
        server.should_exit = True
        await server_task

