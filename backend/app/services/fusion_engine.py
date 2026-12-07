import asyncio
from collections import deque
from datetime import datetime
import time
from typing import TYPE_CHECKING, Deque, Dict, Literal, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import CommandLog, Incident, TelemetryLog
from app.schemas import (
    CommandPacket,
    CommandQueueResponse,
    ControlState,
    NodeState,
    PendingCmdPayload,
    SystemStatePayload,
    TelemetryPacket,
    TelemetryResponse,
    VisionState,
)
from app.services.ws_manager import WebSocketManager

if TYPE_CHECKING:
    from app.services.vision_worker import VisionWorker

SystemStatus = Literal["NORMAL", "PRE_FIRE_WARNING", "VISUAL_ALERT", "CRITICAL_FIRE"]

CMD_LABELS: Dict[int, str] = {
    0: "AUTO",
    1: "FORCE_PUMP_ON",
    2: "FORCE_PUMP_OFF",
    3: "TEST_SIREN",
}

MODE_LABELS: Dict[int, str] = {
    0: "AUTO",
    1: "MANUAL_PUMP_ON",
    2: "MANUAL_PUMP_OFF",
    3: "TEST_SIREN",
}

SEVERITY_RANK: Dict[str, int] = {
    "NORMAL": 0,
    "PRE_FIRE_WARNING": 1,
    "VISUAL_ALERT": 2,
    "CRITICAL_FIRE": 3,
}


def compute_bat_pct(bat_volt: float) -> int:
    """Convert 3S Li-Ion voltage (9.0V - 12.6V) into percentage (0 - 100)."""
    pct = round(((bat_volt - 9.0) / (12.6 - 9.0)) * 100.0)
    return max(0, min(100, int(pct)))


class FusionEngine:
    """Central 4-level Multi-Modal Fusion Engine, heartbeat monitor, and command queue."""

    def __init__(self, ws_manager: WebSocketManager) -> None:
        self._ws_manager = ws_manager
        self._lock = asyncio.Lock()
        self._started_mono = time.monotonic()

        self._node = NodeState()
        self._vision = VisionState()
        self._control = ControlState(auto_suppress=settings.AUTO_SUPPRESS_DEFAULT)

        self._system_status: SystemStatus = "NORMAL"
        self._ingest_mode: Literal["HTTP", "SERIAL"] = "HTTP"
        self._last_seen_at: Optional[datetime] = None

        self._active_incident_id: Optional[int] = None
        self._cmd_queue: Deque[Tuple[int, int, float]] = deque()
        self._last_sent_cmd: Optional[Tuple[int, int, int]] = None  # (cmd_id, cmd_code, sent_packet_id)
        self._vision_worker: Optional["VisionWorker"] = None
        self._last_auto_snapshot_mono: Optional[float] = None

    def attach_vision_worker(self, vision_worker: "VisionWorker") -> None:
        """Attach VisionWorker so FusionEngine can trigger auto-snapshots on alert transitions."""
        self._vision_worker = vision_worker

    @property
    def uptime_sec(self) -> float:
        return round(time.monotonic() - self._started_mono, 1)

    @property
    def ingest_mode(self) -> str:
        return self._ingest_mode

    @property
    def node_online(self) -> bool:
        self._refresh_node_online()
        return self._node.online

    def _refresh_node_online(self) -> bool:
        """Recompute node online status and last_seen_sec; return True if online status changed."""
        was_online = self._node.online
        if self._last_seen_at is None:
            self._node.online = False
            self._node.last_seen_sec = None
            return was_online != self._node.online

        now = datetime.now().astimezone()
        elapsed = max(0.0, (now - self._last_seen_at).total_seconds())
        self._node.last_seen_sec = round(elapsed, 1)
        self._node.online = elapsed <= settings.NODE_OFFLINE_TIMEOUT_SEC
        return was_online != self._node.online

    @staticmethod
    def _evaluate_fusion(node_alert: bool, cv_alert: bool) -> Tuple[SystemStatus, Optional[str]]:
        if node_alert and cv_alert:
            return "CRITICAL_FIRE", "FUSION"
        if not node_alert and cv_alert:
            return "VISUAL_ALERT", "VISION"
        if node_alert and not cv_alert:
            return "PRE_FIRE_WARNING", "SENSOR"
        return "NORMAL", None

    def _build_state_payload(self) -> SystemStatePayload:
        self._refresh_node_online()
        now_iso = datetime.now().astimezone().isoformat(timespec="seconds")
        return SystemStatePayload(
            timestamp=now_iso,
            system_status=self._system_status,
            ingest_mode=self._ingest_mode,
            node=self._node.model_copy(),
            vision=self._vision.model_copy(),
            control=self._control.model_copy(),
        )

    async def get_state(self) -> SystemStatePayload:
        async with self._lock:
            return self._build_state_payload()

    async def set_auto_suppress(self, enabled: bool) -> ControlState:
        async with self._lock:
            self._control.auto_suppress = enabled
            payload = self._build_state_payload().model_dump(mode="json")

        await self._ws_manager.broadcast_state(payload, force=True)
        return self._control.model_copy()

    async def _enqueue_command_locked(
        self,
        session: AsyncSession,
        target_id: int,
        cmd: int,
        temp_thresh: float,
        source: Literal["OPERATOR", "AUTO_FUSION"],
    ) -> int:
        now = datetime.now().astimezone()
        cmd_row = CommandLog(
            created_at=now,
            dispatched_at=None,
            target_id=target_id,
            cmd_code=cmd,
            cmd_label=CMD_LABELS.get(cmd, f"CMD_{cmd}"),
            source=source,
            status="QUEUED",
        )
        session.add(cmd_row)
        await session.flush()

        self._cmd_queue.append((cmd_row.id, cmd, temp_thresh))
        self._control.pending_cmd = PendingCmdPayload(
            cmd=self._cmd_queue[0][1],
            temp_thresh=self._cmd_queue[0][2],
        )
        self._control.last_cmd_status = "QUEUED"
        if cmd in MODE_LABELS:
            self._control.mode = MODE_LABELS[cmd]

        return cmd_row.id

    async def queue_command(
        self,
        command: CommandPacket,
        source: Literal["OPERATOR", "AUTO_FUSION"] = "OPERATOR",
    ) -> CommandQueueResponse:
        async with self._lock:
            async with AsyncSessionLocal() as session:
                cmd_id = await self._enqueue_command_locked(
                    session=session,
                    target_id=command.target_id,
                    cmd=command.cmd,
                    temp_thresh=command.temp_thresh,
                    source=source,
                )
                await session.commit()

            payload = self._build_state_payload().model_dump(mode="json")

        await self._ws_manager.broadcast_state(payload, force=True)
        return CommandQueueResponse(queued=True, command_id=cmd_id)

    async def _sync_incident_locked(
        self,
        session: AsyncSession,
        now: datetime,
        prev_status: SystemStatus,
        new_status: SystemStatus,
        trigger_source: Optional[str],
        temp_c: float,
    ) -> None:
        if prev_status == "NORMAL" and new_status != "NORMAL":
            incident = Incident(
                started_at=now,
                resolved_at=None,
                severity=new_status,
                trigger_source=trigger_source or "SENSOR",
                peak_temp_c=temp_c,
                max_confidence=self._vision.max_confidence,
                snapshot_path=None,
                notes=None,
            )
            session.add(incident)
            await session.flush()
            self._active_incident_id = incident.id
            await self._maybe_capture_incident_snapshot(incident, prev_status, new_status)
            return

        if new_status != "NORMAL" and self._active_incident_id is not None:
            result = await session.execute(
                select(Incident).where(Incident.id == self._active_incident_id)
            )
            incident = result.scalar_one_or_none()
            if incident is not None:
                if temp_c > incident.peak_temp_c:
                    incident.peak_temp_c = temp_c
                if self._vision.max_confidence > incident.max_confidence:
                    incident.max_confidence = self._vision.max_confidence
                if SEVERITY_RANK.get(new_status, 0) > SEVERITY_RANK.get(incident.severity, 0):
                    incident.severity = new_status
                    if trigger_source:
                        incident.trigger_source = trigger_source
                await self._maybe_capture_incident_snapshot(incident, prev_status, new_status)
            return

        if prev_status != "NORMAL" and new_status == "NORMAL" and self._active_incident_id is not None:
            result = await session.execute(
                select(Incident).where(Incident.id == self._active_incident_id)
            )
            incident = result.scalar_one_or_none()
            if incident is not None and incident.resolved_at is None:
                incident.resolved_at = now
            self._active_incident_id = None

    async def _maybe_capture_incident_snapshot(
        self,
        incident: Incident,
        prev_status: SystemStatus,
        new_status: SystemStatus,
    ) -> None:
        """Auto-save evidence snapshot on transition to VISUAL_ALERT or CRITICAL_FIRE (30s cooldown)."""
        if new_status not in ("VISUAL_ALERT", "CRITICAL_FIRE") or new_status == prev_status:
            return
        if self._vision_worker is None:
            return

        now_mono = time.monotonic()
        if (
            self._last_auto_snapshot_mono is not None
            and (now_mono - self._last_auto_snapshot_mono) < settings.CV_SNAPSHOT_COOLDOWN_SEC
        ):
            return

        filename = self._vision_worker.save_snapshot(prefix="INC")
        if filename:
            self._last_auto_snapshot_mono = now_mono
            incident.snapshot_path = f"storage/snapshots/{filename}"

    async def process_telemetry(
        self,
        packet: TelemetryPacket,
        ingest_mode: Literal["HTTP", "SERIAL"] = "HTTP",
    ) -> TelemetryResponse:
        """Process incoming telemetry from HTTP or SerialBridge, persist, fuse, and pop downlink."""
        async with self._lock:
            now = datetime.now().astimezone()
            self._last_seen_at = now
            self._ingest_mode = ingest_mode

            self._node = NodeState(
                node_id=packet.node_id,
                online=True,
                last_seen_sec=0.0,
                packet_id=packet.packet_id,
                temp_c=round(packet.temp_c, 2),
                humidity=round(packet.humidity, 2),
                soil_raw=packet.soil_raw,
                soil_pct=packet.soil_pct,
                bat_volt=round(packet.bat_volt, 2),
                bat_pct=compute_bat_pct(packet.bat_volt),
                fire_alert=packet.fire_alert,
                pump_on=packet.pump_on,
            )

            prev_status = self._system_status
            new_status, trigger_source = self._evaluate_fusion(
                node_alert=packet.fire_alert,
                cv_alert=self._vision.cv_alert,
            )
            self._system_status = new_status

            pending_out: Optional[PendingCmdPayload] = None

            async with AsyncSessionLocal() as session:
                # Confirm previously SENT command on subsequent telemetry from Node 1
                if self._last_sent_cmd is not None:
                    sent_cmd_id, sent_cmd_code, sent_pkt_id = self._last_sent_cmd
                    state_matches = (
                        (sent_cmd_code == 1 and packet.pump_on)
                        or (sent_cmd_code == 2 and not packet.pump_on)
                        or (sent_cmd_code in (0, 3) and packet.packet_id != sent_pkt_id)
                    )
                    if packet.packet_id != sent_pkt_id and state_matches:
                        res = await session.execute(
                            select(CommandLog).where(CommandLog.id == sent_cmd_id)
                        )
                        cmd_row = res.scalar_one_or_none()
                        if cmd_row is not None:
                            cmd_row.status = "CONFIRMED"
                        self._control.last_cmd_status = "CONFIRMED"
                        self._last_sent_cmd = None

                # Record telemetry log
                log_row = TelemetryLog(
                    timestamp=now,
                    node_id=packet.node_id,
                    packet_id=packet.packet_id,
                    temp_c=packet.temp_c,
                    humidity=packet.humidity,
                    soil_raw=packet.soil_raw,
                    soil_pct=packet.soil_pct,
                    bat_volt=packet.bat_volt,
                    fire_alert=packet.fire_alert,
                    pump_on=packet.pump_on,
                    cv_alert=self._vision.cv_alert,
                    cv_confidence=self._vision.max_confidence,
                    fusion_status=new_status,
                )
                session.add(log_row)

                # Sync incident lifecycle
                await self._sync_incident_locked(
                    session=session,
                    now=now,
                    prev_status=prev_status,
                    new_status=new_status,
                    trigger_source=trigger_source,
                    temp_c=packet.temp_c,
                )

                # Auto-suppression when transitioning to CRITICAL_FIRE
                if (
                    new_status == "CRITICAL_FIRE"
                    and prev_status != "CRITICAL_FIRE"
                    and self._control.auto_suppress
                    and not packet.pump_on
                    and not self._cmd_queue
                ):
                    await self._enqueue_command_locked(
                        session=session,
                        target_id=packet.node_id,
                        cmd=1,
                        temp_thresh=0.0,
                        source="AUTO_FUSION",
                    )

                # Pop one queued command for piggyback downlink
                if self._cmd_queue:
                    cmd_id, cmd_code, temp_thresh = self._cmd_queue.popleft()
                    res = await session.execute(
                        select(CommandLog).where(CommandLog.id == cmd_id)
                    )
                    cmd_row = res.scalar_one_or_none()
                    if cmd_row is not None:
                        cmd_row.status = "SENT"
                        cmd_row.dispatched_at = now

                    self._last_sent_cmd = (cmd_id, cmd_code, packet.packet_id)
                    self._control.last_cmd_status = "SENT"
                    if self._cmd_queue:
                        self._control.pending_cmd = PendingCmdPayload(
                            cmd=self._cmd_queue[0][1],
                            temp_thresh=self._cmd_queue[0][2],
                        )
                    else:
                        self._control.pending_cmd = None

                    pending_out = PendingCmdPayload(cmd=cmd_code, temp_thresh=temp_thresh)

                await session.commit()

            state_payload = self._build_state_payload().model_dump(mode="json")

        await self._ws_manager.broadcast_state(
            state_payload,
            force=(new_status != prev_status or pending_out is not None),
        )
        return TelemetryResponse(status="ok", pending_cmd=pending_out)

    async def update_vision_state(self, vision_state: VisionState) -> None:
        """Update VisionState from VisionWorker, re-evaluate Fusion, auto-snapshot, and broadcast."""
        async with self._lock:
            now = datetime.now().astimezone()
            prev_cv_alert = self._vision.cv_alert
            self._vision = vision_state.model_copy()

            prev_status = self._system_status
            new_status, trigger_source = self._evaluate_fusion(
                node_alert=self._node.fire_alert,
                cv_alert=self._vision.cv_alert,
            )
            self._system_status = new_status

            status_changed = new_status != prev_status
            cv_changed = self._vision.cv_alert != prev_cv_alert

            if status_changed or (new_status != "NORMAL" and self._active_incident_id is not None):
                async with AsyncSessionLocal() as session:
                    await self._sync_incident_locked(
                        session=session,
                        now=now,
                        prev_status=prev_status,
                        new_status=new_status,
                        trigger_source=trigger_source,
                        temp_c=self._node.temp_c,
                    )

                    if (
                        new_status == "CRITICAL_FIRE"
                        and prev_status != "CRITICAL_FIRE"
                        and self._control.auto_suppress
                        and not self._node.pump_on
                        and not self._cmd_queue
                    ):
                        await self._enqueue_command_locked(
                            session=session,
                            target_id=self._node.node_id,
                            cmd=1,
                            temp_thresh=0.0,
                            source="AUTO_FUSION",
                        )

                    await session.commit()

            payload = self._build_state_payload().model_dump(mode="json")

        await self._ws_manager.broadcast_state(payload, force=(status_changed or cv_changed))

    async def check_node_heartbeat(self) -> None:
        """Check if Node 1 crossed offline timeout and broadcast if online status flipped."""
        async with self._lock:
            changed = self._refresh_node_online()
            if not changed:
                return
            payload = self._build_state_payload().model_dump(mode="json")

        await self._ws_manager.broadcast_state(payload, force=True)

