"""Normalized domain models for Job Radar."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum


class VisaSponsorshipStatus(StrEnum):
    """Explicit visa sponsorship states; never infer sponsorship when unstated."""

    CONFIRMED = "Confirmed"
    NOT_STATED = "Not stated"
    NOT_AVAILABLE_OR_UNCLEAR = "Not available/unclear"


class VacancyStatus(StrEnum):
    """Lifecycle status of a tracked vacancy."""

    NEW = "New"
    PREVIOUSLY_REPORTED = "Previously reported"
    APPLIED = "Applied"
    SAVED = "Saved"
    CLOSED = "Closed"
    EXPIRED = "Expired"
    UNAVAILABLE = "Unavailable / could not verify"


class EmailCategory(StrEnum):
    """Classification categories for recruitment emails."""

    INTERVIEW = "Interview"
    ASSESSMENT = "Assessment"
    REJECTION = "Rejection"
    PROGRESS = "Progress"
    RECRUITER = "Recruiter"
    OTHER = "Other"


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class JobListing:
    """Normalized vacancy schema returned by all job collectors."""

    title: str
    company: str
    location: str
    country: str
    description: str
    url: str
    source: str
    date_posted: str | None = None
    source_job_id: str | None = None
    visa_sponsorship: VisaSponsorshipStatus = VisaSponsorshipStatus.NOT_STATED
    status: VacancyStatus = VacancyStatus.NEW
    collected_at: str = field(default_factory=utc_now_iso)


@dataclass(slots=True)
class EmailUpdate:
    """Minimal recruitment email metadata stored for classification and alerts."""

    message_id: str
    sender: str
    subject: str
    received_at: str
    classification: EmailCategory = EmailCategory.OTHER
    employer: str | None = None
    processed_at: str = field(default_factory=utc_now_iso)
    notification_status: str = "Pending"
