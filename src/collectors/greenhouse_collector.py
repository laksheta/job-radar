"""Collector for public Greenhouse Job Board API endpoints."""

from __future__ import annotations

from typing import Any

from src.collectors.http_client import HttpClient
from src.models import JobListing
from src.processors.normalizer import normalize_job

GREENHOUSE_API_TEMPLATE = "https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"


class GreenhouseCollector:
    """Collect public vacancies from a company's Greenhouse job board API."""

    def __init__(
        self,
        board_token: str,
        company_name: str | None = None,
        http_client: HttpClient | None = None,
    ) -> None:
        self.board_token = board_token.strip()
        self.company_name = company_name or self.board_token
        self.source_name = f"Greenhouse:{self.company_name}"
        self.http_client = http_client or HttpClient()

    def collect(self) -> list[JobListing]:
        """Fetch public postings JSON from Greenhouse and normalize them."""
        url = GREENHOUSE_API_TEMPLATE.format(board_token=self.board_token)
        response = self.http_client.get(url, params={"content": "true"})
        payload = response.json()
        return self.parse_payload(payload)

    def parse_payload(self, payload: dict[str, Any]) -> list[JobListing]:
        """Parse a Greenhouse jobs API JSON response into normalized JobListings."""
        jobs: list[JobListing] = []
        for item in payload.get("jobs", []):
            title = str(item.get("title") or "").strip()
            job_url = str(item.get("absolute_url") or "").strip()
            if not title or not job_url:
                continue

            location_obj = item.get("location") or {}
            location = str(location_obj.get("name") or "Unknown")
            description = str(item.get("content") or "")
            date_posted = item.get("updated_at") or item.get("first_published")
            job_id = str(item["id"]) if item.get("id") is not None else None

            jobs.append(
                normalize_job(
                    JobListing(
                        title=title,
                        company=self.company_name,
                        location=location,
                        country="Unknown",
                        description=description,
                        url=job_url,
                        source=self.source_name,
                        date_posted=str(date_posted) if date_posted else None,
                        source_job_id=job_id,
                    )
                )
            )
        return jobs
