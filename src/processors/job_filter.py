"""Hard eligibility filtering and explicit visa/experience extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.models import JobListing, VisaSponsorshipStatus

VISA_CONFIRMED_PATTERNS = (
    re.compile(r"\bvisa sponsorship (?:is )?(?:available|provided|offered|supported)\b", re.I),
    re.compile(r"\bwe (?:can |will )?sponsor (?:work )?visas?\b", re.I),
    re.compile(r"\bsponsorship (?:is )?(?:available|provided|offered)\b", re.I),
    re.compile(r"\brelocation and visa sponsorship\b", re.I),
)

VISA_UNAVAILABLE_PATTERNS = (
    re.compile(r"\bno visa sponsorship\b", re.I),
    re.compile(r"\bnot (?:able to )?(?:offer|provide) (?:visa )?sponsorship\b", re.I),
    re.compile(r"\bunable to sponsor\b", re.I),
    re.compile(r"\bwithout (?:requiring )?(?:visa )?sponsorship\b", re.I),
    re.compile(r"\bmust be authorized to work\b", re.I),
    re.compile(r"\blocal candidates only\b", re.I),
)

EXPERIENCE_PATTERNS = (
    re.compile(r"(?:minimum|at least|min\.?)\s*(\d{1,2})\s*\+?\s*years?", re.I),
    re.compile(r"(\d{1,2})\s*\+\s*years?\s*(?:of\s+)?(?:relevant\s+)?experience", re.I),
    re.compile(r"(\d{1,2})\s*[-–to]+\s*(\d{1,2})\s*years?\s*(?:of\s+)?experience", re.I),
)

SENIOR_TITLE_KEYWORDS = (
    "senior",
    "principal",
    "director",
    "vp",
    "vice president",
    "head of",
    "chief",
    "senior staff",
    "lead architect",
)

SENIOR_TITLE_PATTERNS = (
    re.compile(r"\bsr\.?(?:\s|$)", re.I),
    *(re.compile(rf"\b{re.escape(keyword)}\b", re.I) for keyword in SENIOR_TITLE_KEYWORDS),
)

FRESH_GRAD_PATTERNS = (
    re.compile(r"\bfresh graduate\b", re.I),
    re.compile(r"\bnew grad\b", re.I),
    re.compile(r"\bentry[- ]level\b", re.I),
    re.compile(r"\bgraduate engineer\b", re.I),
)


@dataclass(slots=True)
class EligibilityAssessment:
    """Result of deterministic eligibility and sponsorship extraction."""

    eligible: bool
    visa_sponsorship: VisaSponsorshipStatus
    min_years_experience: int | None
    fresh_grad_friendly: bool
    eligibility_notes: str
    exclusion_reason: str | None = None


def extract_visa_sponsorship(text: str) -> VisaSponsorshipStatus:
    """Extract explicit visa sponsorship status; never infer when unstated."""
    for pattern in VISA_UNAVAILABLE_PATTERNS:
        if pattern.search(text):
            return VisaSponsorshipStatus.NOT_AVAILABLE_OR_UNCLEAR

    for pattern in VISA_CONFIRMED_PATTERNS:
        if pattern.search(text):
            return VisaSponsorshipStatus.CONFIRMED

    return VisaSponsorshipStatus.NOT_STATED


def extract_min_years_experience(text: str) -> int | None:
    """Extract the minimum required years of experience if explicitly stated."""
    found: list[int] = []
    for pattern in EXPERIENCE_PATTERNS:
        for match in pattern.finditer(text):
            try:
                years = int(match.group(1))
                if 0 <= years <= 25:
                    found.append(years)
            except (ValueError, IndexError):
                continue
    return min(found) if found else None


def assess_eligibility(
    job: JobListing,
    max_required_years: int = 3,
    exclude_senior_titles: bool = True,
) -> EligibilityAssessment:
    """Evaluate hard eligibility criteria and extract sponsorship/experience notes."""
    combined = f"{job.title} {job.description}"
    visa = extract_visa_sponsorship(combined)
    min_years = extract_min_years_experience(combined)
    fresh_grad = any(pattern.search(combined) for pattern in FRESH_GRAD_PATTERNS)

    notes: list[str] = []
    if fresh_grad:
        notes.append("Fresh-graduate friendly")
    if min_years is not None:
        notes.append(f"Requires {min_years}+ yrs experience")
    else:
        notes.append("Experience requirement not stated")

    if exclude_senior_titles:
        for pattern in SENIOR_TITLE_PATTERNS:
            match = pattern.search(job.title)
            if match:
                reason = f"Seniority excluded by title ('{match.group(0).strip()}')"
                notes.append(reason)
                return EligibilityAssessment(
                    eligible=False,
                    visa_sponsorship=visa,
                    min_years_experience=min_years,
                    fresh_grad_friendly=fresh_grad,
                    eligibility_notes="; ".join(notes),
                    exclusion_reason=reason,
                )

    if min_years is not None and min_years > max_required_years:
        reason = f"Requires {min_years}+ years (max {max_required_years})"
        notes.append(reason)
        return EligibilityAssessment(
            eligible=False,
            visa_sponsorship=visa,
            min_years_experience=min_years,
            fresh_grad_friendly=fresh_grad,
            eligibility_notes="; ".join(notes),
            exclusion_reason=reason,
        )

    return EligibilityAssessment(
        eligible=True,
        visa_sponsorship=visa,
        min_years_experience=min_years,
        fresh_grad_friendly=fresh_grad,
        eligibility_notes="; ".join(notes),
        exclusion_reason=None,
    )
