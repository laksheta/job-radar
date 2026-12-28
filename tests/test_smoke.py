"""Phase 1 smoke tests for Job Radar."""

from __future__ import annotations

from pathlib import Path

from src.config import load_preferences, load_settings
from src.main import main
from src.models import JobListing, VacancyStatus, VisaSponsorshipStatus


def test_example_preferences_valid_and_weights_sum_to_100() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))

    assert prefs["timezone"] == "Asia/Jakarta"
    assert len(prefs["target_roles"]) > 0
    assert sum(prefs["scoring_weights"].values()) == 100


def test_job_listing_does_not_infer_visa_sponsorship() -> None:
    job = JobListing(
        title="Power Electronics Engineer",
        company="Example Corp",
        location="Jakarta",
        country="Indonesia",
        description="DAB converter control and PLECS simulation.",
        url="https://example.com/careers/1",
        source="Company Careers",
    )

    assert job.visa_sponsorship is VisaSponsorshipStatus.NOT_STATED
    assert job.status is VacancyStatus.NEW


def test_cli_dry_run_modes_succeed() -> None:
    for mode in ("job-scan", "email-scan", "all"):
        exit_code = main(["--mode", mode, "--dry-run"])
        assert exit_code == 0


def test_load_settings_defaults_to_example_preferences() -> None:
    settings = load_settings(config_path=Path("config/example_preferences.json"))

    assert settings.timezone == "Asia/Jakarta"
    assert settings.config_path == Path("config/example_preferences.json")


def test_env_example_contains_placeholders_only() -> None:
    env_example = Path(".env.example").read_text(encoding="utf-8")

    assert "GMAIL_REFRESH_TOKEN=your_google_oauth_refresh_token" in env_example
    assert "TELEGRAM_BOT_TOKEN=your_telegram_bot_token" in env_example
    assert "ghp_" not in env_example
    assert "gho_" not in env_example
