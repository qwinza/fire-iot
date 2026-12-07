from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class TelemetryPacket(BaseModel):
    """Exact telemetry contract matching ESP-NOW TelemetryPacket struct."""

    node_id: int = Field(default=1, ge=0, le=255)
    packet_id: int = Field(..., ge=0)
    temp_c: float
    humidity: float
    soil_raw: int = Field(..., ge=0, le=4095)
    soil_pct: int = Field(..., ge=0, le=100)
    bat_volt: float
    fire_alert: bool
    pump_on: bool


class PendingCmdPayload(BaseModel):
    """Piggyback downlink command payload returned to Master Gateway."""

    cmd: int = Field(..., ge=0, le=3)
    temp_thresh: float = 0.0


class TelemetryResponse(BaseModel):
    """HTTP response returned by POST /api/telemetry."""

    status: str = "ok"
    pending_cmd: Optional[PendingCmdPayload] = None


class CommandPacket(BaseModel):
    """Exact command contract matching ESP-NOW CommandPacket struct."""

    target_id: int = Field(default=1, ge=0, le=255)
    cmd: int = Field(..., ge=0, le=3)
    temp_thresh: float = 0.0


class CommandQueueResponse(BaseModel):
    """HTTP response returned by POST /api/command."""

    queued: bool
    command_id: int


class AutoSuppressRequest(BaseModel):
    """Toggle auto-suppression mode from Command Center."""

    enabled: bool


class NodeState(BaseModel):
    """Latest Field Node 1 state included in /api/state and /ws payloads."""

    node_id: int = 1
    online: bool = False
    last_seen_sec: Optional[float] = None
    packet_id: int = 0
    temp_c: float = 0.0
    humidity: float = 0.0
    soil_raw: int = 0
    soil_pct: int = 0
    bat_volt: float = 0.0
    bat_pct: int = 0
    fire_alert: bool = False
    pump_on: bool = False


class VisionState(BaseModel):
    """Computer Vision pipeline state (populated by VisionWorker in Phase 2)."""

    camera_active: bool = False
    fps: float = 0.0
    cv_alert: bool = False
    fire_detected: bool = False
    smoke_detected: bool = False
    max_confidence: float = 0.0
    streak_sec: float = 0.0


class ControlState(BaseModel):
    """Override mode and downlink command lifecycle state."""

    mode: str = "AUTO"
    auto_suppress: bool = False
    pending_cmd: Optional[PendingCmdPayload] = None
    last_cmd_status: Optional[Literal["QUEUED", "SENT", "CONFIRMED"]] = None


class SystemStatePayload(BaseModel):
    """Full system state contract broadcast over WS /ws and returned by GET /api/state."""

    timestamp: str
    system_status: Literal["NORMAL", "PRE_FIRE_WARNING", "VISUAL_ALERT", "CRITICAL_FIRE"]
    ingest_mode: Literal["HTTP", "SERIAL"]
    node: NodeState
    vision: VisionState
    control: ControlState


class TelemetryLogRead(BaseModel):
    """Serialized record from telemetry_logs table."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    node_id: int
    packet_id: int
    temp_c: float
    humidity: float
    soil_raw: int
    soil_pct: int
    bat_volt: float
    fire_alert: bool
    pump_on: bool
    cv_alert: bool
    cv_confidence: float
    fusion_status: str


class IncidentRead(BaseModel):
    """Serialized record from incidents table with resolved snapshot URL."""

    id: int
    started_at: datetime
    resolved_at: Optional[datetime] = None
    severity: str
    trigger_source: str
    peak_temp_c: float
    max_confidence: float
    snapshot_path: Optional[str] = None
    snapshot_url: Optional[str] = None
    notes: Optional[str] = None


class SnapshotResponse(BaseModel):
    """HTTP response returned by POST /api/snapshot."""

    saved: bool
    snapshot_url: Optional[str] = None


class HealthResponse(BaseModel):
    """System health status returned by GET /api/health."""

    status: str = "ok"
    camera_ok: bool = False
    model_loaded: bool = False
    model_status: str = "PHASE_1_DISABLED"
    ingest_mode: str = "HTTP"
    serial_enabled: bool = False
    serial_connected: bool = False
    uptime_sec: float
    node_online: bool

