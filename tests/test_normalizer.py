"""Unit tests for job normalization utilities."""

from __future__ import annotations

from src.models import JobListing, VisaSponsorshipStatus
from src.processors.normalizer import (
    clean_text,
    infer_country,
    normalize_date,
    normalize_job,
    normalize_url,
)


def test_clean_text_strips_html_and_normalizes_whitespace() -> None:
    raw = "<p>Power&nbsp;Electronics&amp;Control</p><ul><li>PLECS</li><li>STM32</li></ul>"
    assert clean_text(raw) == "Power Electronics&Control PLECS STM32"


def test_normalize_url_removes_tracking_params_but_preserves_job_params() -> None:
    url = (
        "HTTPS://Example.COM/careers/job?id=42&utm_source=linkedin"
        "&utm_medium=social&gh_src=abc123&team=power"
    )
    assert normalize_url(url) == "https://example.com/careers/job?id=42&team=power"


def test_normalize_date_supports_iso_rfc2822_and_epoch_ms() -> None:
    assert normalize_date("2026-12-28T09:15:00Z") == "2026-12-28"
    assert normalize_date("Mon, 28 Dec 2026 02:00:00 +0000") == "2026-12-28"
    # 2026-12-28T00:00:00Z in milliseconds
    assert normalize_date(1798416000000) == "2026-12-28"
    assert normalize_date("") is None


def test_infer_country_handles_sea_and_remote_locations() -> None:
    assert infer_country("Greater Jakarta, ID") == "Indonesia"
    assert infer_country("Penang, Malaysia") == "Malaysia"
    assert infer_country("Singapore") == "Singapore"
    assert infer_country("Ho Chi Minh City") == "Vietnam"
    assert infer_country("Remote - APAC") == "Remote"
    assert infer_country("Unknown") == "Unknown"


def test_normalize_job_preserves_not_stated_visa_sponsorship() -> None:
    raw_job = JobListing(
        title="  Power Electronics Engineer  ",
        company="  Delta Power  ",
        location="Kuala Lumpur",
        country="Unknown",
        description="<div>DAB converter &amp; Typhoon HIL</div>",
        url="https://jobs.example.com/1?utm_campaign=daily",
        source="Company Careers",
        date_posted="2026-12-28T04:00:00Z",
    )

    normalized = normalize_job(raw_job)

    assert normalized.title == "Power Electronics Engineer"
    assert normalized.company == "Delta Power"
    assert normalized.country == "Malaysia"
    assert normalized.description == "DAB converter & Typhoon HIL"
    assert normalized.url == "https://jobs.example.com/1"
    assert normalized.date_posted == "2026-12-28"
    assert normalized.visa_sponsorship is VisaSponsorshipStatus.NOT_STATED
