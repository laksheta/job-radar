"""Unit tests for eligibility filtering, rule-based scoring, deduplication, and reports."""

from __future__ import annotations

from pathlib import Path

from src.config import load_preferences
from src.models import JobListing, VisaSponsorshipStatus
from src.notifications.report_formatter import format_job_report_markdown
from src.processors.deduplication import build_job_fingerprint, deduplicate_jobs
from src.processors.job_filter import assess_eligibility, extract_visa_sponsorship
from src.processors.job_scorer import evaluate_job


def _sample_preferences() -> dict:
    return load_preferences(Path("config/example_preferences.json"))


def test_visa_sponsorship_extraction_never_guesses() -> None:
    assert (
        extract_visa_sponsorship("International applicants welcome to apply.")
        is VisaSponsorshipStatus.NOT_STATED
    )
    assert (
        extract_visa_sponsorship("Visa sponsorship available for qualified engineers.")
        is VisaSponsorshipStatus.CONFIRMED
    )
    assert (
        extract_visa_sponsorship("We are unable to sponsor work visas for this role.")
        is VisaSponsorshipStatus.NOT_AVAILABLE_OR_UNCLEAR
    )


def test_eligibility_excludes_high_experience_and_senior_titles() -> None:
    senior_job = JobListing(
        title="Principal Power Electronics Engineer",
        company="GridCorp",
        location="Singapore",
        country="Singapore",
        description="Lead DAB converter architecture. Minimum 8 years experience.",
        url="https://example.com/jobs/principal",
        source="Company Careers",
    )
    assessment = assess_eligibility(senior_job, max_required_years=3)
    assert assessment.eligible is False
    assert assessment.exclusion_reason is not None

    senior_staff_job = JobListing(
        title="Senior Staff Power Electronics Control Firmware Engineer",
        company="ChargePoint",
        location="US-CA-Campbell",
        country="United States",
        description="Lead converter control firmware architecture.",
        url="https://example.com/jobs/senior-staff",
        source="Greenhouse:ChargePoint",
    )
    assert assess_eligibility(senior_staff_job, max_required_years=3).eligible is False

    mid_exp_job = JobListing(
        title="Power Electronics Engineer",
        company="GridCorp",
        location="Malaysia",
        country="Malaysia",
        description="At least 6 years of power electronics design experience.",
        url="https://example.com/jobs/6yrs",
        source="Company Careers",
    )
    assessment_exp = assess_eligibility(mid_exp_job, max_required_years=3)
    assert assessment_exp.eligible is False
    assert assessment_exp.min_years_experience == 6


def test_rule_based_scorer_ranks_high_fit_role_as_excellent() -> None:
    prefs = _sample_preferences()
    strong_job = JobListing(
        title="Power Electronics & HIL Validation Engineer",
        company="VoltLab",
        location="Jakarta, Indonesia",
        country="Indonesia",
        description=(
            "Fresh graduate Electrical Engineering (B.Eng) welcome. Work on Dual Active Bridge "
            "(DAB) power conversion, converter control systems, PLECS simulation, Typhoon HIL "
            "hardware-in-the-loop validation, and STM32 embedded C firmware."
        ),
        url="https://example.com/jobs/dab-hil",
        source="Greenhouse:VoltLab",
    )

    evaluation = evaluate_job(strong_job, prefs)
    assert evaluation.eligible is True
    assert evaluation.score >= 85
    assert evaluation.match_category == "Excellent match"
    assert evaluation.visa_sponsorship is VisaSponsorshipStatus.NOT_STATED
    assert sum(evaluation.breakdown.values()) == evaluation.score


def test_rule_based_scorer_ranks_unrelated_role_low() -> None:
    prefs = _sample_preferences()
    unrelated_job = JobListing(
        title="Marketing Copywriter",
        company="BrandCo",
        location="Unknown",
        country="Unknown",
        description="Write social media campaigns and newsletter copy.",
        url="https://example.com/jobs/marketing",
        source="RSS Feed",
    )

    evaluation = evaluate_job(unrelated_job, prefs)
    assert evaluation.score < 55
    assert evaluation.match_category == "Low match"


def test_deduplicate_jobs_removes_tracking_url_and_source_duplicates() -> None:
    job_a = JobListing(
        title="Firmware Engineer",
        company="Acme",
        location="Penang",
        country="Malaysia",
        description="STM32 firmware",
        url="https://example.com/jobs/1?utm_source=linkedin",
        source="RSS",
        source_job_id="id-1",
    )
    job_b = JobListing(
        title="Firmware Engineer",
        company="Acme",
        location="Penang",
        country="Malaysia",
        description="STM32 firmware",
        url="https://example.com/jobs/1?gh_src=board",
        source="RSS",
        source_job_id="id-1",
    )

    assert build_job_fingerprint(job_a) == build_job_fingerprint(job_b)
    deduped = deduplicate_jobs([job_a, job_b])
    assert len(deduped) == 1


def test_report_formatter_renders_preferred_table_and_details() -> None:
    report = format_job_report_markdown(
        [
            {
                "status": "New",
                "date_posted": "2026-12-28",
                "title": "Power Electronics Engineer",
                "company": "Example A",
                "location": "Malaysia",
                "score": 92,
                "match_category": "Excellent match",
                "url": "https://example.com/apply/1",
                "visa_sponsorship": "Not stated",
                "eligibility_notes": "Fresh-graduate friendly",
                "source": "Greenhouse:Example A",
            }
        ],
        report_date="2026-12-28",
    )

    assert "| No. | Status | Date | Role | Employer | Location | CV Fit | Link |" in report
    assert "| 1 | New | 28 Dec | Power Electronics Engineer | Example A | Malaysia | 92 | [Apply](https://example.com/apply/1) |" in report
    assert "**Visa sponsorship:** Not stated" in report
