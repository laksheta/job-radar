"""HTML email report rendering and Gmail API delivery."""

from __future__ import annotations

import base64
import html
import os
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Sequence

from src.email_monitor.gmail_client import GmailClient


def get_recipient_email_from_env() -> str | None:
    """Return configured recipient email or None if unset/placeholder."""
    recipient = os.getenv("GMAIL_RECIPIENT_EMAIL", "").strip()
    if not recipient or recipient == "your_primary_email@example.com":
        return None
    return recipient


def _short_date(raw_date: str | None) -> str:
    if not raw_date:
        return "—"
    try:
        return datetime.fromisoformat(raw_date[:10]).strftime("%d %b")
    except ValueError:
        return raw_date[:10]


def render_job_report_html(
    jobs: Sequence[dict[str, Any]],
    report_date: str | None = None,
    show_visa_sponsorship: bool = False,
) -> str:
    """Render shortlisted vacancies into a clean HTML email table with expanded details."""
    title_suffix = f" — {html.escape(report_date)}" if report_date else ""
    if not jobs:
        return (
            "<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#1e293b;'>"
            f"<h2>Job Radar Summary{title_suffix}</h2>"
            "<p>No new matching vacancies found in this scan.</p>"
            "</body></html>"
        )

    rows_html: list[str] = []
    details_html: list[str] = []

    for idx, job in enumerate(jobs, start=1):
        status = html.escape(str(job.get("status") or "New"))
        date_str = html.escape(_short_date(job.get("date_posted")))
        role = html.escape(str(job.get("title") or "Unknown"))
        employer = html.escape(str(job.get("company") or "Unknown"))
        location = html.escape(str(job.get("location") or job.get("country") or "Unknown"))
        score = html.escape(str(job.get("score")) if job.get("score") is not None else "—")
        url = str(job.get("url") or "").strip()
        link_html = (
            f"<a href='{html.escape(url, quote=True)}' style='color:#0f766e;'>Apply</a>"
            if url
            else "—"
        )

        rows_html.append(
            "<tr>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;text-align:right;'>{idx}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'>{status}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'>{date_str}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'><strong>{role}</strong></td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'>{employer}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'>{location}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;text-align:right;'>{score}</td>"
            f"<td style='padding:8px;border:1px solid #cbd5e1;'>{link_html}</td>"
            "</tr>"
        )

        category = html.escape(str(job.get("match_category") or "Unscored"))
        visa = (
            html.escape(str(job.get("visa_sponsorship") or ""))
            if show_visa_sponsorship
            else ""
        )
        notes = html.escape(str(job.get("eligibility_notes") or "No additional notes"))
        source = html.escape(str(job.get("source") or "Unknown"))
        details_html.append(
            f"<li style='margin-bottom:8px;'><strong>{role}</strong> — {employer} ({category})<br/>"
            f"<span style='color:#475569;font-size:13px;'>"
            f"Visa sponsorship: {visa} | Eligibility: {notes} | Source: {source}"
            "</span></li>"
        )

    return (
        "<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#1e293b;'>"
        f"<h2 style='color:#0f172a;'>Job Radar Summary{title_suffix}</h2>"
        "<table style='border-collapse:collapse;width:100%;font-size:14px;'>"
        "<thead><tr style='background:#f1f5f9;'>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:right;'>No.</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Status</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Date</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Role</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Employer</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Location</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:right;'>CV Fit</th>"
        "<th style='padding:8px;border:1px solid #cbd5e1;text-align:left;'>Link</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
        "<h3 style='margin-top:20px;color:#0f172a;'>Details</h3>"
        f"<ol>{''.join(details_html)}</ol>"
        "</body></html>"
    )


def render_email_updates_html(
    updates: Sequence[dict[str, Any]],
    report_date: str | None = None,
) -> str:
    """Render recruitment email updates into concise HTML without raw email bodies."""
    title_suffix = f" — {html.escape(report_date)}" if report_date else ""
    if not updates:
        return (
            "<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#1e293b;'>"
            f"<h2>Recruitment Update{title_suffix}</h2>"
            "<p>No new recruitment messages found.</p>"
            "</body></html>"
        )

    items_html: list[str] = []
    for item in updates:
        employer = html.escape(str(item.get("employer") or "Unknown sender"))
        classification = html.escape(str(item.get("classification") or "Other"))
        subject = html.escape(str(item.get("subject") or "(No subject)"))
        received = html.escape(str(item.get("received_at") or "Unknown"))
        items_html.append(
            f"<li style='margin-bottom:6px;'><strong>{employer}</strong>: "
            f"{classification} — {subject} "
            f"<span style='color:#64748b;font-size:12px;'>({received})</span></li>"
        )

    return (
        "<html><body style='font-family:Segoe UI,Arial,sans-serif;color:#1e293b;'>"
        f"<h2 style='color:#0f172a;'>Recruitment Update{title_suffix}</h2>"
        f"<p>New messages: <strong>{len(updates)}</strong></p>"
        f"<ul>{''.join(items_html)}</ul>"
        "</body></html>"
    )


def build_raw_mime_email(
    recipient: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> str:
    """Build a base64url-encoded multipart/alternative MIME message."""
    msg = MIMEMultipart("alternative")
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    raw_bytes = msg.as_bytes()
    return base64.urlsafe_b64encode(raw_bytes).decode("ascii")


def send_gmail_report(
    gmail_client: GmailClient,
    recipient: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> str:
    """Send a multipart HTML+text report through Gmail API v1."""
    raw = build_raw_mime_email(
        recipient=recipient,
        subject=subject,
        html_body=html_body,
        text_body=text_body,
    )
    return gmail_client.send_raw_message(raw)
