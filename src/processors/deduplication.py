"""Stable fingerprinting and in-batch deduplication for vacancies."""

from __future__ import annotations

import hashlib
from typing import Iterable

from src.models import JobListing
from src.processors.normalizer import clean_text, normalize_url


def build_job_fingerprint(job: JobListing) -> str:
    """Create a stable SHA-256 fingerprint from normalized employer, title, location, and URL."""
    parts = (
        clean_text(job.company).lower(),
        clean_text(job.title).lower(),
        clean_text(job.location).lower(),
        normalize_url(job.url).lower(),
    )
    payload = "|".join(parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def deduplicate_jobs(jobs: Iterable[JobListing]) -> list[JobListing]:
    """Deduplicate jobs within a collection run by URL, source ID, or fingerprint."""
    seen_urls: set[str] = set()
    seen_source_ids: set[tuple[str, str]] = set()
    seen_fingerprints: set[str] = set()
    unique: list[JobListing] = []

    for job in jobs:
        norm_url = normalize_url(job.url).lower()
        source_key = (
            (job.source.lower(), job.source_job_id.strip().lower())
            if job.source_job_id
            else None
        )
        fingerprint = build_job_fingerprint(job)

        if norm_url and norm_url in seen_urls:
            continue
        if source_key and source_key in seen_source_ids:
            continue
        if fingerprint in seen_fingerprints:
            continue

        if norm_url:
            seen_urls.add(norm_url)
        if source_key:
            seen_source_ids.add(source_key)
        seen_fingerprints.add(fingerprint)
        unique.append(job)

    return unique
