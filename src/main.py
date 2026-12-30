"""CLI entry point for Job Radar."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from src import __version__
from src.collectors.gemini_scanner import (
    DEFAULT_MAX_RESULTS,
    GeminiScanner,
    build_search_prompt,
    export_gemini_feed,
    load_existing_feed_items,
    merge_and_prune_feed_items,
    process_gemini_jobs,
)
from src.collectors.registry import build_collectors_from_config, run_collectors
from src.config import AppSettings, load_settings
from src.email_monitor.email_classifier import classify_email
from src.email_monitor.gmail_client import GmailClient, GmailCredentials
from src.models import EmailCategory, JobListing, utc_now_iso
from src.notifications.email_report import (
    get_recipient_email_from_env,
    render_email_updates_html,
    render_job_report_html,
    send_gmail_report,
)
from src.notifications.feed_exporter import export_feed_json
from src.notifications.report_formatter import (
    format_email_report_markdown,
    format_job_report_markdown,
)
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
    feed_output_path: Path | None = None,
    feed_days: int = 30,
    notify_email: bool = False,
    gmail_client: GmailClient | None = None,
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
            "feed_exported": 0,
            "email_sent": False,
            "errors": [],
        }

    collection = run_collectors(collectors)
    unique_jobs = deduplicate_jobs(collection.jobs)
    serialized_jobs: list[dict[str, object]] = []
    new_count = 0
    feed_exported = 0
    email_sent = False
    errors = list(collection.errors)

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
        report_date = started_at[:10]
        report_md = format_job_report_markdown(shortlisted, report_date=report_date)

        if notify_email and shortlisted:
            recipient = get_recipient_email_from_env()
            client = gmail_client
            if client is None:
                creds = GmailCredentials.from_env()
                client = GmailClient(creds) if creds is not None else None

            if recipient and client is not None:
                try:
                    html_body = render_job_report_html(shortlisted, report_date=report_date)
                    send_gmail_report(
                        gmail_client=client,
                        recipient=recipient,
                        subject=f"Job Radar Daily Summary — {report_date} ({len(shortlisted)} new)",
                        html_body=html_body,
                        text_body=report_md,
                    )
                    store.mark_jobs_reported([int(j["job_id"]) for j in shortlisted])
                    email_sent = True
                    logger.info("Sent job summary email (%d job(s)).", len(shortlisted))
                except Exception as exc:
                    error_msg = f"Failed to send job summary email: {exc}"
                    errors.append(error_msg)
                    logger.error(error_msg)
            else:
                logger.warning(
                    "Email notification requested but Gmail credentials or GMAIL_RECIPIENT_EMAIL are not configured."
                )

        finished_at = utc_now_iso()
        run_status = "ok" if not errors else "partial"
        store.record_scan_run(
            workflow_name="daily_job_scan",
            started_at=started_at,
            finished_at=finished_at,
            status=run_status,
            sources_attempted=collection.sources_attempted,
            sources_succeeded=collection.sources_succeeded,
            jobs_found=len(unique_jobs),
            errors=errors,
        )

        if feed_output_path is not None:
            recent_jobs = store.get_recent_shortlisted_jobs(
                min_score=min_score, days=feed_days
            )
            eligible_recent_jobs = []
            for row in recent_jobs:
                re_eval = evaluate_job(
                    JobListing(
                        title=str(row.get("title") or ""),
                        company=str(row.get("company") or ""),
                        location=str(row.get("location") or ""),
                        country=str(row.get("country") or ""),
                        description=str(row.get("description") or ""),
                        url=str(row.get("url") or ""),
                        source=str(row.get("source") or ""),
                        source_job_id=row.get("source_job_id"),
                        date_posted=row.get("date_posted"),
                    ),
                    settings.preferences,
                )
                if re_eval.eligible and re_eval.score >= min_score:
                    eligible_recent_jobs.append(row)
            feed_payload = export_feed_json(eligible_recent_jobs, feed_output_path)
            feed_exported = len(feed_payload["items"])

    if output_path is not None:
        save_jobs_json(serialized_jobs, output_path)

    if report_path is not None:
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
        "feed_exported": feed_exported,
        "email_sent": email_sent,
        "errors": errors,
    }


def run_email_scan(
    settings: AppSettings,
    dry_run: bool = False,
    db_path: Path | None = None,
    email_report_path: Path | None = None,
    notify_email: bool = False,
    gmail_client: GmailClient | None = None,
) -> dict[str, object]:
    """Execute the recruitment email monitoring and classification pipeline."""
    started_at = utc_now_iso()
    resolved_db = db_path or settings.db_path

    logger.info(
        "Email scan initialized (dry_run=%s, timezone=%s)",
        dry_run,
        settings.timezone,
    )

    if dry_run:
        return {
            "module": "email-scan",
            "status": "ok",
            "dry_run": True,
            "messages_processed": 0,
            "new_messages": 0,
            "email_sent": False,
            "errors": [],
        }

    client = gmail_client
    if client is None:
        creds = GmailCredentials.from_env()
        if creds is None:
            logger.warning(
                "Gmail OAuth credentials are not configured; skipping live email scan."
            )
            return {
                "module": "email-scan",
                "status": "skipped",
                "dry_run": False,
                "messages_processed": 0,
                "new_messages": 0,
                "email_sent": False,
                "errors": ["Gmail OAuth credentials not configured"],
            }
        client = GmailClient(creds)

    errors: list[str] = []
    processed_count = 0
    new_count = 0
    email_sent = False

    with SQLiteStore(resolved_db) as store:
        known_employers = store.get_known_employers()
        try:
            message_ids = client.list_message_ids()
        except Exception as exc:
            error_msg = f"Gmail list_message_ids failed: {exc}"
            errors.append(error_msg)
            logger.error(error_msg)
            message_ids = []

        for msg_id in message_ids:
            if store.is_email_processed(msg_id):
                continue
            try:
                raw_msg = client.get_message(msg_id)
                update = classify_email(raw_msg, known_employers=known_employers)
                inserted = store.record_processed_email(update)
                processed_count += 1
                if inserted:
                    new_count += 1
            except Exception as exc:
                error_msg = f"Failed to process message {msg_id}: {exc}"
                errors.append(error_msg)
                logger.error(error_msg)

        pending_updates = store.get_pending_email_updates()
        report_date = started_at[:10]
        report_md = format_email_report_markdown(pending_updates, report_date=report_date)

        if notify_email and pending_updates:
            actionable_updates = [
                item
                for item in pending_updates
                if item.get("classification") != EmailCategory.OTHER.value
            ]
            other_ids = [
                str(item["message_id"])
                for item in pending_updates
                if item.get("classification") == EmailCategory.OTHER.value
            ]
            if other_ids:
                store.mark_emails_notified(other_ids, status="Skipped")

            if not actionable_updates:
                logger.info(
                    "Skipping recruitment email alert: all %d pending message(s) classified as Other.",
                    len(pending_updates),
                )
            else:
                recipient = get_recipient_email_from_env()
                if recipient:
                    try:
                        actionable_md = format_email_report_markdown(
                            actionable_updates, report_date=report_date
                        )
                        html_body = render_email_updates_html(
                            actionable_updates, report_date=report_date
                        )
                        send_gmail_report(
                            gmail_client=client,
                            recipient=recipient,
                            subject=f"Job Radar Recruitment Update — {report_date} ({len(actionable_updates)} new)",
                            html_body=html_body,
                            text_body=actionable_md,
                        )
                        store.mark_emails_notified(
                            [str(item["message_id"]) for item in actionable_updates]
                        )
                        email_sent = True
                        logger.info(
                            "Sent recruitment update email (%d message(s)).",
                            len(actionable_updates),
                        )
                    except Exception as exc:
                        error_msg = f"Failed to send recruitment update email: {exc}"
                        errors.append(error_msg)
                        logger.error(error_msg)
                else:
                    logger.warning(
                        "Email notification requested but GMAIL_RECIPIENT_EMAIL is not configured."
                    )

        finished_at = utc_now_iso()
        run_status = "ok" if not errors else "partial"
        store.record_scan_run(
            workflow_name="daily_email_scan",
            started_at=started_at,
            finished_at=finished_at,
            status=run_status,
            sources_attempted=1,
            sources_succeeded=0 if errors and processed_count == 0 else 1,
            jobs_found=new_count,
            errors=errors,
        )

    if email_report_path is not None:
        email_report_path.parent.mkdir(parents=True, exist_ok=True)
        email_report_path.write_text(report_md, encoding="utf-8")
        logger.info(
            "Saved email summary report (%d update(s)) to %s",
            len(pending_updates),
            email_report_path,
        )

    return {
        "module": "email-scan",
        "status": run_status,
        "dry_run": False,
        "messages_processed": processed_count,
        "new_messages": new_count,
        "email_sent": email_sent,
        "errors": errors,
    }


def run_gemini_scan(
    settings: AppSettings,
    dry_run: bool = False,
    feed_output_path: Path | None = None,
    feed_days: int = 30,
    gemini_scanner: GeminiScanner | None = None,
    verify_links: bool = True,
    max_results: int = DEFAULT_MAX_RESULTS,
    min_score: int | None = None,
) -> dict[str, object]:
    """Execute the Gemini API + Google Search Grounding job scan and export v1 JSON feed."""
    roles_count = len(settings.preferences.get("target_roles", []))
    logger.info(
        "Gemini scan initialized (dry_run=%s, target_roles=%d, feed_days=%d, timezone=%s)",
        dry_run,
        roles_count,
        feed_days,
        settings.timezone,
    )

    if dry_run:
        _ = build_search_prompt(settings.preferences, max_results=max_results)
        return {
            "module": "gemini-scan",
            "status": "ok",
            "dry_run": True,
            "raw_found": 0,
            "accepted": 0,
            "feed_exported": 0,
            "errors": [],
        }

    scanner = gemini_scanner or GeminiScanner.from_env()
    if scanner is None:
        logger.warning("GEMINI_API_KEY is not configured; skipping live Gemini scan.")
        return {
            "module": "gemini-scan",
            "status": "skipped",
            "dry_run": False,
            "raw_found": 0,
            "accepted": 0,
            "feed_exported": 0,
            "errors": ["GEMINI_API_KEY not configured"],
        }

    errors: list[str] = []
    try:
        raw_jobs = scanner.fetch_raw_jobs(settings.preferences, max_results=max_results)
    except Exception as exc:
        error_msg = f"Gemini scan request failed: {exc}"
        errors.append(error_msg)
        logger.error(error_msg)
        return {
            "module": "gemini-scan",
            "status": "error",
            "dry_run": False,
            "raw_found": 0,
            "accepted": 0,
            "feed_exported": 0,
            "errors": errors,
        }

    new_items, stats = process_gemini_jobs(
        raw_jobs,
        settings.preferences,
        verify_links=verify_links,
        session=scanner.session,
        min_score=min_score,
    )

    feed_exported = 0
    if feed_output_path is not None:
        existing_items = load_existing_feed_items(feed_output_path)
        merged_items = merge_and_prune_feed_items(
            existing_items,
            new_items,
            max_age_days=feed_days,
        )
        payload = export_gemini_feed(merged_items, feed_output_path)
        feed_exported = len(payload["items"])

    logger.info(
        "Gemini scan finished (raw=%d, accepted=%d, dropped_links=%d, dropped_ineligible=%d, dropped_low_score=%d, feed_exported=%d)",
        stats["raw_count"],
        stats["accepted"],
        stats["dropped_links"],
        stats["dropped_ineligible"],
        stats["dropped_low_score"],
        feed_exported,
    )

    return {
        "module": "gemini-scan",
        "status": "ok",
        "dry_run": False,
        "raw_found": stats["raw_count"],
        "accepted": stats["accepted"],
        "feed_exported": feed_exported,
        "errors": errors,
    }


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="job-radar",
        description="Automated daily job scanner and recruitment email monitor.",
    )
    parser.add_argument(
        "--mode",
        choices=("job-scan", "email-scan", "gemini-scan", "all"),
        default="all",
        help="Pipeline module to execute (job-scan, email-scan, and gemini-scan run independently).",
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
        "--feed-output",
        type=Path,
        default=None,
        help="Optional Job Tracker v1 JSON feed output path (last --feed-days days).",
    )
    parser.add_argument(
        "--feed-days",
        type=int,
        default=30,
        help="Retention window in days for --feed-output (default: 30).",
    )
    parser.add_argument(
        "--email-report",
        type=Path,
        default=None,
        help="Optional Markdown report output path for recruitment email updates.",
    )
    parser.add_argument(
        "--notify-email",
        action="store_true",
        help="Send HTML summary reports via Gmail API when new results exist.",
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
                feed_output_path=args.feed_output,
                feed_days=args.feed_days,
                notify_email=args.notify_email,
            )
        )
    if args.mode in ("email-scan", "all"):
        results.append(
            run_email_scan(
                settings,
                dry_run=args.dry_run,
                db_path=args.db,
                email_report_path=args.email_report,
                notify_email=args.notify_email,
            )
        )

    if args.mode == "gemini-scan":
        results.append(
            run_gemini_scan(
                settings,
                dry_run=args.dry_run,
                feed_output_path=args.feed_output,
                feed_days=args.feed_days,
            )
        )

    failed = [result for result in results if result.get("status") == "error"]
    if failed:
        logger.error(
            "One or more module runs failed: %s",
            ", ".join(str(result.get("module")) for result in failed),
        )
        return 1

    logger.info("Completed %d module run(s) successfully.", len(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
