"""RSS 2.0 and Atom feed collector for permitted job feeds and Google Alerts."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from src.collectors.http_client import HttpClient
from src.models import JobListing
from src.processors.normalizer import clean_text, normalize_job

ATOM_NS = "{http://www.w3.org/2005/Atom}"


def _child_text(element: ET.Element, *tag_names: str) -> str:
    for tag in tag_names:
        child = element.find(tag)
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _parse_title_and_company(raw_title: str, default_company: str) -> tuple[str, str]:
    """Extract (title, company) when feed titles use 'Role - Company' or 'Role at Company'."""
    cleaned = clean_text(raw_title)
    if default_company and default_company != "Unknown":
        return cleaned, default_company

    for separator in (" at ", " - ", " | "):
        if separator in cleaned:
            left, right = cleaned.split(separator, 1)
            if left.strip() and right.strip():
                return left.strip(), right.strip()

    return cleaned, default_company or "Unknown"


class RSSCollector:
    """Collect vacancies from a permitted RSS 2.0 or Atom feed URL."""

    def __init__(
        self,
        feed_url: str,
        source_name: str = "RSS Feed",
        default_company: str = "Unknown",
        default_location: str = "Unknown",
        http_client: HttpClient | None = None,
    ) -> None:
        self.feed_url = feed_url
        self.source_name = source_name
        self.default_company = default_company
        self.default_location = default_location
        self.http_client = http_client or HttpClient()

    def collect(self) -> list[JobListing]:
        """Fetch and parse the feed into normalized JobListing records."""
        response = self.http_client.get(self.feed_url)
        return self.parse_feed(response.text)

    def parse_feed(self, xml_content: str) -> list[JobListing]:
        """Parse RSS 2.0 or Atom XML text into normalized JobListing records."""
        root = ET.fromstring(xml_content)
        jobs: list[JobListing] = []

        # RSS 2.0: <rss><channel><item>
        items = root.findall("./channel/item")
        if items:
            for item in items:
                raw_title = _child_text(item, "title")
                link = _child_text(item, "link")
                if not raw_title or not link:
                    continue

                title, company = _parse_title_and_company(raw_title, self.default_company)
                description = _child_text(item, "description")
                pub_date = _child_text(item, "pubDate") or None
                guid = _child_text(item, "guid") or None
                location = _child_text(item, "location") or self.default_location

                jobs.append(
                    normalize_job(
                        JobListing(
                            title=title,
                            company=company,
                            location=location,
                            country="Unknown",
                            description=description,
                            url=link,
                            source=self.source_name,
                            date_posted=pub_date,
                            source_job_id=guid,
                        )
                    )
                )
            return jobs

        # Atom: <feed xmlns="http://www.w3.org/2005/Atom"><entry>
        entries = root.findall(f"{ATOM_NS}entry") or root.findall("entry")
        for entry in entries:
            raw_title = _child_text(entry, f"{ATOM_NS}title", "title")
            link_el = entry.find(f"{ATOM_NS}link")
            if link_el is None:
                link_el = entry.find("link")
            link = ""
            if link_el is not None:
                link = (link_el.attrib.get("href") or link_el.text or "").strip()

            if not raw_title or not link:
                continue

            title, company = _parse_title_and_company(raw_title, self.default_company)
            description = _child_text(
                entry,
                f"{ATOM_NS}content",
                f"{ATOM_NS}summary",
                "content",
                "summary",
            )
            date_posted = (
                _child_text(
                    entry,
                    f"{ATOM_NS}published",
                    f"{ATOM_NS}updated",
                    "published",
                    "updated",
                )
                or None
            )
            entry_id = _child_text(entry, f"{ATOM_NS}id", "id") or None

            jobs.append(
                normalize_job(
                    JobListing(
                        title=title,
                        company=company,
                        location=self.default_location,
                        country="Unknown",
                        description=description,
                        url=link,
                        source=self.source_name,
                        date_posted=date_posted,
                        source_job_id=entry_id,
                    )
                )
            )

        return jobs
