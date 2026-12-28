"""Unit tests for HTML email report rendering, Gmail send delivery, and duplicate protection."""

from __future__ import annotations

import base64
import email
import email.header
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from src.config import load_settings
from src.email_monitor.gmail_client import (
    GmailClient,
    GmailCredentials,
    RawEmailMessage,
)
from src.main import run_email_scan, run_job_scan
from src.models import JobListing
from src.notifications.email_report import (
    build_raw_mime_email,
    render_email_updates_html,
    render_job_report_html,
    send_gmail_report,
)
from src.processors.job_scorer import evaluate_job
from src.storage.sqlite_store import SQLiteStore


def test_render_job_report_html_escapes_html_and_includes_table() -> None:
    html_out = render_job_report_html(
        [
            {
                "status": "New",
                "date_posted": "2026-12-28",
                "title": "Power Electronics <Engineer>",
                "company": "Volt & Co",
                "location": "Jakarta",
                "score": 90,
                "match_category": "Excellent match",
                "url": "https://example.com/jobs/1",
                "visa_sponsorship": "Not stated",
                "eligibility_notes": "Fresh-graduate friendly",
                "source": "Greenhouse:Volt",
            }
        ],
        report_date="2026-12-28",
    )

    assert "Power Electronics &lt;Engineer&gt;" in html_out
    assert "Volt &amp; Co" in html_out
    assert "href='https://example.com/jobs/1'" in html_out
    assert "Visa sponsorship: Not stated" in html_out


def test_render_email_updates_html_never_exposes_body_and_handles_empty() -> None:
    empty_html = render_email_updates_html([], report_date="2026-12-28")
    assert "No new recruitment messages found" in empty_html

    filled_html = render_email_updates_html(
        [
            {
                "employer": "VoltLab",
                "classification": "Interview",
                "subject": "Interview invite <Panel>",
                "received_at": "2026-12-28",
            }
        ],
        report_date="2026-12-28",
    )
    assert "VoltLab" in filled_html
    assert "Interview invite &lt;Panel&gt;" in filled_html


def test_send_gmail_report_posts_base64url_mime_message() -> None:
    token_resp = MagicMock(spec=requests.Response)
    token_resp.json.return_value = {"access_token": "ya29.fake"}
    token_resp.raise_for_status.return_value = None

    send_resp = MagicMock(spec=requests.Response)
    send_resp.json.return_value = {"id": "sent-999"}
    send_resp.raise_for_status.return_value = None

    mock_session = MagicMock(spec=requests.Session)
    mock_session.post.side_effect = [token_resp, send_resp]

    creds = GmailCredentials("cid", "csecret", "rtoken")
    client = GmailClient(creds, session=mock_session)

    sent_id = send_gmail_report(
        gmail_client=client,
        recipient="user@example.com",
        subject="Job Radar Test",
        html_body="<p>Hello</p>",
        text_body="Hello",
    )

    assert sent_id == "sent-999"
    assert mock_session.post.call_count == 2
    sent_payload = mock_session.post.call_args_list[1].kwargs["json"]
    raw_bytes = base64.urlsafe_b64decode(sent_payload["raw"].encode("ascii"))
    parsed = email.message_from_bytes(raw_bytes)
    assert parsed["To"] == "user@example.com"
    assert parsed["Subject"] == "Job Radar Test"
    html_parts = [
        part.get_payload(decode=True).decode("utf-8")
        for part in parsed.walk()
        if part.get_content_type() == "text/html"
    ]
    assert html_parts == ["<p>Hello</p>"]


def test_email_notification_marks_jobs_reported_to_prevent_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GMAIL_RECIPIENT_EMAIL", "primary@example.com")
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    db_file = tmp_path / "jobs.db"

    # Pre-seed one high-match New job in SQLite
    job = JobListing(
        title="Power Electronics & HIL Engineer",
        company="VoltLab",
        location="Jakarta, Indonesia",
        country="Indonesia",
        description="DAB converter, PLECS, Typhoon HIL, STM32 firmware, Electrical Engineering.",
        url="https://example.com/jobs/dab-1",
        source="Greenhouse:VoltLab",
        date_posted="2026-12-28",
    )
    evaluation = evaluate_job(job, settings.preferences)
    with SQLiteStore(db_file) as store:
        store.upsert_job(job, evaluation)

    mock_client = MagicMock(spec=GmailClient)
    mock_client.send_raw_message.return_value = "sent-1"

    first = run_job_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert first["email_sent"] is True
    assert mock_client.send_raw_message.call_count == 1

    # Second run must not resend the already-reported job
    second = run_job_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert second["email_sent"] is False
    assert mock_client.send_raw_message.call_count == 1


def test_email_scan_notification_marks_processed_emails_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GMAIL_RECIPIENT_EMAIL", "primary@example.com")
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    db_file = tmp_path / "emails.db"

    mock_client = MagicMock(spec=GmailClient)
    mock_client.list_message_ids.return_value = ["m-10"]
    mock_client.get_message.return_value = RawEmailMessage(
        message_id="m-10",
        sender="HR <hr@voltlab.com>",
        subject="Interview invitation",
        received_at="2026-12-28",
        body_text="We would like to invite you to an interview.",
    )
    mock_client.send_raw_message.return_value = "sent-email-1"

    first = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert first["email_sent"] is True
    assert mock_client.send_raw_message.call_count == 1

    # Second run must not resend
    second = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert second["email_sent"] is False
    assert mock_client.send_raw_message.call_count == 1


def test_build_raw_mime_email_contains_both_plain_and_html() -> None:
    raw = build_raw_mime_email("a@example.com", "Subj", "<b>Hi</b>", "Hi")
    decoded = base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8")
    assert "text/plain" in decoded
    assert "text/html" in decoded


def test_email_scan_skips_alert_when_all_messages_are_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GMAIL_RECIPIENT_EMAIL", "primary@example.com")
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    db_file = tmp_path / "other_only.db"

    mock_client = MagicMock(spec=GmailClient)
    mock_client.list_message_ids.return_value = ["m-otp-1", "m-otp-2"]
    mock_client.get_message.side_effect = [
        RawEmailMessage(
            message_id="m-otp-1",
            sender="Security <no-reply@accounts.example.com>",
            subject="Your verification code is 123456",
            received_at="2026-12-28",
            body_text="Use 123456 to finish signing in.",
        ),
        RawEmailMessage(
            message_id="m-otp-2",
            sender="Tech Digest <digest@news.example.com>",
            subject="Weekly newsletter digest",
            received_at="2026-12-28",
            body_text="Top articles this week.",
        ),
    ]

    result = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert result["status"] == "ok"
    assert result["new_messages"] == 2
    assert result["email_sent"] is False
    assert mock_client.send_raw_message.call_count == 0

    with SQLiteStore(db_file) as store:
        assert store.is_email_processed("m-otp-1") is True
        assert store.is_email_processed("m-otp-2") is True
        assert store.get_pending_email_updates() == []


def test_email_scan_sends_only_actionable_updates_and_skips_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GMAIL_RECIPIENT_EMAIL", "primary@example.com")
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    db_file = tmp_path / "mixed.db"

    mock_client = MagicMock(spec=GmailClient)
    mock_client.list_message_ids.return_value = ["m-otp", "m-int"]
    mock_client.get_message.side_effect = [
        RawEmailMessage(
            message_id="m-otp",
            sender="Security <no-reply@accounts.example.com>",
            subject="Your login OTP code",
            received_at="2026-12-28",
            body_text="Your one-time code is 999888.",
        ),
        RawEmailMessage(
            message_id="m-int",
            sender="HR <hr@voltlab.com>",
            subject="Interview invitation - Power Electronics",
            received_at="2026-12-28",
            body_text="We would like to invite you to an interview next week.",
        ),
    ]
    mock_client.send_raw_message.return_value = "sent-mixed-1"

    result = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        notify_email=True,
        gmail_client=mock_client,
    )
    assert result["email_sent"] is True
    assert mock_client.send_raw_message.call_count == 1
    sent_raw = mock_client.send_raw_message.call_args[0][0]
    parsed = email.message_from_bytes(base64.urlsafe_b64decode(sent_raw.encode("ascii")))
    subject_header = str(email.header.make_header(email.header.decode_header(parsed["Subject"])))
    assert "(1 new)" in subject_header
    body_parts = "\n".join(
        part.get_payload(decode=True).decode("utf-8")
        for part in parsed.walk()
        if part.get_content_type() in ("text/plain", "text/html")
    )
    assert "Interview invitation" in body_parts
    assert "Your login OTP code" not in body_parts

    with SQLiteStore(db_file) as store:
        assert store.get_pending_email_updates() == []
