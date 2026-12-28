# Validation plan and results

[Project overview](../README.md)

## Next step / Blockers

- Implement Phase 5 (HTML email report delivery, Telegram Bot notifications, duplicate-notification protection, and failure alerts) per [docs/project-plan.md](../docs/project-plan.md).

## First milestone

| Type | Check | Expected result | Actual result |
| --- | --- | --- | --- |
| Software test | Phase 1 smoke test (`.venv\Scripts\python.exe -m pytest -v`) + entry point run (`.venv\Scripts\python.exe -m src.main --mode all --dry-run`) | Entry point runs locally and smoke test passes with no secrets committed | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 5/5 passed in 0.05s; CLI dry-run completed `job-scan` and `email-scan` with exit code 0 |
| Software test | Phase 2 collector, normalizer, retry, and error-isolation tests (`.venv\Scripts\python.exe -m pytest -v`) | Permitted RSS/Atom, Greenhouse, and Lever collectors return normalized `JobListing` records and handle timeouts/failures cleanly | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 18/18 passed in 0.31s (`test_smoke.py`, `test_normalizer.py`, `test_collectors.py`); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 3 intelligence, deduplication, SQLite storage (`job-radar-database` schema), and report table tests (`.venv\Scripts\python.exe -m pytest -v`) | Rule-based scoring, eligibility filters, duplicate detection, SQLite history, and Markdown report table pass | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 27/27 passed in 0.22s (`test_intelligence.py`, `test_storage.py` added); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 4 Gmail monitor, email classifier, and `processed_emails` deduplication tests (`.venv\Scripts\python.exe -m pytest -v`) | Recruitment email classification and processed-message deduplication pass without leaking secrets or bodies | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 34/34 passed in 0.30s (`test_email_monitor.py` added); CLI `--mode all --dry-run` exited 0 |
| Software test | Phase 5 HTML email report, Telegram alert, duplicate-alert, and failure-notification tests (`pytest`) | Email and Telegram notification payloads format cleanly, mark sent items idempotently, and handle missing credentials safely | Pending |

When you run a check, record the date, setup, check type, and observed result so future sessions never depend on external chat history.
