"""HTTP helper with timeouts, polite User-Agent, and retry/backoff."""

from __future__ import annotations

import logging
import time
from typing import Any

import requests

logger = logging.getLogger("job_radar.http")

DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 1.0
DEFAULT_USER_AGENT = "JobRadar/0.1 (+https://github.com/laksheta/job-radar)"
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class HttpClient:
    """Thin wrapper around requests.Session with retries and timeouts."""

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        user_agent: str = DEFAULT_USER_AGENT,
        session: requests.Session | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_retries = max(1, max_retries)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", user_agent)

    def get(self, url: str, params: dict[str, Any] | None = None) -> requests.Response:
        """Perform a GET request with exponential backoff on transient failures."""
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    last_error = requests.HTTPError(
                        f"HTTP {response.status_code} for {url}", response=response
                    )
                    if attempt < self.max_retries:
                        delay = self.backoff_seconds * (2 ** (attempt - 1))
                        logger.warning(
                            "Retryable HTTP %d from %s (attempt %d/%d); waiting %.1fs",
                            response.status_code,
                            url,
                            attempt,
                            self.max_retries,
                            delay,
                        )
                        if delay > 0:
                            time.sleep(delay)
                        continue
                    response.raise_for_status()

                response.raise_for_status()
                return response
            except requests.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else None
                if status is not None and status not in RETRYABLE_STATUS_CODES:
                    raise
                last_error = exc
                if attempt < self.max_retries:
                    delay = self.backoff_seconds * (2 ** (attempt - 1))
                    logger.warning(
                        "HTTP error for %s (attempt %d/%d): %s; waiting %.1fs",
                        url,
                        attempt,
                        self.max_retries,
                        exc,
                        delay,
                    )
                    if delay > 0:
                        time.sleep(delay)
                    continue
                raise
            except requests.RequestException as exc:
                last_error = exc
                if attempt < self.max_retries:
                    delay = self.backoff_seconds * (2 ** (attempt - 1))
                    logger.warning(
                        "Request error for %s (attempt %d/%d): %s; waiting %.1fs",
                        url,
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
