"""Markdown summary report formatter matching docs/project-plan.md section 6.8."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence


def _format_short_date(raw_date: str | None) -> str:
    if not raw_date:
        return "—"
    try:
        dt = datetime.fromisoformat(raw_date[:10])
        return dt.strftime("%d %b")
    except ValueError:
        return raw_date[:10]


def _escape_pipe(value: str) -> str:
    return value.replace("|", "\\|").strip()


def format_job_report_markdown(
    jobs: Sequence[dict[str, Any]],
    report_date: str | None = None,
    show_visa_sponsorship: bool = False,
) -> str:
    """Format shortlisted jobs into the preferred Markdown table and details list."""
    header_date = f" — {report_date}" if report_date else ""
    lines = [f"# Job Radar Summary{header_date}", ""]

    if not jobs:
        lines.append("No new matching vacancies found in this scan.")
        return "\n".join(lines)

    lines.extend(
        [
            "| No. | Status | Date | Role | Employer | Location | CV Fit | Link |",
            "| ---: | --- | --- | --- | --- | --- | ---: | --- |",
        ]
    )

    for idx, job in enumerate(jobs, start=1):
        status = _escape_pipe(str(job.get("status") or "New"))
        short_date = _format_short_date(job.get("date_posted"))
        role = _escape_pipe(str(job.get("title") or "Unknown"))
        employer = _escape_pipe(str(job.get("company") or "Unknown"))
        location = _escape_pipe(str(job.get("location") or job.get("country") or "Unknown"))
        score = job.get("score")
        cv_fit = str(score) if score is not None else "—"
        url = str(job.get("url") or "").strip()
        link = f"[Apply]({url})" if url else "—"
        lines.append(
            f"| {idx} | {status} | {short_date} | {role} | {employer} | {location} | {cv_fit} | {link} |"
        )

    lines.extend(["", "## Details", ""])
    for idx, job in enumerate(jobs, start=1):
        role = str(job.get("title") or "Unknown")
        employer = str(job.get("company") or "Unknown")
        category = str(job.get("match_category") or "Unscored")
        visa = str(job.get("visa_sponsorship") or "") if show_visa_sponsorship else ""
        source = str(job.get("source") or "Unknown")
        notes = str(job.get("eligibility_notes") or "No additional eligibility notes")
        lines.append(
            f"{idx}. **{role}** — {employer} ({category})  \n"
            f"   - **Visa sponsorship:** {visa}  \n"
            f"   - **Eligibility:** {notes}  \n"
            f"   - **Source:** {source}"
        )

    return "\n".join(lines)


def format_email_report_markdown(
    updates: Sequence[dict[str, Any]],
    report_date: str | None = None,
) -> str:
    """Format recruitment email updates without exposing raw email body text."""
    header_date = f" — {report_date}" if report_date else ""
    lines = [f"**Recruitment Update{header_date}**", ""]

    if not updates:
        lines.append("- New messages: 0")
        return "\n".join(lines)

    lines.append(f"- New messages: {len(updates)}")
    for item in updates:
        employer = str(item.get("employer") or "Unknown sender")
        classification = str(item.get("classification") or "Other")
        subject = str(item.get("subject") or "(No subject)").strip()
        lines.append(f"- {employer}: {classification} — {subject}")

    return "\n".join(lines)

