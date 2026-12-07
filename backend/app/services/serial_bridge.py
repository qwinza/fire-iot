import asyncio
import json
import logging
import threading
import time
from typing import Optional

import serial

from app.config import settings
from app.schemas import TelemetryPacket
from app.services.fusion_engine import FusionEngine

logger = logging.getLogger(__name__)


class SerialBridge:
    """Fallback USB Serial listener/downlink bridge (graceful no-crash if device absent)."""

    def __init__(self, fusion_engine: FusionEngine) -> None:
        self._fusion_engine = fusion_engine
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._serial: Optional[serial.Serial] = None
        self._write_lock = threading.Lock()
        self.connected: bool = False

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        if not settings.ENABLE_SERIAL_BRIDGE:
            logger.info("SerialBridge disabled (ENABLE_SERIAL_BRIDGE=false).")
            return
        if self._thread is not None and self._thread.is_alive():
            return

        self._loop = loop
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="SerialBridgeThread",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "SerialBridge started for port=%s baud=%s",
            settings.SERIAL_PORT,
            settings.SERIAL_BAUDRATE,
        )

    def stop(self) -> None:
        self._stop_event.set()
        with self._write_lock:
            if self._serial is not None:
                try:
                    self._serial.close()
                except Exception:
                    pass
                self._serial = None
        self.connected = False
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def send_command(self, cmd: int) -> bool:
        """Send single-character command ('0'-'3') over Serial if connected."""
        if not settings.ENABLE_SERIAL_BRIDGE or not self.connected:
            return False
        with self._write_lock:
            if self._serial is None or not self._serial.is_open:
                return False
            try:
                self._serial.write(f"{cmd}\n".encode("utf-8"))
                self._serial.flush()
                return True
            except Exception as exc:
                logger.warning("SerialBridge write failed: %s", exc)
                self.connected = False
                return False

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            if self._serial is None:
                try:
                    self._serial = serial.Serial(
                        port=settings.SERIAL_PORT,
                        baudrate=settings.SERIAL_BAUDRATE,
                        timeout=1.0,
                    )
                    self.connected = True
                    logger.info("SerialBridge connected to %s", settings.SERIAL_PORT)
                except (serial.SerialException, OSError) as exc:
                    self.connected = False
                    logger.warning(
                        "SerialBridge port %s unavailable (%s); retrying in 5s.",
                        settings.SERIAL_PORT,
                        exc,
                    )
                    self._stop_event.wait(5.0)
                    continue

            try:
                raw_line = self._serial.readline()
                if not raw_line:
                    continue
                text = raw_line.decode("utf-8", errors="ignore").strip()
                if not text.startswith("{"):
                    continue
                data = json.loads(text)
                packet = TelemetryPacket(**data)
                if self._loop is not None and not self._loop.is_closed():
                    asyncio.run_coroutine_threadsafe(
                        self._fusion_engine.process_telemetry(packet, ingest_mode="SERIAL"),
                        self._loop,
                    )
            except (json.JSONDecodeError, ValueError) as exc:
                logger.debug("SerialBridge ignored malformed line: %s", exc)
            except (serial.SerialException, OSError) as exc:
                logger.warning("SerialBridge disconnected (%s); will retry.", exc)
                self.connected = False
                with self._write_lock:
                    if self._serial is not None:
                        try:
                            self._serial.close()
                        except Exception:
                            pass
                        self._serial = None
                time.sleep(2.0)

