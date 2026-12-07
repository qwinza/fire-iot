import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import datetime
import logging
from pathlib import Path
import threading
import time
from typing import TYPE_CHECKING, Deque, List, Optional, Tuple

import cv2
import numpy as np

from app.config import BACKEND_DIR, settings
from app.schemas import VisionState

if TYPE_CHECKING:
    from app.services.fusion_engine import FusionEngine

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DetectionBox:
    """Single fire/smoke detection bounding box on a frame."""

    label: str  # "fire" | "smoke"
    confidence: float
    x1: int
    y1: int
    x2: int
    y2: int
    area_ratio: float


class TemporalPersistenceFilter:
    """Anti-false-positive temporal filter with 1.5s persistence trigger & 5.0s reset cooldown."""

    def __init__(
        self,
        window_sec: float = 1.5,
        min_ratio: float = 0.70,
        reset_cooldown_sec: float = 5.0,
        min_samples: int = 3,
    ) -> None:
        self.window_sec = window_sec
        self.min_ratio = min_ratio
        self.reset_cooldown_sec = reset_cooldown_sec
        self.min_samples = min_samples

        self.cv_alert: bool = False
        self.streak_sec: float = 0.0
        self._samples: Deque[Tuple[float, bool]] = deque()
        self._first_valid_ts: Optional[float] = None
        self._last_valid_ts: Optional[float] = None

    def update(self, frame_valid: bool, now_mono: Optional[float] = None) -> Tuple[bool, float]:
        """Feed one frame's validity and return (cv_alert, streak_sec)."""
        now = time.monotonic() if now_mono is None else now_mono

        cutoff = now - self.window_sec
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()

        # If a time gap > window_sec cleared the window, reset any prior pre-alert streak
        if not self._samples and not self.cv_alert:
            self._first_valid_ts = None

        self._samples.append((now, frame_valid))

        if frame_valid:
            self._last_valid_ts = now
            if self._first_valid_ts is None:
                self._first_valid_ts = now

        valid_count = sum(1 for _, valid in self._samples if valid)
        valid_ratio = valid_count / len(self._samples)

        if not self.cv_alert:
            if self._first_valid_ts is not None and valid_ratio >= self.min_ratio:
                candidate_streak = max(0.0, now - self._first_valid_ts)
                self.streak_sec = round(candidate_streak, 2)
                if candidate_streak >= self.window_sec and len(self._samples) >= self.min_samples:
                    self.cv_alert = True
            else:
                self._first_valid_ts = None
                self.streak_sec = 0.0
        else:
            since_last_valid = (
                (now - self._last_valid_ts)
                if self._last_valid_ts is not None
                else self.reset_cooldown_sec
            )
            if frame_valid and self._first_valid_ts is not None:
                self.streak_sec = round(max(0.0, now - self._first_valid_ts), 2)
            if since_last_valid >= self.reset_cooldown_sec:
                self.cv_alert = False
                self.streak_sec = 0.0
                self._first_valid_ts = None

        return self.cv_alert, self.streak_sec


def _resolve_weights_path() -> Path:
    raw = Path(settings.YOLO_WEIGHTS_PATH)
    if raw.is_absolute():
        return raw
    return (BACKEND_DIR / raw).resolve()


def _resolve_video_source() -> Optional[Path]:
    raw = settings.VIDEO_SOURCE.strip()
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = (BACKEND_DIR / p).resolve()
    return p


class VisionWorker:
    """Non-blocking background camera + YOLO inference thread with graceful fallback."""

    def __init__(self, fusion_engine: "FusionEngine") -> None:
        self._fusion_engine = fusion_engine
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._frame_lock = threading.Lock()

        self._snapshots_dir = BACKEND_DIR / "storage" / "snapshots"
        self._snapshots_dir.mkdir(parents=True, exist_ok=True)

        self._model = None
        self.model_loaded: bool = False
        self.model_status: str = "INITIALIZING"
        self.camera_ok: bool = False

        self._filter = TemporalPersistenceFilter(
            window_sec=settings.CV_TRIGGER_WINDOW_SEC,
            min_ratio=settings.CV_TRIGGER_MIN_RATIO,
            reset_cooldown_sec=settings.CV_COOLDOWN_RESET_SEC,
        )

        self._latest_jpeg: Optional[bytes] = None
        self._latest_state = VisionState()
        self._last_pushed_cv_alert: bool = False
        self._last_state_push_mono: float = 0.0

        self._load_model()
        self._ensure_placeholder_jpeg()

    def _load_model(self) -> None:
        weights_path = _resolve_weights_path()
        if not weights_path.exists():
            self.model_loaded = False
            self.model_status = "MODEL_NOT_LOADED"
            logger.warning(
                "YOLO weights not found at %s; running in graceful fallback (%s).",
                weights_path,
                "HSV_COLOR_FALLBACK" if settings.CV_ENABLE_COLOR_FALLBACK else "MODEL_NOT_LOADED",
            )
            return

        try:
            from ultralytics import YOLO

            self._model = YOLO(str(weights_path))
            self.model_loaded = True
            self.model_status = "LOADED"
            logger.info("Loaded YOLO weights from %s", weights_path)
        except Exception as exc:
            self._model = None
            self.model_loaded = False
            self.model_status = "MODEL_ERROR"
            logger.error("Failed to load YOLO weights (%s): %s", weights_path, exc)

    def _ensure_placeholder_jpeg(self) -> None:
        frame = self._render_standby_frame()
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self._frame_lock:
                self._latest_jpeg = buf.tobytes()

    def _render_standby_frame(self) -> np.ndarray:
        frame = np.full((360, 640, 3), (18, 13, 10), dtype=np.uint8)  # #0A0D12 in BGR
        # Subtle tactical grid
        for x in range(0, 640, 40):
            cv2.line(frame, (x, 0), (x, 360), (31, 25, 22), 1)
        for y in range(0, 360, 40):
            cv2.line(frame, (0, y), (640, y), (31, 25, 22), 1)

        cv2.rectangle(frame, (16, 16), (624, 344), (55, 41, 31), 1)
        cv2.putText(
            frame,
            "CAMERA STANDBY // NO VIDEO INPUT",
            (130, 168),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (139, 116, 100),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"MODEL: {self.model_status} | SRC: WEBCAM #{settings.WEBCAM_INDEX}",
            (150, 198),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (139, 116, 100),
            1,
            cv2.LINE_AA,
        )
        ts_str = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        cv2.putText(
            frame,
            ts_str,
            (24, 330),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (139, 116, 100),
            1,
            cv2.LINE_AA,
        )
        return frame

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._loop = loop
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="VisionWorkerThread",
            daemon=True,
        )
        self._thread.start()
        logger.info("VisionWorker thread started (model_status=%s).", self.model_status)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._frame_lock:
            return self._latest_jpeg

    def get_vision_state(self) -> VisionState:
        with self._frame_lock:
            return self._latest_state.model_copy()

    def save_snapshot(self, prefix: str = "INC") -> Optional[str]:
        """Persist latest annotated JPEG frame into backend/storage/snapshots/ and return filename."""
        jpeg_bytes = self.get_latest_jpeg()
        if not jpeg_bytes:
            return None

        ts = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        filename = f"{prefix}_{ts}.jpg"
        target = self._snapshots_dir / filename
        idx = 1
        while target.exists():
            filename = f"{prefix}_{ts}_{idx}.jpg"
            target = self._snapshots_dir / filename
            idx += 1

        target.write_bytes(jpeg_bytes)
        logger.info("Saved snapshot: %s", target)
        return filename

    def _detect_on_frame(self, frame: np.ndarray) -> List[DetectionBox]:
        h, w = frame.shape[:2]
        frame_area = float(max(1, h * w))
        detections: List[DetectionBox] = []

        if self._model is not None:
            results = self._model.predict(
                source=frame,
                conf=settings.CV_CONFIDENCE_THRESHOLD,
                verbose=False,
            )
            for res in results:
                names = res.names or {}
                if res.boxes is None:
                    continue
                for box in res.boxes:
                    conf = float(box.conf[0])
                    cls_id = int(box.cls[0])
                    raw_name = str(names.get(cls_id, "fire")).lower()
                    label = "smoke" if "smoke" in raw_name else "fire"
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    area_ratio = max(0, x2 - x1) * max(0, y2 - y1) / frame_area
                    if conf >= settings.CV_CONFIDENCE_THRESHOLD and area_ratio >= settings.CV_MIN_AREA_RATIO:
                        detections.append(
                            DetectionBox(
                                label=label,
                                confidence=conf,
                                x1=x1,
                                y1=y1,
                                x2=x2,
                                y2=y2,
                                area_ratio=area_ratio,
                            )
                        )
            return detections

        if settings.CV_ENABLE_COLOR_FALLBACK:
            # Lightweight HSV flame heuristic for testing before .pt weights are available
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            mask1 = cv2.inRange(hsv, np.array([0, 140, 180]), np.array([25, 255, 255]))
            mask2 = cv2.inRange(hsv, np.array([165, 140, 180]), np.array([180, 255, 255]))
            mask = cv2.bitwise_or(mask1, mask2)
            kernel = np.ones((5, 5), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                area_ratio = area / frame_area
                if area_ratio >= settings.CV_MIN_AREA_RATIO:
                    x, y, bw, bh = cv2.boundingRect(cnt)
                    conf = min(0.95, max(0.58, 0.55 + area_ratio * 3.0))
                    detections.append(
                        DetectionBox(
                            label="fire",
                            confidence=conf,
                            x1=x,
                            y1=y,
                            x2=x + bw,
                            y2=y + bh,
                            area_ratio=area_ratio,
                        )
                    )
        return detections

    def _annotate_frame(
        self,
        frame: np.ndarray,
        detections: List[DetectionBox],
        fps: float,
        cv_alert: bool,
        streak_sec: float,
    ) -> np.ndarray:
        annotated = frame.copy()
        for det in detections:
            color = (68, 68, 239) if det.label == "fire" else (11, 158, 245)  # Crimson / Amber in BGR
            cv2.rectangle(annotated, (det.x1, det.y1), (det.x2, det.y2), color, 2)
            tag = f"{det.label.upper()} {det.confidence:.2f}"
            cv2.rectangle(annotated, (det.x1, max(0, det.y1 - 20)), (det.x1 + 125, det.y1), color, -1)
            cv2.putText(
                annotated,
                tag,
                (det.x1 + 4, max(14, det.y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )

        # Minimal tactical HUD bar
        hud_color = (68, 68, 239) if cv_alert else (129, 185, 16)
        status_text = f"CV:{'ALERT' if cv_alert else 'CLEAR'} | FPS:{fps:.1f} | STREAK:{streak_sec:.1f}s | {self.model_status}"
        cv2.rectangle(annotated, (8, 8), (annotated.shape[1] - 8, 32), (18, 13, 10), -1)
        cv2.rectangle(annotated, (8, 8), (annotated.shape[1] - 8, 32), hud_color, 1)
        cv2.putText(
            annotated,
            status_text,
            (14, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (235, 235, 235),
            1,
            cv2.LINE_AA,
        )
        return annotated

    def _open_capture(self) -> Tuple[Optional[cv2.VideoCapture], bool]:
        """Return (VideoCapture, is_video_file)."""
        video_path = _resolve_video_source()
        if video_path is not None:
            if video_path.exists():
                cap = cv2.VideoCapture(str(video_path))
                if cap.isOpened():
                    logger.info("Opened VIDEO_SOURCE: %s", video_path)
                    return cap, True
                cap.release()
            logger.warning("VIDEO_SOURCE %s could not be opened; trying webcam.", video_path)

        cap = cv2.VideoCapture(settings.WEBCAM_INDEX)
        if cap.isOpened():
            logger.info("Opened WEBCAM_INDEX=%s", settings.WEBCAM_INDEX)
            return cap, False
        cap.release()
        return None, False

    def _push_state_to_fusion(self, state: VisionState, force: bool) -> None:
        if self._loop is None or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(
            self._fusion_engine.update_vision_state(state),
            self._loop,
        )

    def _run_loop(self) -> None:
        cap: Optional[cv2.VideoCapture] = None
        is_video_file = False
        last_retry_mono = 0.0
        target_period = 1.0 / max(1.0, settings.CV_TARGET_FPS)
        fps_ema = 0.0
        last_frame_mono = time.monotonic()

        try:
            while not self._stop_event.is_set():
                loop_start = time.monotonic()

                if cap is None:
                    if (loop_start - last_retry_mono) >= 5.0 or last_retry_mono == 0.0:
                        last_retry_mono = loop_start
                        cap, is_video_file = self._open_capture()

                    if cap is None:
                        self.camera_ok = False
                        standby = self._render_standby_frame()
                        ok, buf = cv2.imencode(".jpg", standby, [cv2.IMWRITE_JPEG_QUALITY, 80])
                        cv_alert, streak_sec = self._filter.update(False, now_mono=loop_start)
                        state = VisionState(
                            camera_active=False,
                            fps=0.0,
                            cv_alert=cv_alert,
                            fire_detected=False,
                            smoke_detected=False,
                            max_confidence=0.0,
                            streak_sec=streak_sec,
                        )
                        with self._frame_lock:
                            if ok:
                                self._latest_jpeg = buf.tobytes()
                            self._latest_state = state

                        if (loop_start - self._last_state_push_mono) >= 0.5 or cv_alert != self._last_pushed_cv_alert:
                            self._last_state_push_mono = loop_start
                            self._last_pushed_cv_alert = cv_alert
                            self._push_state_to_fusion(state, force=(cv_alert != self._last_pushed_cv_alert))

                        self._stop_event.wait(0.5)
                        continue

                ret, frame = cap.read()
                if not ret or frame is None:
                    if is_video_file:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret, frame = cap.read()
                    if not ret or frame is None:
                        logger.warning("Camera frame read failed; releasing capture for retry.")
                        cap.release()
                        cap = None
                        self.camera_ok = False
                        self._stop_event.wait(0.5)
                        continue

                self.camera_ok = True
                now_mono = time.monotonic()
                dt = max(1e-3, now_mono - last_frame_mono)
                last_frame_mono = now_mono
                inst_fps = min(60.0, 1.0 / dt)
                fps_ema = inst_fps if fps_ema == 0.0 else (0.8 * fps_ema + 0.2 * inst_fps)

                detections = self._detect_on_frame(frame)
                fire_detected = any(d.label == "fire" for d in detections)
                smoke_detected = any(d.label == "smoke" for d in detections)
                max_conf = max((d.confidence for d in detections), default=0.0)
                frame_valid = len(detections) > 0

                cv_alert, streak_sec = self._filter.update(frame_valid, now_mono=now_mono)

                annotated = self._annotate_frame(
                    frame=frame,
                    detections=detections,
                    fps=fps_ema,
                    cv_alert=cv_alert,
                    streak_sec=streak_sec,
                )
                ok, buf = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])

                state = VisionState(
                    camera_active=True,
                    fps=round(fps_ema, 1),
                    cv_alert=cv_alert,
                    fire_detected=fire_detected,
                    smoke_detected=smoke_detected,
                    max_confidence=round(max_conf, 3),
                    streak_sec=streak_sec,
                )

                with self._frame_lock:
                    if ok:
                        self._latest_jpeg = buf.tobytes()
                    self._latest_state = state

                alert_changed = cv_alert != self._last_pushed_cv_alert
                if alert_changed or (now_mono - self._last_state_push_mono) >= settings.WS_BROADCAST_MIN_INTERVAL_SEC:
                    self._last_state_push_mono = now_mono
                    self._last_pushed_cv_alert = cv_alert
                    self._push_state_to_fusion(state, force=alert_changed)

                elapsed = time.monotonic() - loop_start
                sleep_for = target_period - elapsed
                if sleep_for > 0:
                    self._stop_event.wait(sleep_for)
        finally:
            if cap is not None:
                cap.release()

