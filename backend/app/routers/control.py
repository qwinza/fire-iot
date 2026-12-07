from fastapi import APIRouter, Request

from app.schemas import (
    AutoSuppressRequest,
    CommandPacket,
    CommandQueueResponse,
    ControlState,
)

router = APIRouter(prefix="/api", tags=["control"])


@router.post("/command", response_model=CommandQueueResponse)
async def enqueue_command(
    command: CommandPacket,
    request: Request,
) -> CommandQueueResponse:
    """Enqueue an override command from Command Center for downlink to Node 1."""
    fusion_engine = request.app.state.fusion_engine
    serial_bridge = request.app.state.serial_bridge

    response = await fusion_engine.queue_command(command, source="OPERATOR")
    if serial_bridge.connected:
        serial_bridge.send_command(command.cmd)
    return response


@router.post("/auto-suppress", response_model=ControlState)
async def toggle_auto_suppress(
    payload: AutoSuppressRequest,
    request: Request,
) -> ControlState:
    """Enable or disable automatic pump activation during CRITICAL_FIRE."""
    fusion_engine = request.app.state.fusion_engine
    return await fusion_engine.set_auto_suppress(payload.enabled)

