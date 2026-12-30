"""Unit tests for Job Tracker v1 JSON feed export and 30-day SQLite query."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from src.collectors.registry import CollectionResult
from src.config import load_preferences, load_settings
from src.main import build_parser, run_job_scan
from src.models import JobListing, VacancyStatus, VisaSponsorshipStatus
from src.notifications.feed_exporter import (
    MAX_DESCRIPTION_CHARS,
    build_feed_item,
    build_feed_payload,
    export_feed_json,
)
from src.processors.job_scorer import evaluate_job
from src.storage.sqlite_store import SQLiteStore


def test_get_recent_shortlisted_jobs_filters_by_score_status_and_window() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    ref_now = datetime(2026, 12, 30, 0, 0, 0, tzinfo=timezone.utc)

    fresh_job = JobListing(
        title="Power Electronics Engineer",
        company="VoltLab",
        location="Jakarta",
        country="Indonesia",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/fresh",
        source="Greenhouse:VoltLab",
        source_job_id="101",
        date_posted="2026-12-28",
    )
    reported_job = JobListing(
        title="Embedded Firmware Engineer",
        company="GridCore",
        location="Singapore",
        country="Singapore",
        description="STM32 firmware, power electronics, C/C++, HIL testing, Electrical Engineering.",
        url="https://example.com/jobs/reported",
        source="Lever:GridCore",
        source_job_id="202",
        date_posted="2026-12-20",
    )
    stale_job = JobListing(
        title="Power Systems Engineer",
        company="OldGrid",
        location="Jakarta",
        country="Indonesia",
        description="Power electronics, inverter, PLECS, Electrical Engineering.",
        url="https://example.com/jobs/stale",
        source="Greenhouse:OldGrid",
        source_job_id="303",
        date_posted="2026-10-01",
    )
    closed_job = JobListing(
        title="Power Electronics Engineer",
        company="ClosedCo",
        location="Jakarta",
        country="Indonesia",
        description="Power electronics, inverter, PLECS, Electrical Engineering.",
        url="https://example.com/jobs/closed",
        source="Greenhouse:ClosedCo",
        source_job_id="404",
        date_posted="2026-12-29",
    )

    with SQLiteStore(":memory:") as store:
        fresh_res = store.upsert_job(fresh_job, evaluate_job(fresh_job, prefs))
        rep_res = store.upsert_job(reported_job, evaluate_job(reported_job, prefs))
        stale_res = store.upsert_job(stale_job, evaluate_job(stale_job, prefs))
        closed_res = store.upsert_job(closed_job, evaluate_job(closed_job, prefs))

        store.mark_jobs_reported([rep_res.job_id])
        store.conn.execute(
            "UPDATE jobs SET last_seen_at = ? WHERE job_id = ?",
            ((ref_now - timedelta(days=45)).isoformat(), stale_res.job_id),
        )
        store.conn.execute(
            "UPDATE jobs SET status = ? WHERE job_id = ?",
            (VacancyStatus.CLOSED.value, closed_res.job_id),
        )
        store.conn.execute(
            "UPDATE jobs SET last_seen_at = ? WHERE job_id IN (?, ?, ?)",
            (ref_now.isoformat(), fresh_res.job_id, rep_res.job_id, closed_res.job_id),
        )
        store.conn.commit()

        results = store.get_recent_shortlisted_jobs(min_score=55, days=30, now=ref_now)
        returned_urls = {row["url"] for row in results}

    assert "https://example.com/jobs/fresh" in returned_urls
    assert "https://example.com/jobs/reported" in returned_urls
    assert "https://example.com/jobs/stale" not in returned_urls
    assert "https://example.com/jobs/closed" not in returned_urls


def test_build_feed_item_maps_fields_and_respects_visa_rules() -> None:
    row = {
        "job_id": 7,
        "source": "Greenhouse:Helios",
        "source_job_id": "9012",
        "title": "Power Electronics Engineer",
        "company": "Helios Grid",
        "location": "Munich",
        "country": "Germany",
        "url": "https://careers.heliosgrid.example/jobs/9012",
        "date_posted": "2026-12-27T08:30:00Z",
        "first_seen_at": "2026-12-28T02:00:00+00:00",
        "score": 92,
        "match_category": "Excellent match",
        "visa_sponsorship": VisaSponsorshipStatus.CONFIRMED.value,
        "eligibility_notes": "Fresh-graduate friendly",
        "description": "A" * (MAX_DESCRIPTION_CHARS + 50),
    }

    item = build_feed_item(row)
    assert item is not None
    assert item["id"] == "Greenhouse:Helios:9012"
    assert item["company"] == "Helios Grid"
    assert item["role"] == "Power Electronics Engineer"
    assert item["link"] == "https://careers.heliosgrid.example/jobs/9012"
    assert item["location"] == "Munich, Germany"
    assert item["posted"] == "2026-12-27"
    assert item["score"] == 92
    assert "Visa sponsorship: Confirmed" in item["notes"]
    assert "Excellent match" in item["notes"]
    assert "Fresh-graduate friendly" in item["notes"]
    assert len(item["description"]) == MAX_DESCRIPTION_CHARS
    assert item["description"].endswith("…")


def test_build_feed_item_omits_unstated_visa_and_avoids_duplicate_country() -> None:
    row = {
        "job_id": 12,
        "source": "Lever:Volt",
        "source_job_id": None,
        "title": "Firmware Engineer",
        "company": "VoltWorks",
        "location": "Jakarta, Indonesia",
        "country": "Indonesia",
        "url": "https://jobs.voltworks.example/12",
        "date_posted": None,
        "first_seen_at": "2026-12-29T02:00:00+00:00",
        "score": 78,
        "match_category": "Good match",
        "visa_sponsorship": VisaSponsorshipStatus.NOT_STATED.value,
        "eligibility_notes": "",
        "description": "",
    }

    item = build_feed_item(row)
    assert item is not None
    assert item["id"] == "job-radar-12"
    assert item["location"] == "Jakarta, Indonesia"
    assert item["posted"] == "2026-12-29"
    assert "Visa" not in item.get("notes", "")
    assert "description" not in item


def test_build_feed_payload_skips_invalid_urls_and_missing_required_fields() -> None:
    payload = build_feed_payload(
        [
            {"company": "BadLinkCo", "title": "Engineer", "url": "javascript:alert(1)"},
            {"company": "", "title": "Engineer", "url": "https://example.com/1"},
            {"company": "NoRoleCo", "title": "", "url": "https://example.com/2"},
            {"company": "GoodCo", "title": "Hardware Engineer", "url": "https://example.com/3"},
        ],
        generated_at="2026-12-30T00:00:00Z",
    )

    assert payload["version"] == 1
    assert payload["source"] == "job-radar"
    assert payload["generated_at"] == "2026-12-30T00:00:00Z"
    assert len(payload["items"]) == 1
    assert payload["items"][0]["company"] == "GoodCo"


def test_export_feed_json_writes_empty_valid_file(tmp_path: Path) -> None:
    out = tmp_path / "feeds" / "job-radar.json"
    payload = export_feed_json([], out, generated_at="2026-12-30T00:00:00Z")

    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded == payload
    assert loaded == {
        "version": 1,
        "source": "job-radar",
        "generated_at": "2026-12-30T00:00:00Z",
        "items": [],
    }


def test_run_job_scan_exports_v1_feed_and_respects_dry_run(tmp_path: Path) -> None:
    settings = load_settings(Path("config/example_preferences.json"))
    db_path = tmp_path / "test.db"
    feed_path = tmp_path / "feeds" / "job-radar.json"

    # Dry run must not write feed file
    dry_result = run_job_scan(
        settings,
        dry_run=True,
        db_path=db_path,
        feed_output_path=feed_path,
    )
    assert dry_result["feed_exported"] == 0
    assert not feed_path.exists()

    sample_job = JobListing(
        title="Power Electronics Engineer",
        company="Helios Grid",
        location="Jakarta",
        country="Indonesia",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://careers.heliosgrid.example/jobs/9012",
        source="Greenhouse:Helios",
        source_job_id="9012",
        date_posted="2026-12-28",
    )

    with (
        patch("src.main.build_collectors_from_config", return_value=[]),
        patch(
            "src.main.run_collectors",
            return_value=CollectionResult(
                jobs=[sample_job],
                sources_attempted=1,
                sources_succeeded=1,
                errors=[],
            ),
        ),
    ):
        result = run_job_scan(
            settings,
            dry_run=False,
            db_path=db_path,
            feed_output_path=feed_path,
            feed_days=30,
        )

    assert result["feed_exported"] == 1
    assert feed_path.exists()
    data = json.loads(feed_path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["source"] == "job-radar"
    assert len(data["items"]) == 1
    assert data["items"][0]["company"] == "Helios Grid"
    assert data["items"][0]["role"] == "Power Electronics Engineer"


def test_cli_parser_supports_feed_output_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["--mode", "job-scan", "--feed-output", "feeds/job-radar.json", "--feed-days", "14"]
    )
    assert args.feed_output == Path("feeds/job-radar.json")
    assert args.feed_days == 14


def test_run_job_scan_rechecks_eligibility_before_feed_export(tmp_path: Path) -> None:
    settings = load_settings(Path("config/example_preferences.json"))
    settings.preferences["target_locations"]["include_international_high_fit"] = False
    db_path = tmp_path / "legacy.db"
    feed_path = tmp_path / "feeds" / "job-radar.json"

    legacy_senior = JobListing(
        title="Senior Controls Engineer",
        company="LegacyCorp",
        location="Singapore",
        country="Singapore",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/legacy-senior",
        source="Greenhouse:LegacyCorp",
        source_job_id="900",
        date_posted="2026-12-28",
    )
    legacy_us = JobListing(
        title="Power Electronics Engineer",
        company="USCorp",
        location="San Francisco, CA",
        country="United States",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/legacy-us",
        source="Greenhouse:USCorp",
        source_job_id="901",
        date_posted="2026-12-28",
    )
    eligible_sg = JobListing(
        title="Power Electronics Engineer",
        company="SGCorp",
        location="Singapore",
        country="Singapore",
        description="DAB converter, PLECS simulation, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/sg-ok",
        source="Greenhouse:SGCorp",
        source_job_id="902",
        date_posted="2026-12-28",
    )

    with SQLiteStore(db_path) as store:
        # Simulate older DB rows stored before stricter filters were enabled
        loose_prefs = load_preferences(Path("config/example_preferences.json"))
        loose_prefs["target_locations"]["include_international_high_fit"] = True
        store.upsert_job(legacy_us, evaluate_job(legacy_us, loose_prefs))
        store.upsert_job(eligible_sg, evaluate_job(eligible_sg, loose_prefs))
        # Insert legacy senior row with a high score directly
        senior_eval = evaluate_job(legacy_senior, loose_prefs)
        store.upsert_job(legacy_senior, senior_eval)

    with (
        patch("src.main.build_collectors_from_config", return_value=[]),
        patch(
            "src.main.run_collectors",
            return_value=CollectionResult(jobs=[], sources_attempted=0, sources_succeeded=0, errors=[]),
        ),
    ):
        result = run_job_scan(
            settings,
            dry_run=False,
            db_path=db_path,
            feed_output_path=feed_path,
            feed_days=30,
        )

    assert result["feed_exported"] == 1
    data = json.loads(feed_path.read_text(encoding="utf-8"))
    assert [item["company"] for item in data["items"]] == ["SGCorp"]
