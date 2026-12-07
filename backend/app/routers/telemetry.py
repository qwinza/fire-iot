from typing import List

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import TelemetryLog
from app.schemas import (
    SystemStatePayload,
    TelemetryLogRead,
    TelemetryPacket,
    TelemetryResponse,
)

router = APIRouter(prefix="/api", tags=["telemetry"])


@router.post("/telemetry", response_model=TelemetryResponse)
async def ingest_telemetry(
    packet: TelemetryPacket,
    request: Request,
) -> TelemetryResponse:
    """Ingest telemetry JSON from Master Gateway or Node 1 Simulator and return pending_cmd."""
    fusion_engine = request.app.state.fusion_engine
    return await fusion_engine.process_telemetry(packet, ingest_mode="HTTP")


@router.get("/state", response_model=SystemStatePayload)
async def get_system_state(request: Request) -> SystemStatePayload:
    """Return latest system fusion snapshot for initial dashboard load."""
    fusion_engine = request.app.state.fusion_engine
    return await fusion_engine.get_state()


@router.get("/history", response_model=List[TelemetryLogRead])
async def get_telemetry_history(
    limit: int = Query(default=120, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> List[TelemetryLogRead]:
    """Return recent telemetry history ordered chronologically (oldest to newest)."""
    stmt = select(TelemetryLog).order_by(TelemetryLog.id.desc()).limit(limit)
    result = await db.execute(stmt)
    rows = list(result.scalars().all())
    rows.reverse()
    return [TelemetryLogRead.model_validate(row) for row in rows]

