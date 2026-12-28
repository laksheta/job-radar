"""CLI entry point for Job Radar."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from src import __version__
from src.collectors.registry import build_collectors_from_config, run_collectors
from src.config import AppSettings, load_settings
from src.models import utc_now_iso
from src.notifications.report_formatter import format_job_report_markdown
from src.processors.deduplication import deduplicate_jobs
from src.processors.job_scorer import evaluate_job
from src.storage.sqlite_store import SQLiteStore

logger = logging.getLogger("job_radar")


def configure_logging(level: str) -> None:
    """Configure structured console logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def save_jobs_json(jobs: list[dict[str, object]], output_path: Path) -> None:
    """Write normalized job dictionaries to a JSON file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(jobs, handle, indent=2, ensure_ascii=False)
    logger.info("Saved %d normalized job(s) to %s", len(jobs), output_path)


def run_job_scan(
    settings: AppSettings,
    dry_run: bool = False,
    output_path: Path | None = None,
    db_path: Path | None = None,
    report_path: Path | None = None,
) -> dict[str, object]:
    """Execute the job discovery, scoring, deduplication, and SQLite persistence pipeline."""
    started_at = utc_now_iso()
    sources_cfg = settings.preferences.get("sources", {})
    collectors = build_collectors_from_config(sources_cfg)
    roles_count = len(settings.preferences.get("target_roles", []))
    resolved_db = db_path or settings.db_path
    min_score = int(settings.preferences.get("match_thresholds", {}).get("potential", 55))

    logger.info(
        "Job scan initialized (dry_run=%s, target_roles=%d, configured_sources=%d, timezone=%s)",
        dry_run,
        roles_count,
        len(collectors),
        settings.timezone,
    )

    if dry_run:
        return {
            "module": "job-scan",
            "status": "ok",
            "dry_run": True,
            "sources_attempted": 0,
            "sources_succeeded": 0,
            "jobs_collected": 0,
            "new_shortlisted": 0,
            "errors": [],
        }

    collection = run_collectors(collectors)
    unique_jobs = deduplicate_jobs(collection.jobs)
    serialized_jobs: list[dict[str, object]] = []
    new_count = 0

    with SQLiteStore(resolved_db) as store:
        for job in unique_jobs:
            evaluation = evaluate_job(job, settings.preferences)
            job.visa_sponsorship = evaluation.visa_sponsorship
            record = asdict(job)
            record["score"] = evaluation.score
            record["match_category"] = evaluation.match_category
            record["eligible"] = evaluation.eligible
            record["eligibility_notes"] = evaluation.eligibility_notes
            record["exclusion_reason"] = evaluation.exclusion_reason
            serialized_jobs.append(record)

            if evaluation.eligible:
                upsert = store.upsert_job(job, evaluation)
                if upsert.is_new and evaluation.score >= min_score:
                    new_count += 1

        shortlisted = store.get_new_shortlisted_jobs(min_score=min_score)
        finished_at = utc_now_iso()
        run_status = "ok" if not collection.errors else "partial"
        store.record_scan_run(
            workflow_name="daily_job_scan",
            started_at=started_at,
            finished_at=finished_at,
            status=run_status,
            sources_attempted=collection.sources_attempted,
            sources_succeeded=collection.sources_succeeded,
            jobs_found=len(unique_jobs),
            errors=collection.errors,
        )

    if output_path is not None:
        save_jobs_json(serialized_jobs, output_path)

    if report_path is not None:
        report_md = format_job_report_markdown(shortlisted, report_date=started_at[:10])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report_md, encoding="utf-8")
        logger.info("Saved Markdown report (%d job(s)) to %s", len(shortlisted), report_path)

    return {
        "module": "job-scan",
        "status": run_status,
        "dry_run": False,
        "sources_attempted": collection.sources_attempted,
        "sources_succeeded": collection.sources_succeeded,
        "jobs_collected": len(unique_jobs),
        "new_shortlisted": new_count,
        "errors": collection.errors,
    }


def run_email_scan(settings: AppSettings, dry_run: bool = False) -> dict[str, object]:
    """Execute the recruitment email monitoring pipeline (Phase 4 placeholder)."""
    logger.info(
        "Email scan initialized (dry_run=%s, timezone=%s)",
        dry_run,
        settings.timezone,
    )
    return {
        "module": "email-scan",
        "status": "ok",
        "dry_run": dry_run,
        "messages_processed": 0,
    }


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="job-radar",
        description="Automated daily job scanner and recruitment email monitor.",
    )
    parser.add_argument(
        "--mode",
        choices=("job-scan", "email-scan", "all"),
        default="all",
        help="Pipeline module to execute (job-scan and email-scan run independently).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to preferences JSON file (defaults to JOB_RADAR_CONFIG_PATH or example).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configuration and run without network calls, DB writes, or notifications.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path to SQLite database (defaults to JOB_RADAR_DB_PATH, e.g. ../job-radar-database/database/job_radar.db).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional JSON output path to save normalized and scored job listings.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional Markdown report output path for newly shortlisted vacancies.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the Job Radar CLI and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    settings = load_settings(config_path=args.config)
    configure_logging(settings.log_level)

    logger.info("Starting Job Radar v%s (mode=%s)", __version__, args.mode)

    results: list[dict[str, object]] = []
    if args.mode in ("job-scan", "all"):
        results.append(
            run_job_scan(
                settings,
                dry_run=args.dry_run,
                output_path=args.output,
                db_path=args.db,
                report_path=args.report,
            )
        )
    if args.mode in ("email-scan", "all"):
        results.append(run_email_scan(settings, dry_run=args.dry_run))

    logger.info("Completed %d module run(s) successfully.", len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
