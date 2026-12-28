# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phases 1–5 (Gmail-only MVP) are complete; Telegram alerts are deferred.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

In progress. Phases 1–5 (Gmail-only MVP) are complete: project foundation, permitted public collectors (RSS/Atom, Greenhouse, Lever), eligibility filtering, rule-based scoring, deduplication, SQLite persistence (`job-radar-database` schema), Gmail recruitment email monitoring, and HTML email report delivery with duplicate-alert protection are verified by 40 passing `pytest` tests. Telegram notifications are deferred for a later pass.

- **Next step:** Test live Gmail OAuth locally using [docs/gmail-setup.md](docs/gmail-setup.md), then proceed to Phase 6 (GitHub Actions workflows and CI checks).

## Project files

- [Project plan](docs/project-plan.md)
- [Gmail OAuth setup guide](docs/gmail-setup.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)

---

**Created by** kl · [krishnalaksheta@gmail.com](mailto:krishnalaksheta@gmail.com)  
**Generated with** AI: Gemini (Google)
