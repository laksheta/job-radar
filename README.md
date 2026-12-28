# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phases 1–3 (foundation, discovery, intelligence, and SQLite storage) are complete.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

In progress. Phases 1–3 are complete: project foundation, permitted public collectors (RSS/Atom, Greenhouse, Lever), eligibility filtering, explainable rule-based scoring, deduplication, SQLite persistence aligned with `job-radar-database/app/schema.sql`, and Markdown summary reporting are verified by 27 passing `pytest` tests.

- **Next step:** Start Phase 4 in [docs/project-plan.md](docs/project-plan.md) (Gmail API client, recruitment email classification, and `processed_emails` deduplication).

## Project files

- [Project plan](docs/project-plan.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)
