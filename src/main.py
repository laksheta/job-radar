"""CLI entry point for Job Radar."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Sequence

from src import __version__
from src.config import AppSettings, load_settings

logger = logging.getLogger("job_radar")


def configure_logging(level: str) -> None:
    """Configure structured console logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def run_job_scan(settings: AppSettings, dry_run: bool = False) -> dict[str, object]:
    """Execute the job discovery and intelligence pipeline (Phase 2/3 placeholder)."""
    roles_count = len(settings.preferences.get("target_roles", []))
    logger.info(
        "Job scan initialized (dry_run=%s, target_roles=%d, timezone=%s)",
        dry_run,
        roles_count,
        settings.timezone,
    )
    return {
        "module": "job-scan",
        "status": "ok",
        "dry_run": dry_run,
        "jobs_collected": 0,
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
        results.append(run_job_scan(settings, dry_run=args.dry_run))
    if args.mode in ("email-scan", "all"):
        results.append(run_email_scan(settings, dry_run=args.dry_run))

    logger.info("Completed %d module run(s) successfully.", len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
