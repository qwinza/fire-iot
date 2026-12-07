import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import BACKEND_DIR, settings
from app.database import init_db
from app.routers import control, incidents, stream, telemetry
from app.services.fusion_engine import FusionEngine
from app.services.serial_bridge import SerialBridge
from app.services.vision_worker import VisionWorker
from app.services.ws_manager import WebSocketManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


async def _heartbeat_loop(fusion_engine: FusionEngine) -> None:
    """Periodically check whether Field Node 1 has exceeded offline timeout."""
    while True:
        await asyncio.sleep(1.0)
        await fusion_engine.check_node_heartbeat()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()

    ws_manager = WebSocketManager(min_interval_sec=settings.WS_BROADCAST_MIN_INTERVAL_SEC)
    fusion_engine = FusionEngine(ws_manager=ws_manager)
    serial_bridge = SerialBridge(fusion_engine=fusion_engine)
    vision_worker = VisionWorker(fusion_engine=fusion_engine)
    fusion_engine.attach_vision_worker(vision_worker)

    app.state.ws_manager = ws_manager
    app.state.fusion_engine = fusion_engine
    app.state.serial_bridge = serial_bridge
    app.state.vision_worker = vision_worker

    loop = asyncio.get_running_loop()
    serial_bridge.start(loop)
    vision_worker.start(loop)
    heartbeat_task = asyncio.create_task(_heartbeat_loop(fusion_engine))

    try:
        yield
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass
        vision_worker.stop()
        serial_bridge.stop()


app = FastAPI(
    title="Wildfire Mesh & Smart Forest Sentinel API",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

snapshots_dir = BACKEND_DIR / "storage" / "snapshots"
snapshots_dir.mkdir(parents=True, exist_ok=True)
app.mount("/snapshots", StaticFiles(directory=str(snapshots_dir)), name="snapshots")

app.include_router(telemetry.router)
app.include_router(control.router)
app.include_router(incidents.router)
app.include_router(stream.router)

