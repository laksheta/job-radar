"""Base protocol for permitted job source collectors."""

from __future__ import annotations

from typing import Protocol

from src.models import JobListing


class JobCollector(Protocol):
    """Interface implemented by all job source collectors."""

    source_name: str

    def collect(self) -> list[JobListing]:
        """Collect and return normalized job listings from the source."""
        ...
