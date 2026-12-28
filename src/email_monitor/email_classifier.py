"""Context-aware recruitment email classifier that ignores quoted thread noise."""

from __future__ import annotations

import re
from email.utils import parseaddr
from typing import Sequence

from src.email_monitor.gmail_client import RawEmailMessage
from src.models import EmailCategory, EmailUpdate
from src.processors.normalizer import normalize_date

QUOTED_THREAD_MARKERS = (
    re.compile(r"^on .+ wrote:\s*$", re.I),
    re.compile(r"^-{2,}\s*original message\s*-{2,}$", re.I),
    re.compile(r"^-{2,}\s*forwarded message\s*-{2,}$", re.I),
    re.compile(r"^from:\s+.+$", re.I),
)

NEWSLETTER_SIGNALS = (
    "weekly digest",
    "top articles",
    "newsletter",
    "recommended reading",
    "daily digest",
    "blog post",
    "webinar invitation",
    "marketing update",
)

GENERIC_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "hotmail.com",
        "yahoo.com",
        "icloud.com",
        "proton.me",
        "protonmail.com",
        "linkedin.com",
        "indeed.com",
        "greenhouse.io",
        "lever.co",
        "myworkday.com",
        "workday.com",
        "ashbyhq.com",
        "smartrecruiters.com",
        "icims.com",
    }
)

CATEGORY_PATTERNS: tuple[tuple[EmailCategory, tuple[re.Pattern[str], ...]], ...] = (
    (
        EmailCategory.INTERVIEW,
        (
            re.compile(r"\binterview (?:invitation|invite|schedule|scheduled|confirmation|slot)\b", re.I),
            re.compile(r"\binvite you (?:to|for) an? (?:technical |hr |panel |final )?interview\b", re.I),
            re.compile(r"\bschedule (?:your |an? )?interview\b", re.I),
            re.compile(r"\binterview with\b", re.I),
        ),
    ),
    (
        EmailCategory.ASSESSMENT,
        (
            re.compile(r"\b(?:technical|coding|online|cognitive|engineering) (?:assessment|test|challenge)\b", re.I),
            re.compile(r"\btake[- ]home (?:assignment|test|exercise)\b", re.I),
            re.compile(r"\bhackerrank\b|\bcodility\b|\bhirevue\b|\btestgorilla\b", re.I),
            re.compile(r"\bcomplete (?:the |your )?assessment\b", re.I),
        ),
    ),
    (
        EmailCategory.REJECTION,
        (
            re.compile(r"\bunfortunately\b.*\b(?:not|unable|other candidates|moving forward)\b", re.I | re.S),
            re.compile(r"\bnot (?:be )?moving forward with your application\b", re.I),
            re.compile(r"\bapplication (?:was )?unsuccessful\b", re.I),
            re.compile(r"\bdecided to pursue other candidates\b", re.I),
            re.compile(r"\bregret to inform you\b", re.I),
        ),
    ),
    (
        EmailCategory.PROGRESS,
        (
            re.compile(r"\bshortlisted\b", re.I),
            re.compile(r"\bmoved? (?:you )?(?:to|forward to) the next stage\b", re.I),
            re.compile(r"\bnext step(?:s)? in (?:our|the) (?:hiring|recruitment) process\b", re.I),
            re.compile(r"\bapplication (?:has been )?(?:received|under review)\b", re.I),
        ),
    ),
    (
        EmailCategory.RECRUITER,
        (
            re.compile(r"\brecruiter\b|\btalent acquisition\b", re.I),
            re.compile(r"\breaching out (?:about|regarding) (?:a|an|the) (?:role|position|opportunity)\b", re.I),
            re.compile(r"\bopen (?:role|position) (?:for|as)\b", re.I),
        ),
    ),
)

SUBJECT_EMPLOYER_PATTERNS = (
    re.compile(r"\b(?:with|at|from)\s+([A-Z][A-Za-z0-9&.\- ]{1,40})"),
)


def strip_quoted_replies(body: str) -> str:
    """Remove quoted previous messages so old thread text does not trigger false positives."""
    kept_lines: list[str] = []
    for raw_line in body.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith(">"):
            continue
        if any(marker.match(stripped) for marker in QUOTED_THREAD_MARKERS):
            break
        kept_lines.append(raw_line)
    return "\n".join(kept_lines).strip()


def is_generic_newsletter(subject: str, clean_body: str) -> bool:
    """Detect generic newsletters or digest articles that are not personal updates."""
    text = f"{subject} {clean_body}".lower()
    has_newsletter_signal = any(sig in text for sig in NEWSLETTER_SIGNALS)
    has_personal_application_cue = any(
        cue in text
        for cue in (
            "your application",
            "interview invitation",
            "schedule your interview",
            "technical assessment",
            "shortlisted",
            "talent acquisition",
        )
    )
    return has_newsletter_signal and not has_personal_application_cue


def extract_employer(
    sender: str,
    subject: str,
    known_employers: Sequence[str] = (),
) -> str | None:
    """Infer employer name from known records, sender domain, or subject."""
    combined_lower = f"{sender} {subject}".lower()
    for employer in known_employers:
        if employer and employer.lower() in combined_lower:
            return employer

    display_name, email_addr = parseaddr(sender)
    if "@" in email_addr:
        domain = email_addr.split("@", 1)[1].lower().strip()
        if domain and domain not in GENERIC_EMAIL_DOMAINS:
            # Take the second-level domain label (e.g. jobs.voltlab.com -> Voltlab)
            labels = [part for part in domain.split(".") if part]
            if len(labels) >= 2:
                org = labels[-2]
                if org not in {"mail", "email", "careers", "jobs", "notifications", "noreply"}:
                    return org.capitalize()

    if display_name:
        cleaned_name = re.sub(
            r"\b(recruiting|recruitment|careers|talent|hr|team|no[- ]?reply)\b",
            "",
            display_name,
            flags=re.I,
        ).strip(" -|")
        if cleaned_name:
            return cleaned_name

    for pattern in SUBJECT_EMPLOYER_PATTERNS:
        match = pattern.search(subject)
        if match:
            return match.group(1).strip(" -|:,.")

    return None


def classify_email(
    message: RawEmailMessage,
    known_employers: Sequence[str] = (),
) -> EmailUpdate:
    """Classify a recruitment email and return minimal metadata without the body."""
    clean_body = strip_quoted_replies(message.body_text)
    employer = extract_employer(message.sender, message.subject, known_employers)
    received_iso = normalize_date(message.received_at) or message.received_at or "Unknown"

    if is_generic_newsletter(message.subject, clean_body):
        return EmailUpdate(
            message_id=message.message_id,
            sender=message.sender,
            subject=message.subject,
            received_at=received_iso,
            classification=EmailCategory.OTHER,
            employer=employer,
        )

    combined = f"{message.subject}\n{clean_body}"
    category = EmailCategory.OTHER
    for candidate_category, patterns in CATEGORY_PATTERNS:
        if any(pattern.search(combined) for pattern in patterns):
            category = candidate_category
            break

    return EmailUpdate(
        message_id=message.message_id,
        sender=message.sender,
        subject=message.subject,
        received_at=received_iso,
        classification=category,
        employer=employer,
    )
