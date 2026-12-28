"""Unit tests for Gmail OAuth client, recruitment email classifier, and email-scan pipeline."""

from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import MagicMock

import requests

from src.config import load_settings
from src.email_monitor.email_classifier import (
    classify_email,
    strip_quoted_replies,
)
from src.email_monitor.gmail_client import (
    GmailClient,
    GmailCredentials,
    RawEmailMessage,
)
from src.main import run_email_scan
from src.models import EmailCategory
from src.notifications.report_formatter import format_email_report_markdown
from src.storage.sqlite_store import SQLiteStore


def _b64url(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def test_strip_quoted_replies_ignores_old_thread_rejection_text() -> None:
    body = (
        "Hi Krish,\n"
        "We would like to invite you to a technical interview next Tuesday.\n\n"
        "On Mon, Dec 21, 2026 at 10:00 AM HR <hr@example.com> wrote:\n"
        "> Unfortunately we are not moving forward with your previous role.\n"
    )
    cleaned = strip_quoted_replies(body)
    assert "invite you to a technical interview" in cleaned
    assert "Unfortunately" not in cleaned


def test_classify_email_handles_all_categories_and_quoted_context() -> None:
    interview_msg = RawEmailMessage(
        message_id="m-1",
        sender="VoltLab Recruiting <talent@voltlab.com>",
        subject="Interview invitation - Power Electronics Engineer",
        received_at="Mon, 28 Dec 2026 02:15:00 +0000",
        body_text=(
            "We would like to schedule your interview.\n"
            "On Sun, Dec 27, 2026 wrote:\n"
            "> Unfortunately the previous slot was full."
        ),
    )
    res_interview = classify_email(interview_msg, known_employers=["VoltLab"])
    assert res_interview.classification is EmailCategory.INTERVIEW
    assert res_interview.employer == "VoltLab"
    assert res_interview.received_at == "2026-12-28"

    assessment_msg = RawEmailMessage(
        message_id="m-2",
        sender="careers@gridtech.io",
        subject="Next step: Technical assessment",
        received_at="2026-12-28T03:00:00Z",
        body_text="Please complete the online assessment on HackerRank within 5 days.",
    )
    res_assess = classify_email(assessment_msg)
    assert res_assess.classification is EmailCategory.ASSESSMENT
    assert res_assess.employer == "Gridtech"

    rejection_msg = RawEmailMessage(
        message_id="m-3",
        sender="no-reply@acme.com",
        subject="Update on your application",
        received_at="2026-12-28T04:00:00Z",
        body_text="Unfortunately, we have decided to pursue other candidates for this role.",
    )
    assert classify_email(rejection_msg).classification is EmailCategory.REJECTION

    progress_msg = RawEmailMessage(
        message_id="m-4",
        sender="hr@powerco.com",
        subject="Application status update",
        received_at="2026-12-28T05:00:00Z",
        body_text="Good news! You have been shortlisted for the next stage.",
    )
    assert classify_email(progress_msg).classification is EmailCategory.PROGRESS

    recruiter_msg = RawEmailMessage(
        message_id="m-5",
        sender="Jane Doe <jane@semicon.com>",
        subject="Power Electronics opportunity",
        received_at="2026-12-28T06:00:00Z",
        body_text="Hi, I am a recruiter reaching out regarding an open role for Firmware Engineer.",
    )
    assert classify_email(recruiter_msg).classification is EmailCategory.RECRUITER


def test_classify_email_does_not_misclassify_generic_newsletter() -> None:
    newsletter = RawEmailMessage(
        message_id="m-news",
        sender="Tech Digest <digest@news.example.com>",
        subject="Weekly digest: Top articles on interview prep and power electronics",
        received_at="2026-12-28T07:00:00Z",
        body_text="Read our recommended reading newsletter on how to pass a coding interview.",
    )
    result = classify_email(newsletter)
    assert result.classification is EmailCategory.OTHER


def test_gmail_client_refreshes_token_lists_and_decodes_message() -> None:
    token_resp = MagicMock(spec=requests.Response)
    token_resp.json.return_value = {"access_token": "ya29.fake-token"}
    token_resp.raise_for_status.return_value = None

    list_resp = MagicMock(spec=requests.Response)
    list_resp.json.return_value = {"messages": [{"id": "msg-42"}]}
    list_resp.raise_for_status.return_value = None

    msg_resp = MagicMock(spec=requests.Response)
    msg_resp.json.return_value = {
        "id": "msg-42",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "HR <hr@voltlab.com>"},
                {"name": "Subject", "value": "Interview invitation"},
                {"name": "Date", "value": "Mon, 28 Dec 2026 02:00:00 +0000"},
            ],
            "parts": [
                {
                    "mimeType": "text/plain",
                    "body": {"data": _b64url("We would like to schedule your interview.")},
                }
            ],
        },
    }
    msg_resp.raise_for_status.return_value = None

    mock_session = MagicMock(spec=requests.Session)
    mock_session.post.return_value = token_resp
    mock_session.get.side_effect = [list_resp, msg_resp]

    creds = GmailCredentials(
        client_id="cid",
        client_secret="csecret",
        refresh_token="rtoken",
    )
    client = GmailClient(creds, session=mock_session)

    ids = client.list_message_ids()
    assert ids == ["msg-42"]
    list_params = mock_session.get.call_args_list[0].kwargs["params"]
    assert "in:inbox" in list_params["q"]
    assert "-from:me" in list_params["q"]

    msg = client.get_message("msg-42")
    assert msg.message_id == "msg-42"
    assert msg.subject == "Interview invitation"
    assert "schedule your interview" in msg.body_text


def test_processed_emails_storage_is_idempotent() -> None:
    msg = RawEmailMessage(
        message_id="msg-100",
        sender="hr@voltlab.com",
        subject="Technical assessment",
        received_at="2026-12-28",
        body_text="Please complete the technical test.",
    )
    update = classify_email(msg)

    with SQLiteStore(":memory:") as store:
        assert store.is_email_processed("msg-100") is False
        assert store.record_processed_email(update) is True
        assert store.is_email_processed("msg-100") is True
        # Duplicate insert must be ignored
        assert store.record_processed_email(update) is False

        pending = store.get_pending_email_updates()
        assert len(pending) == 1
        assert pending[0]["classification"] == "Assessment"

        assert store.mark_emails_notified(["msg-100"]) == 1
        assert store.get_pending_email_updates() == []


def test_run_email_scan_end_to_end_with_mock_client_and_dedup(tmp_path: Path) -> None:
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    db_file = tmp_path / "emails.db"
    report_file = tmp_path / "email_report.md"

    mock_client = MagicMock(spec=GmailClient)
    mock_client.list_message_ids.return_value = ["msg-1", "msg-2"]
    mock_client.get_message.side_effect = [
        RawEmailMessage(
            message_id="msg-1",
            sender="HR <hr@voltlab.com>",
            subject="Interview invitation",
            received_at="2026-12-28",
            body_text="Please schedule your interview for Power Electronics Engineer.",
        ),
        RawEmailMessage(
            message_id="msg-2",
            sender="Careers <careers@gridtech.com>",
            subject="Online technical assessment",
            received_at="2026-12-28",
            body_text="Complete the HackerRank technical assessment.",
        ),
    ]

    first = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        email_report_path=report_file,
        gmail_client=mock_client,
    )
    assert first["status"] == "ok"
    assert first["new_messages"] == 2
    assert report_file.is_file()
    report_text = report_file.read_text(encoding="utf-8")
    assert "New messages: 2" in report_text
    assert "Voltlab: Interview" in report_text
    assert "HackerRank" not in report_text  # Body text must not leak into report

    # Second run with the same message IDs must skip already-processed messages
    second = run_email_scan(
        settings,
        dry_run=False,
        db_path=db_file,
        gmail_client=mock_client,
    )
    assert second["messages_processed"] == 0
    assert second["new_messages"] == 0


def test_format_email_report_markdown_handles_empty_updates() -> None:
    md = format_email_report_markdown([], report_date="2026-12-28")
    assert "New messages: 0" in md
