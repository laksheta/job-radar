# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phases 1–2 (foundation and job discovery engine) are complete.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

In progress. Phases 1–2 are complete: project skeleton, normalized domain models, HTTP retry client, vacancy normalizer, and permitted public collectors (RSS/Atom, Greenhouse, Lever) with per-source error isolation are verified by 18 passing `pytest` tests.

- **Next step:** Start Phase 3 in [docs/project-plan.md](docs/project-plan.md) (eligibility filters, rule-based scoring, deduplication, SQLite storage, and summary report table).

## Project files

- [Project plan](docs/project-plan.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)
