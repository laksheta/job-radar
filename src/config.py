"""Configuration loading for Job Radar."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

DEFAULT_CONFIG_PATH = Path("config/example_preferences.json")
DEFAULT_TIMEZONE = "Asia/Jakarta"


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Runtime settings loaded from environment variables and preferences JSON."""

    timezone: str
    config_path: Path
    db_path: Path
    log_level: str
    preferences: dict[str, Any]


def load_preferences(config_path: Path) -> dict[str, Any]:
    """Load and validate a JSON preferences file."""
    if not config_path.is_file():
        raise FileNotFoundError(f"Preferences file not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    required_keys = {
        "timezone",
        "target_roles",
        "target_locations",
        "technical_keywords",
        "scoring_weights",
        "match_thresholds",
    }
    missing = sorted(required_keys - set(data.keys()))
    if missing:
        raise ValueError(f"Preferences file missing required keys: {', '.join(missing)}")

    return data


def load_settings(config_path: Path | None = None) -> AppSettings:
    """Load runtime settings without exposing credential values."""
    load_dotenv(override=False)

    resolved_config = config_path or Path(
        os.getenv("JOB_RADAR_CONFIG_PATH", str(DEFAULT_CONFIG_PATH))
    )
    preferences = load_preferences(resolved_config)

    return AppSettings(
        timezone=os.getenv("JOB_RADAR_TIMEZONE", preferences.get("timezone", DEFAULT_TIMEZONE)),
        config_path=resolved_config,
        db_path=Path(os.getenv("JOB_RADAR_DB_PATH", "local_job_radar.db")),
        log_level=os.getenv("JOB_RADAR_LOG_LEVEL", "INFO").upper(),
        preferences=preferences,
    )
