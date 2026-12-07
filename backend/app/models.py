from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TelemetryLog(Base):
    """Historical telemetry records received from Field Node 1 via Gateway."""

    __tablename__ = "telemetry_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    node_id: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    packet_id: Mapped[int] = mapped_column(Integer, nullable=False)
    temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    soil_raw: Mapped[int] = mapped_column(Integer, nullable=False)
    soil_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    bat_volt: Mapped[float] = mapped_column(Float, nullable=False)
    fire_alert: Mapped[bool] = mapped_column(Boolean, nullable=False)
    pump_on: Mapped[bool] = mapped_column(Boolean, nullable=False)
    cv_alert: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cv_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fusion_status: Mapped[str] = mapped_column(String(32), nullable=False)


class Incident(Base):
    """Detected anomaly/fire incidents with severity, peak metrics, and snapshot path."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_source: Mapped[str] = mapped_column(String(16), nullable=False)
    peak_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    max_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    snapshot_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)


class CommandLog(Base):
    """Downlink command audit log tracking QUEUED -> SENT -> CONFIRMED lifecycle."""

    __tablename__ = "command_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cmd_code: Mapped[int] = mapped_column(Integer, nullable=False)
    cmd_label: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)

