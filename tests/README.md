# Validation plan and results

[Project overview](../README.md)

## Next step / Blockers

- Implement Phase 2 (permitted RSS and career-page collectors, normalization, network timeouts, and collector unit tests) per [docs/project-plan.md](../docs/project-plan.md).

## First milestone

| Type | Check | Expected result | Actual result |
| --- | --- | --- | --- |
| Software test | Phase 1 smoke test (`.venv\Scripts\python.exe -m pytest -v`) + entry point run (`.venv\Scripts\python.exe -m src.main --mode all --dry-run`) | Entry point runs locally and smoke test passes with no secrets committed | **Passed (2026-12-28):** Windows, Python 3.14.10 (`.venv`), `pytest 9.2.0` — 5/5 passed in 0.05s; CLI dry-run completed `job-scan` and `email-scan` with exit code 0 |
| Software test | Phase 2 collector normalization and error-handling tests (`pytest`) | Permitted RSS/career-page collectors return normalized `JobListing` records and handle timeouts/failures cleanly | Pending |

When you run a check, record the date, setup, check type, and observed result so future sessions never depend on external chat history.
