from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Incident
from app.schemas import IncidentRead, SnapshotResponse

router = APIRouter(prefix="/api", tags=["incidents"])


@router.post("/snapshot", response_model=SnapshotResponse)
async def capture_manual_snapshot(request: Request) -> SnapshotResponse:
    """Capture a manual evidence snapshot from the current annotated camera frame."""
    vision_worker = getattr(request.app.state, "vision_worker", None)
    if vision_worker is None:
        return SnapshotResponse(saved=False, snapshot_url=None)

    filename = vision_worker.save_snapshot(prefix="MANUAL")
    if not filename:
        return SnapshotResponse(saved=False, snapshot_url=None)
    return SnapshotResponse(saved=True, snapshot_url=f"/snapshots/{filename}")


@router.get("/incidents", response_model=List[IncidentRead])
async def list_incidents(
    limit: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> List[IncidentRead]:
    """Return chronological incident logs (newest first) with snapshot URLs."""
    stmt = select(Incident).order_by(Incident.id.desc()).limit(limit)
    result = await db.execute(stmt)
    rows = result.scalars().all()

    items: List[IncidentRead] = []
    for row in rows:
        snapshot_url = None
        if row.snapshot_path:
            snapshot_url = f"/snapshots/{Path(row.snapshot_path).name}"
        items.append(
            IncidentRead(
                id=row.id,
                started_at=row.started_at,
                resolved_at=row.resolved_at,
                severity=row.severity,
                trigger_source=row.trigger_source,
                peak_temp_c=row.peak_temp_c,
                max_confidence=row.max_confidence,
                snapshot_path=row.snapshot_path,
                snapshot_url=snapshot_url,
                notes=row.notes,
            )
        )
    return items

