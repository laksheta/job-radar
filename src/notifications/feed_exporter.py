"""Export Job Radar vacancies to the Job Tracker v1 JSON feed contract."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

from src.models import VisaSponsorshipStatus

logger = logging.getLogger("job_radar")

FEED_VERSION = 1
DEFAULT_FEED_SOURCE = "job-radar"
MAX_DESCRIPTION_CHARS = 1000
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _safe_http_url(raw: Any) -> str:
    url = _clean_text(raw)
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return url
    return ""


def _format_location(location: Any, country: Any) -> str:
    loc = _clean_text(location)
    ctry = _clean_text(country)
    if loc and ctry:
        if ctry.lower() in loc.lower():
            return loc
        return f"{loc}, {ctry}"
    return loc or ctry


def _extract_date_yyyy_mm_dd(value: Any) -> str:
    text = _clean_text(value)
    match = _ISO_DATE_RE.match(text)
    return match.group(0) if match else ""


def _build_item_id(row: Mapping[str, Any]) -> str:
    source_job_id = _clean_text(row.get("source_job_id"))
    source = _clean_text(row.get("source"))
    if source_job_id:
        return f"{source}:{source_job_id}" if source else source_job_id
    job_id = row.get("job_id")
    if job_id is not None and str(job_id).strip():
        return f"job-radar-{job_id}"
    return ""


def _build_notes(row: Mapping[str, Any]) -> str:
    parts: list[str] = []
    match_category = _clean_text(row.get("match_category"))
    if match_category:
        parts.append(match_category)

    visa = _clean_text(row.get("visa_sponsorship"))
    if visa == VisaSponsorshipStatus.CONFIRMED.value:
        parts.append("Visa sponsorship: Confirmed")

    eligibility_notes = _clean_text(row.get("eligibility_notes"))
    if eligibility_notes:
        parts.append(eligibility_notes)

    return " · ".join(parts)


def _truncate_description(raw: Any, max_chars: int = MAX_DESCRIPTION_CHARS) -> str:
    text = _clean_text(raw)
    if not text or len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def build_feed_item(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """Map a SQLite job row to a Job Tracker v1 feed item, or None if invalid."""
    company = _clean_text(row.get("company"))
    role = _clean_text(row.get("title"))
    link = _safe_http_url(row.get("url"))

    if not company or not role or not link:
        return None

    item: dict[str, Any] = {}
    item_id = _build_item_id(row)
    if item_id:
        item["id"] = item_id

    item["company"] = company
    item["role"] = role
    item["link"] = link

    location = _format_location(row.get("location"), row.get("country"))
    if location:
        item["location"] = location

    posted = _extract_date_yyyy_mm_dd(row.get("date_posted")) or _extract_date_yyyy_mm_dd(
        row.get("first_seen_at")
    )
    if posted:
        item["posted"] = posted

    raw_score = row.get("score")
    if raw_score is not None and str(raw_score).strip() != "":
        try:
            item["score"] = int(raw_score)
        except (TypeError, ValueError):
            pass

    notes = _build_notes(row)
    if notes:
        item["notes"] = notes

    description = _truncate_description(row.get("description"))
    if description:
        item["description"] = description

    return item


def build_feed_payload(
    jobs: Sequence[Mapping[str, Any]],
    source: str = DEFAULT_FEED_SOURCE,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Build a complete Job Tracker v1 JSON feed payload from SQLite job rows."""
    timestamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    items: list[dict[str, Any]] = []
    for row in jobs:
        mapped = build_feed_item(row)
        if mapped is not None:
            items.append(mapped)

    return {
        "version": FEED_VERSION,
        "source": source,
        "generated_at": timestamp,
        "items": items,
    }


def export_feed_json(
    jobs: Sequence[Mapping[str, Any]],
    output_path: Path,
    source: str = DEFAULT_FEED_SOURCE,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Write a Job Tracker v1 JSON feed file and return the generated payload."""
    payload = build_feed_payload(jobs, source=source, generated_at=generated_at)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    logger.info("Exported %d job(s) to v1 feed %s", len(payload["items"]), output_path)
    return payload
