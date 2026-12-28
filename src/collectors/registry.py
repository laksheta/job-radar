"""Registry and error-isolated runner for configured job collectors."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Sequence

from src.collectors.base import JobCollector
from src.collectors.greenhouse_collector import GreenhouseCollector
from src.collectors.http_client import HttpClient
from src.collectors.lever_collector import LeverCollector
from src.collectors.rss_collector import RSSCollector
from src.models import JobListing

logger = logging.getLogger("job_radar.collectors")


@dataclass(slots=True)
class CollectionResult:
    """Aggregated outcome of running all configured job collectors."""

    jobs: list[JobListing] = field(default_factory=list)
    sources_attempted: int = 0
    sources_succeeded: int = 0
    errors: list[str] = field(default_factory=list)


def build_collectors_from_config(
    sources_config: dict[str, Any],
    http_client: HttpClient | None = None,
) -> list[JobCollector]:
    """Instantiate enabled collectors from the preferences 'sources' dictionary."""
    client = http_client or HttpClient()
    collectors: list[JobCollector] = []

    for entry in sources_config.get("rss_feeds", []):
        if not isinstance(entry, dict) or not entry.get("enabled", True):
            continue
        url = str(entry.get("url") or "").strip()
        if not url:
            continue
        collectors.append(
            RSSCollector(
                feed_url=url,
                source_name=str(entry.get("name") or "RSS Feed"),
                default_company=str(entry.get("company") or "Unknown"),
                default_location=str(entry.get("location") or "Unknown"),
                http_client=client,
            )
        )

    for entry in sources_config.get("greenhouse_boards", []):
        if not isinstance(entry, dict) or not entry.get("enabled", True):
            continue
        board_token = str(entry.get("board_token") or "").strip()
        if not board_token:
            continue
        collectors.append(
            GreenhouseCollector(
                board_token=board_token,
                company_name=entry.get("company"),
                http_client=client,
            )
        )

    for entry in sources_config.get("lever_sites", []):
        if not isinstance(entry, dict) or not entry.get("enabled", True):
            continue
        site = str(entry.get("site") or "").strip()
        if not site:
            continue
        collectors.append(
            LeverCollector(
                site=site,
                company_name=entry.get("company"),
                http_client=client,
            )
        )

    return collectors


def run_collectors(collectors: Sequence[JobCollector]) -> CollectionResult:
    """Execute each collector independently so one failure does not stop others."""
    result = CollectionResult(sources_attempted=len(collectors))

    for collector in collectors:
        try:
            collected = collector.collect()
            result.jobs.extend(collected)
            result.sources_succeeded += 1
            logger.info(
                "Collector '%s' succeeded (%d job(s)).",
                collector.source_name,
                len(collected),
            )
        except Exception as exc:
            error_msg = f"{collector.source_name}: {exc}"
            result.errors.append(error_msg)
            logger.error("Collector '%s' failed: %s", collector.source_name, exc)

    return result
