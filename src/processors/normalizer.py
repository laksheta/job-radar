"""Normalization helpers for collected job vacancies."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from src.models import JobListing

TRACKING_QUERY_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "mc_cid",
        "mc_eid",
        "ref",
        "gh_src",
        "lever-source",
        "lever-origin",
    }
)

COUNTRY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Indonesia", ("indonesia", "jakarta", "bandung", "surabaya", "tangerang", "bekasi", "depok", "bogor", "batam")),
    ("Malaysia", ("malaysia", "kuala lumpur", "penang", "selangor", "johor", "cyberjaya", "petaling jaya")),
    ("Singapore", ("singapore",)),
    ("Vietnam", ("vietnam", "ho chi minh", "hanoi", "da nang")),
    ("Thailand", ("thailand", "bangkok", "chiang mai", "rayong")),
    ("Brunei", ("brunei", "bandar seri begawan")),
    ("Japan", ("japan", "tokyo", "osaka", "yokohama")),
    ("Germany", ("germany", "munich", "berlin", "stuttgart", "frankfurt")),
    ("United States", ("united states", "usa", "u.s.", "california", "texas", "new york")),
    ("United Kingdom", ("united kingdom", "uk", "london", "manchester", "cambridge")),
)

WHITESPACE_RE = re.compile(r"\s+")


class _HTMLTextExtractor(HTMLParser):
    """Strip HTML tags cleanly while preserving word boundaries."""

    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []

    def handle_data(self, data: str) -> None:
        self._chunks.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"}:
            self._chunks.append(" ")

    def get_text(self) -> str:
        return "".join(self._chunks)


def clean_text(raw: str | None) -> str:
    """Decode HTML entities, strip HTML tags, and collapse whitespace."""
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    parser = _HTMLTextExtractor()
    parser.feed(unescaped)
    parser.close()
    return WHITESPACE_RE.sub(" ", parser.get_text()).strip()


def normalize_url(url: str) -> str:
    """Remove known tracking query parameters and normalize scheme/host casing."""
    stripped = url.strip()
    if not stripped:
        return ""
    parts = urlsplit(stripped)
    filtered_query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in TRACKING_QUERY_PARAMS
    ]
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path,
            urlencode(filtered_query, doseq=True),
            "",
        )
    )


def normalize_date(raw_date: str | int | float | None) -> str | None:
    """Normalize ISO-8601, RFC-2822, or Unix epoch timestamps to YYYY-MM-DD."""
    if raw_date is None or raw_date == "":
        return None

    if isinstance(raw_date, (int, float)):
        # Lever returns epoch milliseconds; handle both seconds and milliseconds.
        timestamp = raw_date / 1000.0 if raw_date > 1e11 else float(raw_date)
        return datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat()

    text = str(raw_date).strip()
    if not text:
        return None

    # ISO-8601 (handle trailing Z)
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        return datetime.fromisoformat(iso_candidate).date().isoformat()
    except ValueError:
        pass

    # RFC-2822 (common in RSS pubDate)
    try:
        return parsedate_to_datetime(text).date().isoformat()
    except (TypeError, ValueError):
        pass

    # Fallback: leading YYYY-MM-DD prefix
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", text)
    if match:
        return match.group(1)

    return None


def infer_country(location: str, explicit_country: str | None = None) -> str:
    """Infer country name from an explicit value or normalized location text."""
    if explicit_country and explicit_country.strip():
        return clean_text(explicit_country)

    lowered = location.lower()
    for country, keywords in COUNTRY_PATTERNS:
        if any(keyword in lowered for keyword in keywords):
            return country

    if "remote" in lowered:
        return "Remote"
    return "Unknown"


def normalize_job(job: JobListing) -> JobListing:
    """Return a normalized copy of a JobListing without discarding key fields."""
    cleaned_location = clean_text(job.location) or "Unknown"
    return JobListing(
        title=clean_text(job.title),
        company=clean_text(job.company) or "Unknown",
        location=cleaned_location,
        country=infer_country(cleaned_location, job.country if job.country != "Unknown" else None),
        description=clean_text(job.description),
        url=normalize_url(job.url),
        source=clean_text(job.source),
        date_posted=normalize_date(job.date_posted),
        source_job_id=job.source_job_id.strip() if job.source_job_id else None,
        visa_sponsorship=job.visa_sponsorship,
        status=job.status,
        collected_at=job.collected_at,
    )
