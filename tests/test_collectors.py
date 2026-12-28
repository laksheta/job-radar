"""Unit tests for RSS, Greenhouse, Lever collectors, HTTP retries, and registry."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import requests

from src.collectors.greenhouse_collector import GreenhouseCollector
from src.collectors.http_client import HttpClient
from src.collectors.lever_collector import LeverCollector
from src.collectors.registry import build_collectors_from_config, run_collectors
from src.collectors.rss_collector import RSSCollector
from src.config import load_settings
from src.main import run_job_scan
from src.models import JobListing, VisaSponsorshipStatus

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Engineering Jobs</title>
    <item>
      <title>Power Electronics Engineer - Nusantara Power</title>
      <link>https://careers.example.com/jobs/101?utm_source=rss</link>
      <description>&lt;p&gt;Dual Active Bridge converter and PLECS simulation.&lt;/p&gt;</description>
      <pubDate>Mon, 28 Dec 2026 02:00:00 +0000</pubDate>
      <guid>rss-101</guid>
      <location>Jakarta, Indonesia</location>
    </item>
  </channel>
</rss>
"""

SAMPLE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Google Alerts - HIL Engineer</title>
  <entry>
    <id>atom-202</id>
    <title>HIL Validation Engineer at GridTech</title>
    <link href="https://gridtech.example.com/jobs/202?ref=alert" />
    <summary>Typhoon HIL validation for power converters.</summary>
    <updated>2026-12-28T03:00:00Z</updated>
  </entry>
</feed>
"""

SAMPLE_GREENHOUSE_PAYLOAD = {
    "jobs": [
        {
            "id": 9001,
            "title": "Firmware Engineer (STM32)",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/9001?gh_src=board",
            "location": {"name": "Penang, Malaysia"},
            "content": "<p>Develop real-time converter control firmware on STM32.</p>",
            "updated_at": "2026-12-28T01:30:00-05:00",
        }
    ]
}

SAMPLE_LEVER_PAYLOAD = [
    {
        "id": "lev-555",
        "text": "Control Systems Engineer",
        "hostedUrl": "https://jobs.lever.co/volt/lev-555?lever-source=web",
        "categories": {"location": "Singapore"},
        "descriptionPlain": "Design closed-loop control for DC-DC converters.",
        "createdAt": 1798416000000,
    }
]


def test_rss_collector_parses_rss2_and_normalizes() -> None:
    collector = RSSCollector("https://example.com/rss", source_name="Test RSS")
    jobs = collector.parse_feed(SAMPLE_RSS)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.title == "Power Electronics Engineer"
    assert job.company == "Nusantara Power"
    assert job.country == "Indonesia"
    assert job.url == "https://careers.example.com/jobs/101"
    assert job.date_posted == "2026-12-28"
    assert job.source_job_id == "rss-101"
    assert job.visa_sponsorship is VisaSponsorshipStatus.NOT_STATED


def test_rss_collector_parses_atom_feed() -> None:
    collector = RSSCollector(
        "https://example.com/atom",
        source_name="Google Alerts",
        default_location="Vietnam",
    )
    jobs = collector.parse_feed(SAMPLE_ATOM)

    assert len(jobs) == 1
    assert jobs[0].title == "HIL Validation Engineer"
    assert jobs[0].company == "GridTech"
    assert jobs[0].country == "Vietnam"
    assert jobs[0].url == "https://gridtech.example.com/jobs/202"


def test_greenhouse_collector_parses_payload() -> None:
    collector = GreenhouseCollector("acme", company_name="Acme Power")
    jobs = collector.parse_payload(SAMPLE_GREENHOUSE_PAYLOAD)

    assert len(jobs) == 1
    assert jobs[0].title == "Firmware Engineer (STM32)"
    assert jobs[0].company == "Acme Power"
    assert jobs[0].country == "Malaysia"
    assert jobs[0].url == "https://boards.greenhouse.io/acme/jobs/9001"
    assert jobs[0].source_job_id == "9001"
    assert "STM32" in jobs[0].description


def test_lever_collector_parses_payload() -> None:
    collector = LeverCollector("volt", company_name="Volt Systems")
    jobs = collector.parse_payload(SAMPLE_LEVER_PAYLOAD)

    assert len(jobs) == 1
    assert jobs[0].title == "Control Systems Engineer"
    assert jobs[0].company == "Volt Systems"
    assert jobs[0].country == "Singapore"
    assert jobs[0].url == "https://jobs.lever.co/volt/lev-555"
    assert jobs[0].date_posted == "2026-12-28"


def test_http_client_retries_on_transient_503_then_succeeds() -> None:
    fail_resp = MagicMock(spec=requests.Response)
    fail_resp.status_code = 503

    ok_resp = MagicMock(spec=requests.Response)
    ok_resp.status_code = 200
    ok_resp.raise_for_status.return_value = None

    mock_session = MagicMock(spec=requests.Session)
    mock_session.headers = {}
    mock_session.get.side_effect = [fail_resp, ok_resp]

    client = HttpClient(
        timeout=5.0,
        max_retries=3,
        backoff_seconds=0.0,
        session=mock_session,
    )
    response = client.get("https://example.com/jobs")

    assert response is ok_resp
    assert mock_session.get.call_count == 2


def test_http_client_does_not_retry_404_client_errors() -> None:
    not_found = MagicMock(spec=requests.Response)
    not_found.status_code = 404
    not_found.raise_for_status.side_effect = requests.HTTPError(
        "404 Not Found", response=not_found
    )

    mock_session = MagicMock(spec=requests.Session)
    mock_session.headers = {}
    mock_session.get.return_value = not_found

    client = HttpClient(
        timeout=5.0,
        max_retries=3,
        backoff_seconds=0.0,
        session=mock_session,
    )

    try:
        client.get("https://example.com/missing")
        assert False, "Expected HTTPError"
    except requests.HTTPError:
        pass

    assert mock_session.get.call_count == 1


def test_run_collectors_isolates_failures() -> None:
    class FailingCollector:
        source_name = "Broken Source"

        def collect(self) -> list[JobListing]:
            raise requests.Timeout("timed out")

    class HealthyCollector:
        source_name = "Healthy Source"

        def collect(self) -> list[JobListing]:
            return [
                JobListing(
                    title="Power Conversion Engineer",
                    company="Good Co",
                    location="Singapore",
                    country="Singapore",
                    description="DAB converter design",
                    url="https://good.example.com/1",
                    source=self.source_name,
                )
            ]

    result = run_collectors([FailingCollector(), HealthyCollector()])

    assert result.sources_attempted == 2
    assert result.sources_succeeded == 1
    assert len(result.jobs) == 1
    assert len(result.errors) == 1
    assert "Broken Source" in result.errors[0]


def test_build_collectors_respects_enabled_flag() -> None:
    sources = {
        "rss_feeds": [
            {"name": "Enabled RSS", "url": "https://example.com/a.xml", "enabled": True},
            {"name": "Disabled RSS", "url": "https://example.com/b.xml", "enabled": False},
        ],
        "greenhouse_boards": [
            {"company": "Acme", "board_token": "acme", "enabled": True},
        ],
        "lever_sites": [
            {"company": "Volt", "site": "volt", "enabled": False},
        ],
    }

    collectors = build_collectors_from_config(sources)
    assert len(collectors) == 2
    assert collectors[0].source_name == "Enabled RSS"
    assert collectors[1].source_name == "Greenhouse:Acme"


def test_run_job_scan_saves_json_output_when_requested(tmp_path: Path) -> None:
    settings = load_settings(config_path=Path("config/example_preferences.json"))
    output_file = tmp_path / "sample_jobs.json"
    db_file = tmp_path / "test_job_radar.db"
    report_file = tmp_path / "report.md"

    summary = run_job_scan(
        settings,
        dry_run=False,
        output_path=output_file,
        db_path=db_file,
        report_path=report_file,
    )

    assert summary["status"] == "ok"
    assert summary["sources_attempted"] == 0
    assert output_file.is_file()
    assert db_file.is_file()
    assert report_file.is_file()
    assert json.loads(output_file.read_text(encoding="utf-8")) == []
