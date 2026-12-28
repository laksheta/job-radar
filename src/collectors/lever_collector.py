"""Collector for public Lever Postings API endpoints."""

from __future__ import annotations

from typing import Any

from src.collectors.http_client import HttpClient
from src.models import JobListing
from src.processors.normalizer import normalize_date, normalize_job

LEVER_API_TEMPLATE = "https://api.lever.co/v0/postings/{site}"


class LeverCollector:
    """Collect public vacancies from a company's Lever postings API."""

    def __init__(
        self,
        site: str,
        company_name: str | None = None,
        http_client: HttpClient | None = None,
    ) -> None:
        self.site = site.strip()
        self.company_name = company_name or self.site
        self.source_name = f"Lever:{self.company_name}"
        self.http_client = http_client or HttpClient()

    def collect(self) -> list[JobListing]:
        """Fetch public postings JSON from Lever and normalize them."""
        url = LEVER_API_TEMPLATE.format(site=self.site)
        response = self.http_client.get(url, params={"mode": "json"})
        payload = response.json()
        return self.parse_payload(payload)

    def parse_payload(self, payload: list[dict[str, Any]]) -> list[JobListing]:
        """Parse a Lever postings JSON list into normalized JobListings."""
        jobs: list[JobListing] = []
        for item in payload:
            title = str(item.get("text") or "").strip()
            job_url = str(item.get("hostedUrl") or item.get("applyUrl") or "").strip()
            if not title or not job_url:
                continue

            categories = item.get("categories") or {}
            location = str(categories.get("location") or "Unknown")
            country = str(item.get("country") or "Unknown")
            description = str(item.get("descriptionPlain") or item.get("description") or "")
            date_posted = normalize_date(item.get("createdAt"))
            job_id = str(item["id"]) if item.get("id") is not None else None

            jobs.append(
                normalize_job(
                    JobListing(
                        title=title,
                        company=self.company_name,
                        location=location,
                        country=country,
                        description=description,
                        url=job_url,
                        source=self.source_name,
                        date_posted=date_posted,
                        source_job_id=job_id,
                    )
                )
            )
        return jobs
