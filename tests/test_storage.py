"""Unit tests for SQLite persistence and job-radar-database schema compatibility."""

from __future__ import annotations

from pathlib import Path

from src.config import load_preferences
from src.models import JobListing, VacancyStatus
from src.processors.job_scorer import evaluate_job
from src.storage.sqlite_store import SQLiteStore


def test_sqlite_store_creates_all_expected_tables() -> None:
    with SQLiteStore(":memory:") as store:
        rows = store.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        table_names = {row["name"] for row in rows}

    assert {"jobs", "applications", "processed_emails", "scan_runs"} <= table_names


def test_upsert_job_deduplicates_and_preserves_reported_status() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    job = JobListing(
        title="Power Electronics Engineer",
        company="VoltLab",
        location="Jakarta, Indonesia",
        country="Indonesia",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/101",
        source="Greenhouse:VoltLab",
        source_job_id="101",
        date_posted="2026-12-28",
    )
    evaluation = evaluate_job(job, prefs)

    with SQLiteStore(":memory:") as store:
        first = store.upsert_job(job, evaluation)
        assert first.is_new is True
        assert first.status == VacancyStatus.NEW.value

        shortlisted = store.get_new_shortlisted_jobs(min_score=55)
        assert len(shortlisted) == 1
        assert shortlisted[0]["job_id"] == first.job_id

        marked = store.mark_jobs_reported([first.job_id])
        assert marked == 1
        assert store.get_new_shortlisted_jobs(min_score=55) == []

        # Re-ingesting the same job must update last_seen_at without resetting status to New
        second = store.upsert_job(job, evaluation)
        assert second.is_new is False
        assert second.job_id == first.job_id
        assert second.status == VacancyStatus.PREVIOUSLY_REPORTED.value


def test_record_scan_run_persists_execution_summary() -> None:
    with SQLiteStore(":memory:") as store:
        run_id = store.record_scan_run(
            workflow_name="daily_job_scan",
            started_at="2026-12-28T02:00:00+00:00",
            finished_at="2026-12-28T02:00:10+00:00",
            status="ok",
            sources_attempted=3,
            sources_succeeded=3,
            jobs_found=12,
            errors=[],
        )
        row = store.conn.execute(
            "SELECT * FROM scan_runs WHERE run_id = ?", (run_id,)
        ).fetchone()

    assert row is not None
    assert row["workflow_name"] == "daily_job_scan"
    assert row["jobs_found"] == 12
    assert row["errors"] is None
