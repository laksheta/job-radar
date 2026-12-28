# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phase 1 project foundation is complete.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

In progress. Phase 1 is complete: Python package structure, normalized domain models, sanitized configuration templates, CLI entry point (`job-scan` / `email-scan` / `all`), and initial `pytest` smoke tests are verified locally.

- **Next step:** Start Phase 2 in [docs/project-plan.md](docs/project-plan.md) (permitted RSS and career-page job collectors, normalization, and error handling).

## Project files

- [Project plan](docs/project-plan.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)
