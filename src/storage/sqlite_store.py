"""SQLite persistence layer compatible with job-radar-database/app/schema.sql."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.models import EmailUpdate, JobListing, VacancyStatus, utc_now_iso
from src.processors.job_scorer import JobEvaluation

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS jobs (
    job_id            INTEGER PRIMARY KEY,
    source            TEXT NOT NULL,
    source_job_id     TEXT,
    title             TEXT NOT NULL,
    company           TEXT NOT NULL,
    location          TEXT,
    country           TEXT,
    description       TEXT,
    url               TEXT NOT NULL,
    date_posted       TEXT,
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    score             INTEGER CHECK (score BETWEEN 0 AND 100),
    match_category    TEXT,
    visa_sponsorship  TEXT NOT NULL DEFAULT 'Not stated'
                      CHECK (visa_sponsorship IN ('Confirmed','Not stated','Not available/unclear')),
    eligibility_notes TEXT,
    status            TEXT NOT NULL DEFAULT 'New'
                      CHECK (status IN ('New','Previously reported','Applied','Saved',
                                        'Closed','Expired','Unavailable / could not verify')),
    UNIQUE (source, source_job_id),
    UNIQUE (url)
);

CREATE TABLE IF NOT EXISTS applications (
    application_id     INTEGER PRIMARY KEY,
    job_id             INTEGER NOT NULL REFERENCES jobs(job_id) ON DELETE CASCADE,
    application_date   TEXT,
    application_status TEXT NOT NULL,
    notes              TEXT,
    last_updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processed_emails (
    message_id          TEXT PRIMARY KEY,
    sender              TEXT NOT NULL,
    subject             TEXT NOT NULL,
    received_at         TEXT NOT NULL,
    classification      TEXT NOT NULL DEFAULT 'Other'
                        CHECK (classification IN ('Interview','Assessment','Rejection',
                                                  'Progress','Recruiter','Other')),
    employer            TEXT,
    processed_at        TEXT NOT NULL,
    notification_status TEXT NOT NULL DEFAULT 'Pending'
);

CREATE TABLE IF NOT EXISTS scan_runs (
    run_id            INTEGER PRIMARY KEY,
    workflow_name     TEXT NOT NULL,
    started_at        TEXT NOT NULL,
    finished_at       TEXT,
    status            TEXT NOT NULL,
    sources_attempted INTEGER NOT NULL DEFAULT 0,
    sources_succeeded INTEGER NOT NULL DEFAULT 0,
    jobs_found        INTEGER NOT NULL DEFAULT 0,
    errors            TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_applications_job ON applications(job_id);
"""


@dataclass(slots=True)
class UpsertResult:
    """Outcome of persisting a normalized and evaluated vacancy."""

    job_id: int
    is_new: bool
    status: str


class SQLiteStore:
    """SQLite storage manager for vacancies, emails, and scan run logs."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> SQLiteStore:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def _find_existing_job(self, job: JobListing) -> sqlite3.Row | None:
        cursor = self.conn.cursor()
        row = cursor.execute(
            "SELECT job_id, status, first_seen_at FROM jobs WHERE url = ?",
            (job.url,),
        ).fetchone()
        if row is not None:
            return row

        if job.source_job_id:
            row = cursor.execute(
                "SELECT job_id, status, first_seen_at FROM jobs WHERE source = ? AND source_job_id = ?",
                (job.source, job.source_job_id),
            ).fetchone()
            if row is not None:
                return row

        return cursor.execute(
            """
            SELECT job_id, status, first_seen_at
            FROM jobs
            WHERE lower(company) = lower(?)
              AND lower(title) = lower(?)
              AND lower(COALESCE(location, '')) = lower(?)
            """,
            (job.company, job.title, job.location),
        ).fetchone()

    def upsert_job(self, job: JobListing, evaluation: JobEvaluation) -> UpsertResult:
        """Insert a new vacancy or update an existing one without resetting status."""
        now = utc_now_iso()
        existing = self._find_existing_job(job)

        if existing is not None:
            job_id = int(existing["job_id"])
            self.conn.execute(
                """
                UPDATE jobs
                SET title = ?,
                    company = ?,
                    location = ?,
                    country = ?,
                    description = ?,
                    date_posted = COALESCE(?, date_posted),
                    last_seen_at = ?,
                    score = ?,
                    match_category = ?,
                    visa_sponsorship = ?,
                    eligibility_notes = ?
                WHERE job_id = ?
                """,
                (
                    job.title,
                    job.company,
                    job.location,
                    job.country,
                    job.description,
                    job.date_posted,
                    now,
                    evaluation.score,
                    evaluation.match_category,
                    evaluation.visa_sponsorship.value,
                    evaluation.eligibility_notes,
                    job_id,
                ),
            )
            self.conn.commit()
            return UpsertResult(job_id=job_id, is_new=False, status=str(existing["status"]))

        cursor = self.conn.execute(
            """
            INSERT INTO jobs (
                source, source_job_id, title, company, location, country,
                description, url, date_posted, first_seen_at, last_seen_at,
                score, match_category, visa_sponsorship, eligibility_notes, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job.source,
                job.source_job_id,
                job.title,
                job.company,
                job.location,
                job.country,
                job.description,
                job.url,
                job.date_posted,
                now,
                now,
                evaluation.score,
                evaluation.match_category,
                evaluation.visa_sponsorship.value,
                evaluation.eligibility_notes,
                VacancyStatus.NEW.value,
            ),
        )
        self.conn.commit()
        assert cursor.lastrowid is not None
        return UpsertResult(
            job_id=int(cursor.lastrowid),
            is_new=True,
            status=VacancyStatus.NEW.value,
        )

    def get_new_shortlisted_jobs(self, min_score: int = 55) -> list[dict[str, Any]]:
        """Return newly discovered jobs meeting the minimum score threshold."""
        rows = self.conn.execute(
            """
            SELECT job_id, source, title, company, location, country, url,
                   date_posted, first_seen_at, score, match_category,
                   visa_sponsorship, eligibility_notes, status
            FROM jobs
            WHERE status = 'New' AND score >= ?
            ORDER BY score DESC, first_seen_at DESC
            """,
            (min_score,),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_recent_shortlisted_jobs(
        self,
        min_score: int = 55,
        days: int = 30,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Return active shortlisted jobs seen within the last `days` days for feed export."""
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)
        cutoff_iso = (ref_now - timedelta(days=max(1, days))).isoformat()

        rows = self.conn.execute(
            """
            SELECT job_id, source, source_job_id, title, company, location, country,
                   description, url, date_posted, first_seen_at, last_seen_at,
                   score, match_category, visa_sponsorship, eligibility_notes, status
            FROM jobs
            WHERE score >= ?
              AND last_seen_at >= ?
              AND status NOT IN ('Closed', 'Expired', 'Unavailable / could not verify')
            ORDER BY score DESC, last_seen_at DESC, job_id DESC
            """,
            (min_score, cutoff_iso),
        ).fetchall()
        return [dict(row) for row in rows]

    def mark_jobs_reported(self, job_ids: list[int]) -> int:
        """Mark newly reported jobs as 'Previously reported' to prevent duplicate alerts."""
        if not job_ids:
            return 0
        placeholders = ",".join("?" for _ in job_ids)
        cursor = self.conn.execute(
            f"""
            UPDATE jobs
            SET status = ?
            WHERE status = ? AND job_id IN ({placeholders})
            """,
            [VacancyStatus.PREVIOUSLY_REPORTED.value, VacancyStatus.NEW.value, *job_ids],
        )
        self.conn.commit()
        return cursor.rowcount

    def record_scan_run(
        self,
        workflow_name: str,
        started_at: str,
        finished_at: str,
        status: str,
        sources_attempted: int,
        sources_succeeded: int,
        jobs_found: int,
        errors: list[str] | None = None,
    ) -> int:
        """Record an execution summary row in scan_runs."""
        error_text = json.dumps(errors) if errors else None
        cursor = self.conn.execute(
            """
            INSERT INTO scan_runs (
                workflow_name, started_at, finished_at, status,
                sources_attempted, sources_succeeded, jobs_found, errors
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                workflow_name,
                started_at,
                finished_at,
                status,
                sources_attempted,
                sources_succeeded,
                jobs_found,
                error_text,
            ),
        )
        self.conn.commit()
        assert cursor.lastrowid is not None
        return int(cursor.lastrowid)

    def get_known_employers(self) -> list[str]:
        """Return distinct employer names recorded in the jobs table."""
        rows = self.conn.execute(
            "SELECT DISTINCT company FROM jobs WHERE company IS NOT NULL AND company != 'Unknown'"
        ).fetchall()
        return [str(row["company"]) for row in rows]

    def is_email_processed(self, message_id: str) -> bool:
        """Return True if a Gmail message ID has already been recorded."""
        row = self.conn.execute(
            "SELECT 1 FROM processed_emails WHERE message_id = ?",
            (message_id,),
        ).fetchone()
        return row is not None

    def record_processed_email(self, update: EmailUpdate) -> bool:
        """Persist minimal email metadata idempotently; returns True if newly inserted."""
        cursor = self.conn.execute(
            """
            INSERT OR IGNORE INTO processed_emails (
                message_id, sender, subject, received_at,
                classification, employer, processed_at, notification_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                update.message_id,
                update.sender,
                update.subject,
                update.received_at,
                update.classification.value,
                update.employer,
                update.processed_at,
                update.notification_status,
            ),
        )
        self.conn.commit()
        return cursor.rowcount > 0

    def get_pending_email_updates(self) -> list[dict[str, Any]]:
        """Return processed recruitment emails that have not been notified yet."""
        rows = self.conn.execute(
            """
            SELECT message_id, sender, subject, received_at,
                   classification, employer, processed_at, notification_status
            FROM processed_emails
            WHERE notification_status = 'Pending'
            ORDER BY processed_at DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def mark_emails_notified(self, message_ids: list[str], status: str = "Sent") -> int:
        """Update notification_status for processed emails to prevent duplicate alerts."""
        if not message_ids:
            return 0
        placeholders = ",".join("?" for _ in message_ids)
        cursor = self.conn.execute(
            f"""
            UPDATE processed_emails
            SET notification_status = ?
            WHERE message_id IN ({placeholders})
            """,
            [status, *message_ids],
        )
        self.conn.commit()
        return cursor.rowcount

