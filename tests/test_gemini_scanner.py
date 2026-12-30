"""Unit tests for the Gemini API + Google Search Grounding scanner."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from src.collectors.gemini_scanner import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_FEED_SOURCE,
    GeminiScanner,
    _pick_fallback_flash_model,
    build_search_prompt,
    merge_and_prune_feed_items,
    process_gemini_jobs,
    verify_and_resolve_url,
)
from src.config import load_preferences, load_settings
from src.main import build_parser, main, run_gemini_scan


def _make_response(
    status_code: int = 200,
    json_data: dict | None = None,
    text: str = "",
    url: str = "https://example.com/jobs/1",
) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    resp.url = url
    resp.text = text or (json.dumps(json_data) if json_data is not None else "")
    if json_data is not None:
        resp.json.return_value = json_data
    if status_code >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(
            f"HTTP {status_code}", response=resp
        )
    else:
        resp.raise_for_status.return_value = None
    return resp


def test_build_search_prompt_includes_preferences_fields() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    prompt = build_search_prompt(prefs, max_results=10, today="2026-12-30")

    assert "2026-12-30" in prompt
    assert "up to 10" in prompt
    assert "Power Electronics Engineer" in prompt
    assert "Jakarta" in prompt
    assert "Taiwan" in prompt
    assert "PLECS" in prompt
    assert "STM32" in prompt


def test_gemini_scanner_sends_header_key_and_parses_structured_json() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    session = MagicMock(spec=requests.Session)
    session.headers = {}

    jobs_payload = {
        "jobs": [
            {
                "company": "VoltGrid",
                "role": "Power Electronics Engineer",
                "link": "https://careers.voltgrid.example/jobs/42",
                "location": "Jakarta",
                "country": "Indonesia",
                "posted": "2026-12-29",
                "description": "DC-DC converter, PLECS simulation, STM32 firmware, Typhoon HIL.",
                "notes": "Direct match for power electronics and HIL.",
            }
        ]
    }
    api_response = _make_response(
        200,
        json_data={
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(jobs_payload)}]}}
            ]
        },
    )
    session.post.return_value = api_response

    scanner = GeminiScanner(
        api_key="test-secret-key",
        model=DEFAULT_GEMINI_MODEL,
        backoff_seconds=0.0,
        session=session,
    )
    raw_jobs = scanner.fetch_raw_jobs(prefs, max_results=5, today="2026-12-30")

    assert len(raw_jobs) == 1
    assert raw_jobs[0]["company"] == "VoltGrid"

    # Verify API key is sent in header, never in URL query string.
    call_args = session.post.call_args
    called_url = call_args.args[0]
    called_headers = call_args.kwargs["headers"]
    called_json = call_args.kwargs["json"]

    assert "test-secret-key" not in called_url
    assert called_headers["x-goog-api-key"] == "test-secret-key"
    assert called_json["tools"] == [{"google_search": {}}]
    assert called_json["generationConfig"]["responseMimeType"] == "application/json"


def test_gemini_scanner_falls_back_when_tool_and_mime_rejected() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    session = MagicMock(spec=requests.Session)
    session.headers = {}

    first_resp = _make_response(
        400,
        text='{"error":{"message":"Tool use with a response mime type: application/json is unsupported"}}',
    )
    markdown_json = (
        '```json\n{"jobs": [{"company": "DeltaLab", "role": "Embedded Engineer", '
        '"link": "https://deltalab.example/jobs/7"}]}\n```'
    )
    second_resp = _make_response(
        200,
        json_data={"candidates": [{"content": {"parts": [{"text": markdown_json}]}}]},
    )
    session.post.side_effect = [first_resp, second_resp]

    scanner = GeminiScanner(api_key="test-key", backoff_seconds=0.0, session=session)
    raw_jobs = scanner.fetch_raw_jobs(prefs, today="2026-12-30")

    assert session.post.call_count == 2
    second_body = session.post.call_args_list[1].kwargs["json"]
    assert "responseMimeType" not in second_body["generationConfig"]
    assert len(raw_jobs) == 1
    assert raw_jobs[0]["company"] == "DeltaLab"


def test_verify_and_resolve_url_handles_redirects_dead_links_and_bot_walls() -> None:
    session = MagicMock(spec=requests.Session)

    # 1. Google grounding redirect resolves to real employer URL
    session.head.return_value = _make_response(
        200, url="https://careers.acme.example/jobs/power-eng"
    )
    resolved = verify_and_resolve_url(
        "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc123",
        session=session,
    )
    assert resolved == "https://careers.acme.example/jobs/power-eng"

    # 2. Grounding redirect that fails to leave Google redirect host is rejected
    session.head.return_value = _make_response(
        200, url="https://vertexaisearch.cloud.google.com/grounding-api-redirect/stuck"
    )
    assert (
        verify_and_resolve_url(
            "https://vertexaisearch.cloud.google.com/grounding-api-redirect/stuck",
            session=session,
        )
        is None
    )

    # 3. 404 link is dropped
    session.head.return_value = _make_response(404, url="https://careers.acme.example/gone")
    assert verify_and_resolve_url("https://careers.acme.example/gone", session=session) is None

    # 4. Direct employer URL returning 405 on HEAD and 403 bot-wall on GET is kept
    session.head.return_value = _make_response(405, url="https://www.linkedin.com/jobs/view/123")
    session.get.return_value = _make_response(403, url="https://www.linkedin.com/jobs/view/123")
    assert (
        verify_and_resolve_url("https://www.linkedin.com/jobs/view/123", session=session)
        == "https://www.linkedin.com/jobs/view/123"
    )

    # 5. Unsafe scheme is rejected without network call
    assert verify_and_resolve_url("javascript:alert(1)", session=session) is None


def test_process_gemini_jobs_filters_ineligible_and_scores_valid_items() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    raw_jobs = [
        {
            "company": "Helios Grid",
            "role": "Power Electronics Engineer",
            "link": "https://careers.heliosgrid.example/jobs/101",
            "location": "Jakarta",
            "country": "Indonesia",
            "posted": "2026-12-29",
            "description": (
                "Design DC-DC and DAB converters using PLECS simulation, "
                "STM32 firmware, and Typhoon HIL validation. Electrical Engineering degree."
            ),
            "notes": "Strong match for EE fresh graduate.",
        },
        {
            "company": "SeniorCorp",
            "role": "Principal Power Electronics Engineer",
            "link": "https://careers.seniorcorp.example/jobs/999",
            "location": "Jakarta",
            "country": "Indonesia",
            "posted": "2026-12-29",
            "description": "Minimum 8+ years experience in power electronics, PLECS, STM32, HIL.",
        },
        {
            "company": "NoMatchCo",
            "role": "Marketing Coordinator",
            "link": "https://careers.nomatch.example/jobs/5",
            "location": "Jakarta",
            "country": "Indonesia",
            "posted": "2026-12-29",
            "description": "Manage social media campaigns and brand events.",
        },
    ]

    items, stats = process_gemini_jobs(
        raw_jobs,
        prefs,
        verify_links=False,
        today="2026-12-30",
    )

    assert stats["raw_count"] == 3
    assert stats["dropped_ineligible"] == 1
    assert stats["dropped_low_score"] == 1
    assert stats["accepted"] == 1
    assert len(items) == 1

    item = items[0]
    assert item["source"] == GEMINI_FEED_SOURCE
    assert item["company"] == "Helios Grid"
    assert item["role"] == "Power Electronics Engineer"
    assert item["location"] == "Jakarta, Indonesia"
    assert item["score"] >= 55
    assert item["id"].startswith("gemini:")
    assert "Strong match for EE fresh graduate." in item["notes"]


def test_merge_and_prune_feed_items_deduplicates_and_drops_stale_items() -> None:
    ref_now = datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc)
    existing = [
        {
            "id": "gemini:old",
            "company": "OldGrid",
            "role": "Power Engineer",
            "link": "https://example.com/jobs/old",
            "posted": "2026-10-01",
            "score": 80,
        },
        {
            "id": "gemini:keep",
            "company": "KeepGrid",
            "role": "Firmware Engineer",
            "link": "https://example.com/jobs/keep",
            "posted": "2026-12-15",
            "score": 72,
        },
        {
            "id": "gemini:dup",
            "company": "DupGrid",
            "role": "Control Engineer",
            "link": "https://example.com/jobs/dup?utm_source=google",
            "posted": "2026-12-20",
            "score": 65,
        },
    ]
    incoming = [
        {
            "id": "gemini:dup-new",
            "company": "DupGrid",
            "role": "Control Engineer",
            "link": "https://example.com/jobs/dup",
            "posted": "2026-12-29",
            "score": 88,
        }
    ]

    merged = merge_and_prune_feed_items(existing, incoming, max_age_days=30, now=ref_now)
    urls = [item["link"] for item in merged]

    assert len(merged) == 2
    assert "https://example.com/jobs/old" not in urls
    assert merged[0]["link"] == "https://example.com/jobs/dup"
    assert merged[0]["score"] == 88
    assert merged[1]["link"] == "https://example.com/jobs/keep"


def test_run_gemini_scan_dry_run_missing_key_and_live_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = load_settings(Path("config/example_preferences.json"))
    feed_path = tmp_path / "feeds" / "gemini.json"

    # 1. Dry run writes nothing and succeeds
    dry = run_gemini_scan(settings, dry_run=True, feed_output_path=feed_path)
    assert dry["status"] == "ok"
    assert dry["dry_run"] is True
    assert not feed_path.exists()

    # 2. Missing GEMINI_API_KEY skips gracefully
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    skipped = run_gemini_scan(settings, dry_run=False, feed_output_path=feed_path)
    assert skipped["status"] == "skipped"
    assert not feed_path.exists()

    # 3. Mocked scanner writes valid v1 JSON feed with source="gemini"
    mock_scanner = MagicMock(spec=GeminiScanner)
    mock_scanner.session = MagicMock(spec=requests.Session)
    mock_scanner.fetch_raw_jobs.return_value = [
        {
            "company": "VoltLab",
            "role": "Power Electronics Engineer",
            "link": "https://voltlab.example/jobs/1",
            "location": "Singapore",
            "country": "Singapore",
            "posted": "2026-12-29",
            "description": "Power electronics, DC-DC converter, PLECS, STM32, HIL, Electrical Engineering.",
        }
    ]

    result = run_gemini_scan(
        settings,
        dry_run=False,
        feed_output_path=feed_path,
        feed_days=30,
        gemini_scanner=mock_scanner,
        verify_links=False,
    )

    assert result["status"] == "ok"
    assert result["feed_exported"] == 1
    assert feed_path.exists()

    data = json.loads(feed_path.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["source"] == "gemini"
    assert len(data["items"]) == 1
    assert data["items"][0]["company"] == "VoltLab"


def test_cli_parser_supports_gemini_scan_mode() -> None:
    parser = build_parser()
    args = parser.parse_args(
        ["--mode", "gemini-scan", "--feed-output", "feeds/gemini.json", "--dry-run"]
    )
    assert args.mode == "gemini-scan"
    assert args.feed_output == Path("feeds/gemini.json")
    assert args.dry_run is True


def test_pick_fallback_flash_model_selects_newest_stable_text_flash() -> None:
    catalog = {
        "models": [
            {
                "name": "models/gemini-2.5-flash",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.8-flash-tts",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.8-flash-preview",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.5-flash-lite",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-3.8-flash",
                "supportedGenerationMethods": ["generateContent"],
            },
            {
                "name": "models/gemini-4.0-flash",
                "supportedGenerationMethods": ["embedContent"],
            },
        ]
    }
    picked = _pick_fallback_flash_model(catalog, exclude_model="gemini-2.5-flash")
    assert picked == "gemini-3.8-flash"


def test_gemini_scanner_discovers_fallback_model_on_404() -> None:
    prefs = load_preferences(Path("config/example_preferences.json"))
    session = MagicMock(spec=requests.Session)
    session.headers = {}

    not_found_resp = _make_response(404, text='{"error":{"message":"Model not found"}}')
    catalog_resp = _make_response(
        200,
        json_data={
            "models": [
                {
                    "name": "models/gemini-3.8-flash",
                    "supportedGenerationMethods": ["generateContent"],
                }
            ]
        },
    )
    ok_payload = {
        "jobs": [
            {
                "company": "GridNova",
                "role": "Power Electronics Engineer",
                "link": "https://gridnova.example/jobs/9",
            }
        ]
    }
    retry_resp = _make_response(
        200,
        json_data={"candidates": [{"content": {"parts": [{"text": json.dumps(ok_payload)}]}}]},
    )
    session.post.side_effect = [not_found_resp, retry_resp]
    session.get.return_value = catalog_resp

    scanner = GeminiScanner(
        api_key="test-key",
        model="gemini-retired-flash",
        backoff_seconds=0.0,
        session=session,
    )
    raw_jobs = scanner.fetch_raw_jobs(prefs, today="2026-12-30")

    assert scanner.model == "gemini-3.8-flash"
    assert session.get.call_count == 1
    assert session.post.call_count == 2
    assert "gemini-3.8-flash:generateContent" in session.post.call_args_list[1].args[0]
    assert len(raw_jobs) == 1
    assert raw_jobs[0]["company"] == "GridNova"


def test_main_returns_nonzero_when_gemini_scan_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "src.main.run_gemini_scan",
        lambda *args, **kwargs: {
            "module": "gemini-scan",
            "status": "error",
            "dry_run": False,
            "raw_found": 0,
            "accepted": 0,
            "feed_exported": 0,
            "errors": ["HTTP 404"],
        },
    )
    exit_code = main(
        ["--mode", "gemini-scan", "--config", "config/example_preferences.json"]
    )
    assert exit_code == 1
