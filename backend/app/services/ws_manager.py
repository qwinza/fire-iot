import asyncio
import time
from typing import Any, Dict, Set

from fastapi import WebSocket


class WebSocketManager:
    """Manages active WebSocket clients and throttled state broadcasts (2-5 Hz)."""

    def __init__(self, min_interval_sec: float = 0.25) -> None:
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()
        self._min_interval_sec = min_interval_sec
        self._last_broadcast_mono: float = 0.0

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    @property
    def client_count(self) -> int:
        return len(self._connections)

    async def broadcast_state(self, payload: Dict[str, Any], force: bool = False) -> None:
        """Broadcast JSON state to all connected clients, respecting rate limits."""
        now_mono = time.monotonic()
        if not force and (now_mono - self._last_broadcast_mono) < self._min_interval_sec:
            return

        async with self._lock:
            if not self._connections:
                return
            self._last_broadcast_mono = now_mono
            clients = list(self._connections)

        stale: list[WebSocket] = []
        for ws in clients:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)

