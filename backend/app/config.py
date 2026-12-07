from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "storage" / "sentinel.db"
DEFAULT_WEIGHTS_PATH = BACKEND_DIR.parent / "vision" / "weights" / "fire_smoke_yolo11n.pt"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_DB_PATH}"

    NODE_OFFLINE_TIMEOUT_SEC: float = 10.0
    AUTO_SUPPRESS_DEFAULT: bool = False
    WS_BROADCAST_MIN_INTERVAL_SEC: float = 0.25

    ENABLE_SERIAL_BRIDGE: bool = False
    SERIAL_PORT: str = "/dev/ttyUSB0"
    SERIAL_BAUDRATE: int = 115200

    # Computer Vision (Phase 2)
    WEBCAM_INDEX: int = 0
    VIDEO_SOURCE: str = ""
    YOLO_WEIGHTS_PATH: str = str(DEFAULT_WEIGHTS_PATH)
    CV_CONFIDENCE_THRESHOLD: float = 0.55
    CV_MIN_AREA_RATIO: float = 0.005
    CV_TRIGGER_WINDOW_SEC: float = 1.5
    CV_TRIGGER_MIN_RATIO: float = 0.70
    CV_COOLDOWN_RESET_SEC: float = 5.0
    CV_SNAPSHOT_COOLDOWN_SEC: float = 30.0
    CV_ENABLE_COLOR_FALLBACK: bool = False
    CV_TARGET_FPS: float = 20.0


settings = Settings()

