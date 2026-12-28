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
) -> dict[str, object]:
    """Execute the job discovery pipeline across configured permitted sources."""
    sources_cfg = settings.preferences.get("sources", {})
    collectors = build_collectors_from_config(sources_cfg)
    roles_count = len(settings.preferences.get("target_roles", []))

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
            "errors": [],
        }

    collection = run_collectors(collectors)
    serialized_jobs = [asdict(job) for job in collection.jobs]
    if output_path is not None:
        save_jobs_json(serialized_jobs, output_path)

    return {
        "module": "job-scan",
        "status": "ok" if not collection.errors else "partial",
        "dry_run": False,
        "sources_attempted": collection.sources_attempted,
        "sources_succeeded": collection.sources_succeeded,
        "jobs_collected": len(collection.jobs),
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
        "--output",
        type=Path,
        default=None,
        help="Optional JSON output path to save normalized job listings from job-scan.",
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
            run_job_scan(settings, dry_run=args.dry_run, output_path=args.output)
        )
    if args.mode in ("email-scan", "all"):
        results.append(run_email_scan(settings, dry_run=args.dry_run))

    logger.info("Completed %d module run(s) successfully.", len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
