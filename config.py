"""Runtime configuration loaded from environment variables / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name}={raw!r} is not an integer") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name}={raw!r} is not a number") from exc


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_id: int
    db_path: Path

    free_track_limit: int
    free_check_interval_hours: int

    premium_track_limit: int
    premium_price_stars: int
    premium_duration_days: int

    check_interval_hours: int

    price_change_percent: float
    stock_drop_percent: float

    log_level: str

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT


def load_settings() -> Settings:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError(
            "BOT_TOKEN is not set. Copy .env.example to .env and fill in the values."
        )

    admin_id = _env_int("ADMIN_ID", 0)
    db_path_raw = os.getenv("DB_PATH", "database/bot.db").strip() or "database/bot.db"
    db_path = Path(db_path_raw)
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    return Settings(
        bot_token=bot_token,
        admin_id=admin_id,
        db_path=db_path,
        free_track_limit=_env_int("FREE_TRACK_LIMIT", 3),
        free_check_interval_hours=_env_int("FREE_CHECK_INTERVAL_HOURS", 12),
        premium_track_limit=_env_int("PREMIUM_TRACK_LIMIT", 50),
        premium_price_stars=_env_int("PREMIUM_PRICE_STARS", 500),
        premium_duration_days=_env_int("PREMIUM_DURATION_DAYS", 30),
        check_interval_hours=_env_int("CHECK_INTERVAL_HOURS", 4),
        price_change_percent=_env_float("PRICE_CHANGE_PERCENT", 5.0),
        stock_drop_percent=_env_float("STOCK_DROP_PERCENT", 50.0),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )
