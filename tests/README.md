# Validation plan and results

[Project overview](../README.md)

## Next step / Blockers

- Populate real job sources in `job-radar-database/config/preferences.json` (Greenhouse, Lever, RSS, Google Alerts).
- Proceed to Phase 7 (portfolio polish: sanitized sample reports, security/limitations docs, and optional Telegram notifications).

## First milestone

| Type | Check | Expected result | Actual result |
| --- | --- | --- | --- |
| Software test | Phase 1 smoke test (`.venv\Scripts\python.exe -m pytest -v`) + entry point run (`.venv\Scripts\python.exe -m src.main --mode all --dry-run`) | Entry point runs locally and smoke test passes with no secrets committed | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 5/5 passed in 0.05s; CLI dry-run completed `job-scan` and `email-scan` with exit code 0 |
| Software test | Phase 2 collector, normalizer, retry, and error-isolation tests (`.venv\Scripts\python.exe -m pytest -v`) | Permitted RSS/Atom, Greenhouse, and Lever collectors return normalized `JobListing` records and handle timeouts/failures cleanly | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 18/18 passed in 0.31s (`test_smoke.py`, `test_normalizer.py`, `test_collectors.py`); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 3 intelligence, deduplication, SQLite storage (`job-radar-database` schema), and report table tests (`.venv\Scripts\python.exe -m pytest -v`) | Rule-based scoring, eligibility filters, duplicate detection, SQLite history, and Markdown report table pass | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 27/27 passed in 0.22s (`test_intelligence.py`, `test_storage.py` added); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 4 Gmail monitor, email classifier, and `processed_emails` deduplication tests (`.venv\Scripts\python.exe -m pytest -v`) | Recruitment email classification and processed-message deduplication pass without leaking secrets or bodies | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 34/34 passed in 0.30s (`test_email_monitor.py` added); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 5 Gmail HTML email report, MIME send, and duplicate-alert protection tests (`.venv\Scripts\python.exe -m pytest -v`) | HTML reports render cleanly, Gmail send builds valid MIME, and sent items are marked idempotently (Telegram deferred) | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 41/41 passed in 0.46s (includes 404 fast-fail and `Senior Staff` title filter tests); CLI `--mode all --dry-run` exited 0 |
| Manual / live integration | Live local job scan (`--mode job-scan` against public ChargePoint Greenhouse board) | Collects, normalizes, scores, persists to SQLite, and generates Markdown report table | **Passed (2026-12-28):** Collected 34 live jobs from `Greenhouse:ChargePoint`, scored and saved 3 matches to `local_report.md`; identified and fixed `404` retry delay and `Senior Staff` filter gap |
| Manual / live integration | Live Gmail OAuth read + HTML report send (`--mode email-scan --notify-email`) | Dedicated automation Gmail account reads forwarded messages and delivers HTML summary to primary Gmail | **Passed (2026-12-28):** OAuth token refresh, inbox read (9 messages), and HTML summary email send succeeded live; caught and fixed self-sent report loop by scoping query to `in:inbox -from:me newer_than:7d` |
| Software test | Email noise filter (`Other`-only alert skip) & Phase 6 workflow prep (`.venv\Scripts\python.exe -m pytest -v`) | `Other`-only email batches are recorded and marked `Skipped` without sending alerts; mixed batches send only actionable updates | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 43/43 passed in 0.57s (`test_notifications.py` expanded); CLI `--mode all --dry-run` exited 0 |
| Build / CI | Phase 6 GitHub Actions workflows (`ci.yml`, `daily_job_scan.yml`, `daily_email_scan.yml`) | CI passes on push; scheduled/manual workflows run on Ubuntu runners and persist `job_radar.db` to `job-radar-database` | **Passed (2026-12-28):** GitHub Actions (`ubuntu-latest`, Python 3.12) — `CI` passed in 17s on `7f2e0f4`; manual `workflow_dispatch` runs for `Daily Job Scan` (dry-run & live) and `Daily Email Scan` (live) all succeeded with `job-radar-database` sync |

When you run a check, record the date, setup, check type, and observed result so future sessions never depend on external chat history.
