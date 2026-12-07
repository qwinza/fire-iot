import asyncio
import json
from pathlib import Path
import sys
import time

from fastapi.testclient import TestClient
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.main import app


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    test_db = tmp_path / "test_phase4.db"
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
    yield
    temp_engine.sync_engine.dispose()


def test_app_boots_cleanly_when_serial_enabled_without_device(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_SOURCE", "")
    monkeypatch.setattr(settings, "WEBCAM_INDEX", 99)
    monkeypatch.setattr(settings, "YOLO_WEIGHTS_PATH", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(settings, "ENABLE_SERIAL_BRIDGE", True)
    monkeypatch.setattr(settings, "SERIAL_PORT", "/dev/tty.NONEXISTENT_PHASE4_PORT")

    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["serial_enabled"] is True
        assert health["serial_connected"] is False


def test_serial_bridge_ingests_json_and_writes_downlink(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_SOURCE", "")
    monkeypatch.setattr(settings, "WEBCAM_INDEX", 99)
    monkeypatch.setattr(settings, "YOLO_WEIGHTS_PATH", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(settings, "ENABLE_SERIAL_BRIDGE", True)
    monkeypatch.setattr(settings, "SERIAL_PORT", "/dev/tty.FAKE_ESP32")

    sample_json = (
        json.dumps(
            {
                "node_id": 1,
                "packet_id": 77,
                "temp_c": 36.8,
                "humidity": 42.0,
                "soil_raw": 2800,
                "soil_pct": 28,
                "bat_volt": 11.75,
                "fire_alert": False,
                "pump_on": False,
            }
        ).encode("utf-8")
        + b"\n"
    )

    written_bytes: list[bytes] = []
    delivered_once = False

    class FakeSerial:
        def __init__(self, port, baudrate, timeout=1.0):
            self.is_open = True

        def readline(self) -> bytes:
            nonlocal delivered_once
            if not delivered_once:
                delivered_once = True
                return sample_json
            time.sleep(0.05)
            return b""

        def write(self, data: bytes) -> int:
            written_bytes.append(data)
            return len(data)

        def flush(self) -> None:
            return None

        def close(self) -> None:
            self.is_open = False

    import serial

    monkeypatch.setattr(serial, "Serial", FakeSerial)

    with TestClient(app) as client:
        state = None
        for _ in range(25):
            state = client.get("/api/state").json()
            if state["node"]["packet_id"] == 77:
                break
            time.sleep(0.05)

        assert state is not None
        assert state["ingest_mode"] == "SERIAL"
        assert state["node"]["online"] is True
        assert state["node"]["packet_id"] == 77

        health = client.get("/api/health").json()
        assert health["serial_connected"] is True

        cmd_res = client.post(
            "/api/command",
            json={"target_id": 1, "cmd": 1, "temp_thresh": 0.0},
        )
        assert cmd_res.status_code == 200
        assert b"1\n" in written_bytes

