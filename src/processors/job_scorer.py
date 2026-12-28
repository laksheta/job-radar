"""Explainable rule-based job scoring aligned with engineering preferences."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import re
from typing import Any

from src.models import JobListing, VisaSponsorshipStatus
from src.processors.job_filter import EligibilityAssessment, assess_eligibility

DEFAULT_WEIGHTS: dict[str, int] = {
    "power_electronics_relevance": 25,
    "embedded_control_engineering": 20,
    "plecs_simulation": 15,
    "hil_experience": 15,
    "stm32_firmware": 10,
    "education_eligibility": 10,
    "location_suitability": 5,
}

DEFAULT_THRESHOLDS: dict[str, int] = {
    "excellent": 85,
    "strong": 70,
    "potential": 55,
}

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "power_electronics_relevance": (
        "power electronics",
        "power conversion",
        "dual active bridge",
        "dab",
        "dc-dc",
        "dc/dc",
        "inverter",
        "rectifier",
        "converter",
        "mosfet",
        "igbt",
        "sic",
        "gan",
        "switching",
        "buck",
        "boost",
    ),
    "embedded_control_engineering": (
        "embedded",
        "control engineer",
        "converter control",
        "control systems",
        "closed-loop",
        "pid",
        "dsp",
        "microcontroller",
        "real-time",
        "rtos",
        "pwm",
    ),
    "plecs_simulation": (
        "plecs",
        "simulink",
        "matlab",
        "psim",
        "ltspice",
        "spice",
        "electrical simulation",
        "circuit simulation",
    ),
    "hil_experience": (
        "typhoon hil",
        "hardware-in-the-loop",
        "hil validation",
        "hil testing",
        "hil",
        "opal-rt",
        "dspace",
        "rt-lab",
    ),
    "stm32_firmware": (
        "stm32",
        "firmware",
        "arm cortex",
        "c/c++",
        "embedded c",
        "bare-metal",
        "can bus",
        "spi",
        "uart",
    ),
    "education_eligibility": (
        "electrical engineering",
        "power engineering",
        "mechatronics",
        "electronics engineering",
        "control engineering",
        "bachelor",
        "b.eng",
        "b.sc",
        "master",
        "m.eng",
        "m.sc",
    ),
}


@dataclass(slots=True)
class JobEvaluation:
    """Explainable scoring and eligibility output for a single job listing."""

    score: int
    match_category: str
    eligible: bool
    visa_sponsorship: VisaSponsorshipStatus
    eligibility_notes: str
    exclusion_reason: str | None = None
    breakdown: dict[str, int] = field(default_factory=dict)


@lru_cache(maxsize=256)
def _compile_keyword_pattern(keyword: str) -> re.Pattern[str]:
    """Compile an alphanumeric-boundary pattern so short terms (hil, sic, dab) avoid substring hits."""
    return re.compile(rf"(?<![a-z0-9]){re.escape(keyword.lower())}(?![a-z0-9])")


def _score_keyword_bucket(text_lower: str, keywords: tuple[str, ...], max_weight: int) -> int:
    """Award proportional points based on matched keywords in a bucket."""
    if max_weight <= 0:
        return 0
    hits = sum(1 for kw in keywords if _compile_keyword_pattern(kw).search(text_lower))
    if hits == 0:
        return 0
    if hits >= 2:
        return max_weight
    return round(max_weight * 0.7)


def _classify_location_tier(job: JobListing, target_locations: dict[str, Any]) -> str:
    """Classify a job location as priority, regional, international, or unknown."""
    loc_text = f"{job.location} {job.country}".lower()
    priority = [str(item).lower() for item in target_locations.get("priority", [])]
    regional = [str(item).lower() for item in target_locations.get("regional", [])]

    if any(_compile_keyword_pattern(p).search(loc_text) for p in priority if p):
        return "priority"
    if any(_compile_keyword_pattern(r).search(loc_text) for r in regional if r):
        return "regional"
    if loc_text.strip() in ("", "unknown", "unknown unknown"):
        return "unknown"
    return "international"


def _score_location(
    job: JobListing,
    target_locations: dict[str, Any],
    max_weight: int,
) -> tuple[int, int]:
    """Return (location_points, international_penalty) prioritizing SEA/regional roles."""
    tier = _classify_location_tier(job, target_locations)
    if tier == "priority":
        return (max_weight if max_weight > 0 else 0), 0
    if tier == "regional":
        return (max(1, round(max_weight * 0.8)) if max_weight > 0 else 0), 0
    if tier == "international":
        penalty = int(target_locations.get("international_penalty", 15))
        return 0, max(0, penalty)
    return 0, 0


def categorize_score(score: int, thresholds: dict[str, int]) -> str:
    """Map a numeric 0–100 score to a human-readable match category."""
    if score >= thresholds.get("excellent", 85):
        return "Excellent match"
    if score >= thresholds.get("strong", 70):
        return "Strong match"
    if score >= thresholds.get("potential", 55):
        return "Potential match"
    return "Low match"


def evaluate_job(
    job: JobListing,
    preferences: dict[str, Any],
    max_required_years: int = 3,
) -> JobEvaluation:
    """Run hard eligibility checks and explainable rule-based scoring on a job."""
    eligibility: EligibilityAssessment = assess_eligibility(
        job, max_required_years=max_required_years
    )

    weights = {**DEFAULT_WEIGHTS, **preferences.get("scoring_weights", {})}
    thresholds = {**DEFAULT_THRESHOLDS, **preferences.get("match_thresholds", {})}
    target_locations = preferences.get("target_locations", {})

    text_lower = f"{job.title} {job.description}".lower()
    breakdown: dict[str, int] = {}

    for criterion, keywords in CATEGORY_KEYWORDS.items():
        breakdown[criterion] = _score_keyword_bucket(
            text_lower, keywords, int(weights.get(criterion, 0))
        )

    loc_points, intl_penalty = _score_location(
        job, target_locations, int(weights.get("location_suitability", 0))
    )
    breakdown["location_suitability"] = loc_points
    if intl_penalty > 0:
        breakdown["international_penalty"] = -intl_penalty

    total_score = max(0, min(100, sum(breakdown.values())))
    category = categorize_score(total_score, thresholds)

    eligible = eligibility.eligible
    exclusion_reason = eligibility.exclusion_reason
    eligibility_notes = eligibility.eligibility_notes

    loc_tier = _classify_location_tier(job, target_locations)
    if (
        eligible
        and loc_tier == "international"
        and not target_locations.get("include_international_high_fit", True)
    ):
        eligible = False
        exclusion_reason = f"Location outside target regions ({job.location})"
        eligibility_notes = f"{eligibility_notes}; {exclusion_reason}"

    return JobEvaluation(
        score=total_score,
        match_category=category,
        eligible=eligible,
        visa_sponsorship=eligibility.visa_sponsorship,
        eligibility_notes=eligibility_notes,
        exclusion_reason=exclusion_reason,
        breakdown=breakdown,
    )
