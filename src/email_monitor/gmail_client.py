"""Lightweight Gmail API v1 client using OAuth 2.0 refresh tokens."""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import dataclass
from typing import Any

import requests

from src.collectors.http_client import DEFAULT_TIMEOUT_SECONDS
from src.processors.normalizer import clean_text

logger = logging.getLogger("job_radar.gmail")

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


@dataclass(frozen=True, slots=True)
class GmailCredentials:
    """OAuth 2.0 client credentials loaded exclusively from environment variables."""

    client_id: str
    client_secret: str
    refresh_token: str

    @classmethod
    def from_env(cls) -> GmailCredentials | None:
        """Load credentials from env; return None if any required value is missing or placeholder."""
        client_id = os.getenv("GMAIL_CLIENT_ID", "").strip()
        client_secret = os.getenv("GMAIL_CLIENT_SECRET", "").strip()
        refresh_token = os.getenv("GMAIL_REFRESH_TOKEN", "").strip()

        placeholders = {
            "",
            "your_google_oauth_client_id",
            "your_google_oauth_client_secret",
            "your_google_oauth_refresh_token",
        }
        if client_id in placeholders or client_secret in placeholders or refresh_token in placeholders:
            return None

        return cls(
            client_id=client_id,
            client_secret=client_secret,
            refresh_token=refresh_token,
        )


@dataclass(slots=True)
class RawEmailMessage:
    """In-memory Gmail message representation; body text is never persisted to SQLite."""

    message_id: str
    sender: str
    subject: str
    received_at: str
    body_text: str


def _decode_base64url(data: str) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def _extract_body_from_payload(payload: dict[str, Any]) -> str:
    """Extract plain-text body from a Gmail API message payload (falling back to HTML)."""
    mime_type = str(payload.get("mimeType") or "")
    body = payload.get("body") or {}
    if mime_type == "text/plain" and body.get("data"):
        return _decode_base64url(str(body["data"]))

    parts = payload.get("parts") or []
    html_fallback = ""
    for part in parts:
        part_mime = str(part.get("mimeType") or "")
        part_body = part.get("body") or {}
        if part_mime == "text/plain" and part_body.get("data"):
            return _decode_base64url(str(part_body["data"]))
        if part_mime == "text/html" and part_body.get("data") and not html_fallback:
            html_fallback = clean_text(_decode_base64url(str(part_body["data"])))
        if part.get("parts"):
            nested = _extract_body_from_payload(part)
            if nested:
                return nested

    if html_fallback:
        return html_fallback
    if body.get("data"):
        return clean_text(_decode_base64url(str(body["data"])))
    return ""


class GmailClient:
    """Read-only Gmail API v1 client for the dedicated automation account."""

    def __init__(
        self,
        credentials: GmailCredentials,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        session: requests.Session | None = None,
    ) -> None:
        self._credentials = credentials
        self.timeout = timeout
        self.session = session or requests.Session()
        self._access_token: str | None = None

    def refresh_access_token(self) -> str:
        """Exchange the OAuth refresh token for a short-lived access token."""
        response = self.session.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": self._credentials.client_id,
                "client_secret": self._credentials.client_secret,
                "refresh_token": self._credentials.refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        token = str(payload.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("OAuth token response did not include an access_token.")
        self._access_token = token
        return token

    def _auth_headers(self) -> dict[str, str]:
        token = self._access_token or self.refresh_access_token()
        return {"Authorization": f"Bearer {token}"}

    def list_message_ids(
        self,
        query: str = "in:inbox -from:me newer_than:7d",
        max_results: int = 25,
    ) -> list[str]:
        """List recent Gmail message IDs matching an optional search query."""
        response = self.session.get(
            GMAIL_MESSAGES_URL,
            headers=self._auth_headers(),
            params={"q": query, "maxResults": max_results},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        messages = payload.get("messages") or []
        return [str(item["id"]) for item in messages if item.get("id")]

    def get_message(self, message_id: str) -> RawEmailMessage:
        """Fetch a single Gmail message and return its headers and decoded text."""
        response = self.session.get(
            f"{GMAIL_MESSAGES_URL}/{message_id}",
            headers=self._auth_headers(),
            params={"format": "full"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()

        msg_payload = payload.get("payload") or {}
        headers_list = msg_payload.get("headers") or []
        headers = {
            str(h.get("name", "")).lower(): str(h.get("value", ""))
            for h in headers_list
        }

        body_text = _extract_body_from_payload(msg_payload) or str(payload.get("snippet") or "")
        return RawEmailMessage(
            message_id=str(payload.get("id") or message_id),
            sender=headers.get("from", "Unknown"),
            subject=headers.get("subject", "(No subject)"),
            received_at=headers.get("date", ""),
            body_text=body_text,
        )

    def send_raw_message(self, raw_b64url: str) -> str:
        """Send a base64url-encoded RFC 2822 MIME message via Gmail API v1."""
        response = self.session.post(
            GMAIL_SEND_URL,
            headers=self._auth_headers(),
            json={"raw": raw_b64url},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        return str(payload.get("id") or "")

