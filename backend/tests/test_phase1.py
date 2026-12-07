from datetime import datetime, timedelta
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.database import init_db
from app.main import app
from app.schemas import TelemetryPacket
from app.services.fusion_engine import FusionEngine
from app.services.serial_bridge import SerialBridge
from app.services.ws_manager import WebSocketManager


@pytest.fixture(autouse=True)
def isolated_test_db(tmp_path, monkeypatch):
    """Use a temporary SQLite database per test without touching sentinel.db."""
    test_db = tmp_path / "test_sentinel.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite+aiosqlite:///{test_db}")
    # Rebind module-level engine/sessionmaker to the temporary DB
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


def test_telemetry_command_downlink_and_persistence():
    with TestClient(app) as client:
        # 1. Health check
        health = client.get("/api/health")
        assert health.status_code == 200
        h_json = health.json()
        assert h_json["status"] == "ok"
        assert h_json["ingest_mode"] == "HTTP"
        assert h_json["serial_connected"] is False

        # 2. Send normal telemetry packet
        pkt1 = {
            "node_id": 1,
            "packet_id": 1,
            "temp_c": 28.4,
            "humidity": 65.0,
            "soil_raw": 1400,
            "soil_pct": 66,
            "bat_volt": 11.42,
            "fire_alert": False,
            "pump_on": False,
        }
        res1 = client.post("/api/telemetry", json=pkt1)
        assert res1.status_code == 200
        assert res1.json() == {"status": "ok", "pending_cmd": None}

        # 3. Verify /api/state
        state1 = client.get("/api/state").json()
        assert state1["system_status"] == "NORMAL"
        assert state1["node"]["online"] is True
        assert state1["node"]["packet_id"] == 1
        assert state1["node"]["bat_pct"] == 67

        # 4. Enqueue manual override command (1 = FORCE_PUMP_ON)
        cmd_res = client.post(
            "/api/command",
            json={"target_id": 1, "cmd": 1, "temp_thresh": 0.0},
        )
        assert cmd_res.status_code == 200
        cmd_body = cmd_res.json()
        assert cmd_body["queued"] is True
        assert isinstance(cmd_body["command_id"], int)

        state_queued = client.get("/api/state").json()
        assert state_queued["control"]["last_cmd_status"] == "QUEUED"
        assert state_queued["control"]["pending_cmd"] == {"cmd": 1, "temp_thresh": 0.0}

        # 5. Next telemetry packet pops pending_cmd via piggyback downlink
        pkt2 = {**pkt1, "packet_id": 2, "temp_c": 39.5, "fire_alert": True}
        res2 = client.post("/api/telemetry", json=pkt2)
        assert res2.status_code == 200
        assert res2.json() == {
            "status": "ok",
            "pending_cmd": {"cmd": 1, "temp_thresh": 0.0},
        }

        state2 = client.get("/api/state").json()
        assert state2["system_status"] == "PRE_FIRE_WARNING"
        assert state2["control"]["last_cmd_status"] == "SENT"
        assert state2["control"]["pending_cmd"] is None

        # 6. Next telemetry with pump_on=True confirms command, and returning fire_alert=False resolves incident
        pkt3 = {**pkt1, "packet_id": 3, "temp_c": 29.0, "fire_alert": False, "pump_on": True}
        res3 = client.post("/api/telemetry", json=pkt3)
        assert res3.status_code == 200
        assert res3.json() == {"status": "ok", "pending_cmd": None}

        state3 = client.get("/api/state").json()
        assert state3["system_status"] == "NORMAL"
        assert state3["control"]["last_cmd_status"] == "CONFIRMED"

        # 7. History & Incidents endpoints
        history = client.get("/api/history?limit=10").json()
        assert len(history) == 3
        assert [row["packet_id"] for row in history] == [1, 2, 3]

        incidents = client.get("/api/incidents").json()
        assert len(incidents) == 1
        assert incidents[0]["severity"] == "PRE_FIRE_WARNING"
        assert incidents[0]["trigger_source"] == "SENSOR"
        assert incidents[0]["peak_temp_c"] == pytest.approx(39.5)
        assert incidents[0]["resolved_at"] is not None


def test_websocket_receives_initial_and_live_updates():
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            initial = ws.receive_json()
            assert initial["system_status"] == "NORMAL"
            assert initial["node"]["online"] is False

            client.post(
                "/api/telemetry",
                json={
                    "node_id": 1,
                    "packet_id": 10,
                    "temp_c": 41.0,
                    "humidity": 30.0,
                    "soil_raw": 3200,
                    "soil_pct": 18,
                    "bat_volt": 11.8,
                    "fire_alert": True,
                    "pump_on": False,
                },
            )
            update = ws.receive_json()
            assert update["system_status"] == "PRE_FIRE_WARNING"
            assert update["node"]["packet_id"] == 10
            assert update["node"]["online"] is True


@pytest.mark.asyncio
async def test_node_offline_timeout_and_serial_bridge_no_crash(monkeypatch):
    await init_db()
    ws_mgr = WebSocketManager(min_interval_sec=0.0)
    fe = FusionEngine(ws_manager=ws_mgr)
    await fe.process_telemetry(
        packet=TelemetryPacket(
            node_id=1,
            packet_id=1,
            temp_c=27.0,
            humidity=65.0,
            soil_raw=1500,
            soil_pct=60,
            bat_volt=12.0,
            fire_alert=False,
            pump_on=False,
        )
    )
    assert fe.node_online is True

    # Simulate 15 seconds elapsed without telemetry
    fe._last_seen_at = datetime.now().astimezone() - timedelta(seconds=15)
    await fe.check_node_heartbeat()
    assert fe.node_online is False

    # SerialBridge enabled with missing device must not crash
    monkeypatch.setattr(settings, "ENABLE_SERIAL_BRIDGE", True)
    monkeypatch.setattr(settings, "SERIAL_PORT", "/dev/tty.NONEXISTENT_WILDFIRE_TEST")
    bridge = SerialBridge(fusion_engine=fe)
    import asyncio

    bridge.start(asyncio.get_running_loop())
    await asyncio.sleep(0.2)
    assert bridge.connected is False
    assert bridge.send_command(1) is False
    bridge.stop()
