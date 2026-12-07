import asyncio
from typing import AsyncGenerator

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from app.config import settings
from app.schemas import HealthResponse

router = APIRouter(tags=["stream"])


@router.get("/api/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse:
    """Return system health indicators for server, camera, YOLO model, serial, and node."""
    fusion_engine = request.app.state.fusion_engine
    serial_bridge = request.app.state.serial_bridge
    vision_worker = getattr(request.app.state, "vision_worker", None)

    camera_ok = bool(vision_worker.camera_ok) if vision_worker is not None else False
    model_loaded = bool(vision_worker.model_loaded) if vision_worker is not None else False
    model_status = vision_worker.model_status if vision_worker is not None else "NOT_INITIALIZED"

    return HealthResponse(
        status="ok",
        camera_ok=camera_ok,
        model_loaded=model_loaded,
        model_status=model_status,
        ingest_mode=fusion_engine.ingest_mode,
        serial_enabled=settings.ENABLE_SERIAL_BRIDGE,
        serial_connected=serial_bridge.connected,
        uptime_sec=fusion_engine.uptime_sec,
        node_online=fusion_engine.node_online,
    )


async def _mjpeg_generator(request: Request) -> AsyncGenerator[bytes, None]:
    """Yield annotated MJPEG frames without blocking the asyncio event loop."""
    vision_worker = request.app.state.vision_worker
    frame_interval = 1.0 / max(1.0, settings.CV_TARGET_FPS)

    while True:
        if await request.is_disconnected():
            break

        jpeg = vision_worker.get_latest_jpeg()
        if jpeg is not None:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n"
                + f"Content-Length: {len(jpeg)}\r\n\r\n".encode("ascii")
                + jpeg
                + b"\r\n"
            )
        await asyncio.sleep(frame_interval)


@router.get("/video_feed")
async def video_feed(request: Request) -> StreamingResponse:
    """Live MJPEG stream of camera feed with bounding-box annotations."""
    return StreamingResponse(
        _mjpeg_generator(request),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Stream real-time system state updates to Command Center clients."""
    ws_manager = websocket.app.state.ws_manager
    fusion_engine = websocket.app.state.fusion_engine

    await ws_manager.connect(websocket)
    try:
        initial_state = await fusion_engine.get_state()
        await websocket.send_json(initial_state.model_dump(mode="json"))

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)
