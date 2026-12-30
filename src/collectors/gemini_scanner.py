"""Gemini API + Google Search Grounding job scanner for Job Tracker v1 feeds."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse

import requests

from src.models import JobListing, VisaSponsorshipStatus
from src.notifications.feed_exporter import (
    FEED_VERSION,
    MAX_DESCRIPTION_CHARS,
    _clean_text,
    _extract_date_yyyy_mm_dd,
    _format_location,
    _safe_http_url,
    _truncate_description,
)
from src.processors.deduplication import deduplicate_jobs
from src.processors.job_scorer import evaluate_job
from src.processors.normalizer import normalize_url

logger = logging.getLogger("job_radar.gemini")

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash-lite"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_FEED_SOURCE = "gemini"
DEFAULT_TIMEOUT_SECONDS = 45.0
DEFAULT_LINK_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 2.0
DEFAULT_MAX_RESULTS = 15
DEFAULT_USER_AGENT = "JobRadar/0.1 (+https://github.com/laksheta/job-radar)"
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
DEAD_LINK_STATUS_CODES = frozenset({404, 410})
GROUNDING_REDIRECT_HOST = "vertexaisearch.cloud.google.com"
_EXCLUDED_MODEL_SUBSTRINGS = (
    "audio",
    "tts",
    "image",
    "video",
    "vision",
    "embedding",
    "robotics",
    "computer-use",
    "live",
)
_MODEL_VERSION_RE = re.compile(r"gemini-(\d+)(?:\.(\d+))?")

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "jobs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "company": {"type": "STRING"},
                    "role": {"type": "STRING"},
                    "link": {"type": "STRING"},
                    "location": {"type": "STRING"},
                    "country": {"type": "STRING"},
                    "posted": {"type": "STRING"},
                    "description": {"type": "STRING"},
                    "notes": {"type": "STRING"},
                },
                "required": ["company", "role", "link"],
            },
        }
    },
    "required": ["jobs"],
}


def build_search_prompt(
    preferences: Mapping[str, Any],
    max_results: int = DEFAULT_MAX_RESULTS,
    today: str | None = None,
) -> str:
    """Build a structured web-search prompt for Gemini from preferences.json."""
    date_str = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    target_roles = [str(r).strip() for r in preferences.get("target_roles", []) if str(r).strip()]
    locations_cfg = preferences.get("target_locations", {}) or {}
    priority_locs = [str(loc).strip() for loc in locations_cfg.get("priority", []) if str(loc).strip()]
    regional_locs = [str(loc).strip() for loc in locations_cfg.get("regional", []) if str(loc).strip()]
    keywords = [str(kw).strip() for kw in preferences.get("technical_keywords", []) if str(kw).strip()]

    roles_text = ", ".join(target_roles) if target_roles else "Electrical / Embedded / Power Electronics Engineer"
    priority_text = ", ".join(priority_locs) if priority_locs else "Indonesia"
    regional_text = ", ".join(regional_locs) if regional_locs else "Singapore, Malaysia, Taiwan"
    keywords_text = ", ".join(keywords) if keywords else "power electronics, embedded firmware, control systems"

    return (
        f"Today's date is {date_str}. Search the live web for up to {max_results} currently open, "
        f"real job postings for an early-career Electrical Engineering graduate (0 to 3 years of experience).\n\n"
        f"Target roles: {roles_text}\n"
        f"Priority locations: {priority_text}\n"
        f"Regional locations: {regional_text}\n"
        f"Technical focus keywords: {keywords_text}\n\n"
        "Strict rules:\n"
        "1. Only include real, currently active job postings found via Google Search. Never invent jobs or URLs.\n"
        "2. Exclude Senior, Principal, Lead, Manager, Director, or roles requiring more than 3 years of experience.\n"
        "3. Provide the direct job posting URL in `link`.\n"
        "4. Never claim visa sponsorship unless the posting explicitly confirms it.\n"
        "5. Format `posted` as YYYY-MM-DD when available, otherwise leave it as an empty string.\n"
        "6. Keep `description` concise (2-4 sentences summarizing key technical requirements from the posting) "
        "and `notes` brief (1 short sentence on why it matches).\n"
        '7. Return ONLY valid JSON matching: {"jobs": [{"company": "...", "role": "...", "link": "https://...", '
        '"location": "...", "country": "...", "posted": "YYYY-MM-DD", "description": "...", "notes": "..."}]}.'
    )


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from Gemini text, stripping Markdown fences if present."""
    text = raw_text.strip()
    if not text:
        return {"jobs": []}

    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(text[start : end + 1])

    if isinstance(parsed, list):
        return {"jobs": parsed}
    if isinstance(parsed, dict):
        return parsed
    return {"jobs": []}


def _is_grounding_redirect(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == GROUNDING_REDIRECT_HOST or host.endswith(f".{GROUNDING_REDIRECT_HOST}")


def verify_and_resolve_url(
    url: str,
    session: requests.Session | None = None,
    timeout: float = DEFAULT_LINK_TIMEOUT_SECONDS,
) -> str | None:
    """Resolve redirects (especially Google Search grounding links) and drop dead/unsafe URLs."""
    safe_url = _safe_http_url(url)
    if not safe_url:
        return None

    client = session or requests.Session()
    headers = {"User-Agent": DEFAULT_USER_AGENT}
    is_redirect_wrapper = _is_grounding_redirect(safe_url)

    try:
        response = client.head(
            safe_url,
            allow_redirects=True,
            timeout=timeout,
            headers=headers,
        )
        if response.status_code in (400, 403, 405, 501):
            response = client.get(
                safe_url,
                allow_redirects=True,
                timeout=timeout,
                headers=headers,
                stream=True,
            )
            response.close()
    except requests.RequestException as exc:
        logger.debug("Link verification failed for %s: %s", safe_url, exc)
        return None

    final_url = _safe_http_url(response.url or safe_url)
    if not final_url:
        return None

    # Grounding redirect links must resolve to an external destination URL.
    if is_redirect_wrapper and _is_grounding_redirect(final_url):
        logger.debug("Grounding redirect did not resolve to target site: %s", safe_url)
        return None

    if response.status_code in DEAD_LINK_STATUS_CODES or response.status_code >= 500:
        logger.debug("Dropping dead/server-error link (%d): %s", response.status_code, final_url)
        return None

    # Keep 2xx/3xx and bot-walled 401/403/429 on direct employer/board URLs.
    return final_url


def _extract_api_error_detail(response: requests.Response) -> str:
    """Extract a concise error message from a failed Gemini API response."""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            err = payload.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"]).strip()[:400]
    except Exception:
        pass
    text = (response.text or "").strip()
    return text[:400] if text else f"HTTP {response.status_code}"


def _stable_gemini_id(url: str) -> str:
    norm = normalize_url(url).lower() or url.strip().lower()
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:12]
    return f"{GEMINI_FEED_SOURCE}:{digest}"


def _pick_fallback_flash_model(
    models_payload: Mapping[str, Any],
    exclude_model: str = "",
) -> str | None:
    """Select the newest active Gemini Flash text model from a /v1beta/models response."""
    models = models_payload.get("models")
    if not isinstance(models, list):
        return None

    candidates: list[tuple[tuple[int, int, int, int, str], str]] = []
    excluded_lower = exclude_model.strip().lower()

    for entry in models:
        if not isinstance(entry, dict):
            continue
        raw_name = str(entry.get("name") or "").strip()
        model_id = raw_name.removeprefix("models/").strip()
        if not model_id:
            continue

        lower = model_id.lower()
        if lower == excluded_lower or not lower.startswith("gemini-") or "flash" not in lower:
            continue
        if any(token in lower for token in _EXCLUDED_MODEL_SUBSTRINGS):
            continue

        methods = entry.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue

        ver_match = _MODEL_VERSION_RE.search(lower)
        major = int(ver_match.group(1)) if ver_match else 0
        minor = int(ver_match.group(2) or 0) if ver_match else 0
        is_stable = 0 if ("preview" in lower or "exp" in lower) else 1
        is_latest_alias = 1 if "latest" in lower else 0
        candidates.append(((is_stable, major, minor, is_latest_alias, lower), model_id))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


class GeminiScanner:
    """Client for querying the Gemini REST API with Google Search Grounding."""

    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_GEMINI_MODEL,
        api_base: str = GEMINI_API_BASE,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_GEMINI_MODEL
        self.api_base = api_base.rstrip("/")
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", DEFAULT_USER_AGENT)

    @classmethod
    def from_env(cls, session: requests.Session | None = None) -> GeminiScanner | None:
        """Build a GeminiScanner from GEMINI_API_KEY (and optional GEMINI_MODEL)."""
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            return None
        model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
        return cls(api_key=api_key, model=model, session=session)

    def _endpoint(self) -> str:
        return f"{self.api_base}/{self.model}:generateContent"

    def _post_with_retries(self, payload: dict[str, Any]) -> requests.Response:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        last_error: Exception | None = None
        url = self._endpoint()

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )
                if response.status_code in RETRYABLE_STATUS_CODES:
                    last_error = requests.HTTPError(
                        f"Gemini API HTTP {response.status_code}",
                        response=response,
                    )
                    if attempt < self.max_retries:
                        delay = self.backoff_seconds * (2 ** (attempt - 1))
                        logger.warning(
                            "Retryable Gemini API HTTP %d (attempt %d/%d): %s; waiting %.1fs",
                            response.status_code,
                            attempt,
                            self.max_retries,
                            _extract_api_error_detail(response),
                            delay,
                        )
                        if delay > 0:
                            time.sleep(delay)
                        continue
                    logger.error(
                        "Gemini API HTTP %d after %d attempts: %s",
                        response.status_code,
                        self.max_retries,
                        _extract_api_error_detail(response),
                    )
                    response.raise_for_status()
                return response
            except requests.RequestException as exc:
                last_error = exc
                if attempt < self.max_retries:
                    delay = self.backoff_seconds * (2 ** (attempt - 1))
                    logger.warning(
                        "Gemini API request error (attempt %d/%d): %s; waiting %.1fs",
                        attempt,
                        self.max_retries,
                        exc,
                        delay,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise

        assert last_error is not None
        raise last_error

    def _build_request_body(self, prompt: str, structured_json: bool = True) -> dict[str, Any]:
        gen_config: dict[str, Any] = {"temperature": 0.2}
        if structured_json:
            gen_config["responseMimeType"] = "application/json"
            gen_config["responseSchema"] = RESPONSE_SCHEMA

        return {
            "contents": [{"parts": [{"text": prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": gen_config,
        }

    def _discover_fallback_model(self) -> str | None:
        """Query the Gemini models catalog to find an active Flash model if the configured one 404s."""
        try:
            response = self.session.get(
                self.api_base,
                headers={"x-goog-api-key": self.api_key},
                timeout=self.timeout,
            )
            response.raise_for_status()
            return _pick_fallback_flash_model(response.json(), exclude_model=self.model)
        except Exception as exc:
            logger.warning("Could not discover fallback Gemini model: %s", exc)
            return None

    def fetch_raw_jobs(
        self,
        preferences: Mapping[str, Any],
        max_results: int = DEFAULT_MAX_RESULTS,
        today: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query Gemini with Google Search Grounding and return parsed raw job dicts."""
        prompt = build_search_prompt(preferences, max_results=max_results, today=today)
        response = self._post_with_retries(self._build_request_body(prompt, structured_json=True))

        # Auto-discover an active Flash model if the configured model has been retired (404).
        if response.status_code == 404:
            fallback_model = self._discover_fallback_model()
            if fallback_model:
                logger.warning(
                    "Configured Gemini model '%s' returned 404; retrying with discovered model '%s'.",
                    self.model,
                    fallback_model,
                )
                self.model = fallback_model
                response = self._post_with_retries(
                    self._build_request_body(prompt, structured_json=True)
                )

        # Graceful fallback if the API rejects combining google_search + responseMimeType.
        if response.status_code == 400:
            body_lower = (response.text or "").lower()
            if any(
                hint in body_lower
                for hint in ("mime", "response_schema", "responseschema", "tool use", "json")
            ):
                logger.info(
                    "Gemini API rejected structured JSON with search tool; retrying in plain-text JSON mode."
                )
                response = self._post_with_retries(
                    self._build_request_body(prompt, structured_json=False)
                )

        if response.status_code >= 400:
            logger.error(
                "Gemini API HTTP %d error detail: %s",
                response.status_code,
                _extract_api_error_detail(response),
            )
        response.raise_for_status()
        data = response.json()

        candidates = data.get("candidates") or []
        if not candidates:
            logger.warning("Gemini API returned no candidates.")
            return []

        parts = (candidates[0].get("content") or {}).get("parts") or []
        text_chunks = [str(part.get("text", "")) for part in parts if isinstance(part, dict) and part.get("text")]
        combined_text = "\n".join(text_chunks).strip()
        if not combined_text:
            logger.warning("Gemini API returned empty text content.")
            return []

        parsed = _extract_json_payload(combined_text)
        raw_jobs = parsed.get("jobs")
        if not isinstance(raw_jobs, list):
            return []

        return [item for item in raw_jobs if isinstance(item, dict)]


def process_gemini_jobs(
    raw_jobs: Sequence[Mapping[str, Any]],
    preferences: dict[str, Any],
    verify_links: bool = True,
    session: requests.Session | None = None,
    min_score: int | None = None,
    today: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Verify links, deduplicate, score/filter with evaluate_job(), and map to v1 feed items."""
    default_date = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    resolved_min_score = (
        int(preferences.get("match_thresholds", {}).get("potential", 55))
        if min_score is None
        else int(min_score)
    )

    stats = {
        "raw_count": len(raw_jobs),
        "dropped_invalid": 0,
        "dropped_links": 0,
        "dropped_ineligible": 0,
        "dropped_low_score": 0,
        "accepted": 0,
    }

    listings: list[JobListing] = []
    notes_by_url: dict[str, str] = {}

    for raw in raw_jobs:
        company = _clean_text(raw.get("company"))
        role = _clean_text(raw.get("role") or raw.get("title"))
        raw_link = _clean_text(raw.get("link") or raw.get("url"))

        if not company or not role or not raw_link:
            stats["dropped_invalid"] += 1
            continue

        resolved_link = (
            verify_and_resolve_url(raw_link, session=session)
            if verify_links
            else _safe_http_url(raw_link) or None
        )
        if not resolved_link:
            stats["dropped_links"] += 1
            continue

        location = _clean_text(raw.get("location"))
        country = _clean_text(raw.get("country"))
        posted = _extract_date_yyyy_mm_dd(raw.get("posted") or raw.get("date_posted")) or default_date
        description = _clean_text(raw.get("description"))
        gemini_note = _clean_text(raw.get("notes"))

        listing = JobListing(
            title=role,
            company=company,
            location=location,
            country=country,
            description=description,
            url=resolved_link,
            source=GEMINI_FEED_SOURCE,
            date_posted=posted,
            source_job_id=_stable_gemini_id(resolved_link),
        )
        listings.append(listing)
        if gemini_note:
            notes_by_url[normalize_url(resolved_link).lower()] = gemini_note

    unique_listings = deduplicate_jobs(listings)
    feed_items: list[dict[str, Any]] = []

    for job in unique_listings:
        evaluation = evaluate_job(job, preferences)
        if not evaluation.eligible:
            stats["dropped_ineligible"] += 1
            continue
        if evaluation.score < resolved_min_score:
            stats["dropped_low_score"] += 1
            continue

        item: dict[str, Any] = {
            "id": job.source_job_id or _stable_gemini_id(job.url),
            "company": job.company,
            "role": job.title,
            "link": job.url,
            "source": GEMINI_FEED_SOURCE,
        }

        formatted_loc = _format_location(job.location, job.country)
        if formatted_loc:
            item["location"] = formatted_loc

        if job.date_posted:
            item["posted"] = job.date_posted

        item["score"] = int(evaluation.score)

        note_parts: list[str] = []
        if evaluation.match_category:
            note_parts.append(evaluation.match_category)
        if evaluation.visa_sponsorship == VisaSponsorshipStatus.CONFIRMED:
            note_parts.append("Visa sponsorship: Confirmed")
        extra_note = notes_by_url.get(normalize_url(job.url).lower(), "")
        if extra_note:
            note_parts.append(extra_note)
        elif evaluation.eligibility_notes:
            note_parts.append(evaluation.eligibility_notes)
        if note_parts:
            item["notes"] = " · ".join(note_parts)

        desc = _truncate_description(job.description, MAX_DESCRIPTION_CHARS)
        if desc:
            item["description"] = desc

        feed_items.append(item)

    stats["accepted"] = len(feed_items)
    return feed_items, stats


def load_existing_feed_items(feed_path: Path) -> list[dict[str, Any]]:
    """Load existing items from a prior v1 feed file if present."""
    if not feed_path.is_file():
        return []
    try:
        data = json.loads(feed_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read existing feed %s (%s); starting fresh.", feed_path, exc)
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def merge_and_prune_feed_items(
    existing_items: Sequence[Mapping[str, Any]],
    new_items: Sequence[Mapping[str, Any]],
    max_age_days: int = 30,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Merge new and existing feed items, deduplicate by URL, and prune items older than max_age_days."""
    ref_now = now or datetime.now(timezone.utc)
    cutoff_date = (ref_now - timedelta(days=max(1, max_age_days))).date()

    by_url: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    # Process new items first so fresher metadata/scores take precedence.
    for raw in (*new_items, *existing_items):
        link = _safe_http_url(raw.get("link"))
        company = _clean_text(raw.get("company"))
        role = _clean_text(raw.get("role"))
        if not link or not company or not role:
            continue

        posted_str = _extract_date_yyyy_mm_dd(raw.get("posted"))
        if posted_str:
            try:
                posted_date = datetime.strptime(posted_str, "%Y-%m-%d").date()
                if posted_date < cutoff_date:
                    continue
            except ValueError:
                pass

        norm_key = normalize_url(link).lower()
        if norm_key in by_url:
            continue

        by_url[norm_key] = dict(raw)
        order.append(norm_key)

    merged = [by_url[key] for key in order]
    merged.sort(
        key=lambda item: (
            _extract_date_yyyy_mm_dd(item.get("posted")),
            int(item.get("score") or 0),
        ),
        reverse=True,
    )
    return merged


def export_gemini_feed(
    items: Sequence[Mapping[str, Any]],
    output_path: Path,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Write a Job Tracker v1 JSON feed file for source='gemini'."""
    timestamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "version": FEED_VERSION,
        "source": GEMINI_FEED_SOURCE,
        "generated_at": timestamp,
        "items": [dict(item) for item in items],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    logger.info("Exported %d Gemini job(s) to v1 feed %s", len(payload["items"]), output_path)
    return payload
