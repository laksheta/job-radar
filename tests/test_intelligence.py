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
    assert "**Visa sponsorship:**  " in report
    assert "Not stated" not in report


def test_word_boundary_matching_avoids_substring_false_positives() -> None:
    prefs = _sample_preferences()
    noisy_job = JobListing(
        title="Operations Coordinator",
        company="GenericCo",
        location="Jakarta, Indonesia",
        country="Indonesia",
        description=(
            "Work while coordinating basic organization tasks, rapid display updates, "
            "and readable reports despite shifting priorities."
        ),
        url="https://example.com/jobs/noisy",
        source="RSS",
    )
    evaluation = evaluate_job(noisy_job, prefs)
    assert evaluation.breakdown["hil_experience"] == 0
    assert evaluation.breakdown["power_electronics_relevance"] == 0
    assert evaluation.breakdown["embedded_control_engineering"] == 0
    assert evaluation.breakdown["stm32_firmware"] == 0


def test_location_scoring_favors_sea_and_taiwan_over_outside_international() -> None:
    prefs = _sample_preferences()
    base_desc = (
        "Electrical Engineering (B.Eng). Dual Active Bridge (DAB) power electronics, "
        "converter control, PLECS simulation, Typhoon HIL, STM32 firmware."
    )
    tw_job = JobListing(
        title="Power Electronics Engineer",
        company="DeltaTech",
        location="Taipei, Taiwan",
        country="Taiwan",
        description=base_desc,
        url="https://example.com/jobs/tw",
        source="Greenhouse:DeltaTech",
    )
    us_job = JobListing(
        title="Power Electronics Engineer",
        company="USCorp",
        location="Austin, TX",
        country="United States",
        description=base_desc,
        url="https://example.com/jobs/us",
        source="Greenhouse:USCorp",
    )

    tw_eval = evaluate_job(tw_job, prefs)
    us_eval = evaluate_job(us_job, prefs)
    assert tw_eval.breakdown["location_suitability"] == 4
    assert "international_penalty" not in tw_eval.breakdown
    assert us_eval.breakdown["location_suitability"] == 0
    assert us_eval.breakdown["international_penalty"] == -15
    assert tw_eval.score > us_eval.score


def test_regular_staff_title_is_not_excluded_while_senior_staff_is() -> None:
    regular_staff = JobListing(
        title="Electrical Engineering Staff",
        company="IndoPower",
        location="Jakarta, Indonesia",
        country="Indonesia",
        description="Fresh graduate Electrical Engineering role.",
        url="https://example.com/jobs/staff-jr",
        source="RSS",
    )
    assert assess_eligibility(regular_staff, max_required_years=3).eligible is True

    for title in (
        "Senior Power Electronics Engineer",
        "Sr. Controls Engineer",
        "Sr Firmware Engineer",
    ):
        senior_role = JobListing(
            title=title,
            company="IndoPower",
            location="Jakarta, Indonesia",
            country="Indonesia",
            description="Power electronics and STM32 firmware.",
            url=f"https://example.com/jobs/{title.lower().replace(' ', '-')}",
            source="RSS",
        )
        assert assess_eligibility(senior_role, max_required_years=3).eligible is False


def test_international_jobs_excluded_when_disabled_in_preferences() -> None:
    prefs = _sample_preferences()
    prefs["target_locations"]["include_international_high_fit"] = False
    us_job = JobListing(
        title="Power Electronics Engineer",
        company="USCorp",
        location="Campbell, CA, United States",
        country="United States",
        description="DAB power electronics, PLECS, Typhoon HIL, STM32 firmware.",
        url="https://example.com/jobs/us-excluded",
        source="Greenhouse:USCorp",
    )
    sg_job = JobListing(
        title="Power Electronics Engineer",
        company="SGCorp",
        location="Singapore",
        country="Singapore",
        description="DAB power electronics, PLECS, Typhoon HIL, STM32 firmware.",
        url="https://example.com/jobs/sg-kept",
        source="Greenhouse:SGCorp",
    )
    assert evaluate_job(us_job, prefs).eligible is False
    assert evaluate_job(sg_job, prefs).eligible is True
