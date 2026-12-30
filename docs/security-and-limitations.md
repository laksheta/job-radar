# Security & Limitations

[Project overview](../README.md) · [Gmail OAuth setup](gmail-setup.md) · [GitHub Actions setup](github-actions-setup.md)

This document summarizes the security boundaries, ethical collection rules, and known operational limitations of Job Radar.

## 1. Security boundaries

| Data class | Where it lives | Access boundary |
| --- | --- | --- |
| Application code, tests, workflows, sanitized examples | Public repo (`job-radar`) | Public read; write restricted to maintainer |
| Personal `preferences.json`, SQLite `job_radar.db`, scan history | Private repo (`job-radar-database`) | Private; accessed by CI via fine-grained `DATA_REPO_TOKEN` (`Contents: Read and write` on `job-radar-database` only) |
| Gmail OAuth client ID/secret, refresh token, recipient email, `DATA_REPO_TOKEN` | GitHub Actions Secrets (cloud) / gitignored `.env` (local) | Never committed to either repository; never echoed in logs |

### Gmail least-privilege design
- **Dedicated automation account:** Job Radar connects only to a dedicated Gmail account that receives selectively forwarded recruitment messages — never broad OAuth access to the user's primary inbox.
- **Minimal metadata storage:** `processed_emails` stores message ID, sender, subject, received date, classification, employer, and notification status. Full email bodies are not persisted to SQLite or printed in logs/reports.
- **Self-sent loop prevention:** Inbox queries are scoped to `in:inbox -from:me newer_than:7d` so summary reports sent by the automation account are never re-ingested as recruitment emails.
- **Repository write-access caution:** Because GitHub Actions workflows can read repository secrets, write access to the public `job-radar` repository must remain tightly restricted to trusted maintainers.

## 2. Ethical collection & compliance

- **Permitted public sources only:** Built-in collectors support standard RSS/Atom feeds, public Greenhouse job board JSON APIs, and public Lever postings APIs.
- **No access-control bypass:** Job Radar does not bypass logins, paywalls, CAPTCHAs, rate limits, or anti-bot protections, and does not auto-apply or message recruiters.
- **Resilient networking:** HTTP requests enforce timeouts, exponential backoff on transient `5xx`/network errors, fast-fail on `4xx` responses (e.g., `404`), and per-source error isolation so one broken feed never halts the rest of a scan.

## 3. Known limitations

- **Rule-based scoring is heuristic:** The `0–100` CV fit score uses transparent keyword and eligibility rules, not an authoritative hiring assessment. Always inspect the original job posting via the `Apply` link.
- **Explicit visa sponsorship only:** When a job description does not explicitly mention sponsorship, the system records `Not stated` (never inferred from international hiring language).
- **GitHub Actions schedule jitter:** Cron triggers (`02:00 UTC` / ~09:00 WIB and `02:20 UTC` / ~09:20 WIB) are best-effort and may run several minutes late during peak GitHub Actions load.
- **SQLite concurrency:** Both scheduled workflows share the `job-radar-database-sync` concurrency group (`cancel-in-progress: false`) to prevent concurrent Git pushes to `job_radar.db`.
- **Google OAuth *Testing* mode:** If the Google Cloud OAuth consent screen remains in *Testing* mode, refresh tokens expire every 7 days and require re-authorization (or publishing the app).
- **Gemini Free Tier Search Grounding cap (Pending / Paused):** `Daily Gemini Scan` (`--mode gemini-scan`) is paused on the Free Tier because `gemini-2.5-*` text endpoints are retired (`404 Not Found`) and Google Search Grounding on Gemini 3+ is capped at `0/0` requests/day (`429` quota exceeded) without a billing account.
- **Token rotation:** `DATA_REPO_TOKEN` has a finite expiration and must be rotated before expiry.

## 4. Deferred enhancements

- **Telegram Bot alerts:** Deferred by design while the Gmail-only MVP is in use; planned as an optional notification channel alongside HTML email summaries.
- **Optional AI evaluation:** Designed to remain free-first; optional LLM summarization/reranking for shortlisted roles can be layered on later with explicit cost controls.
- **Expanded job sources & matching calibration:** Scheduled as the next pass after setup completion (curating additional regional/international sources and refining keywords/weights against live listings).
