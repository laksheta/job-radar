# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phases 1–6 (Gmail-only MVP + GitHub Actions workflows) are implemented; Telegram alerts are deferred.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

In progress. Phases 1–6 (Gmail-only MVP) are implemented: project foundation, permitted public collectors (RSS/Atom, Greenhouse, Lever), eligibility filtering, rule-based scoring, deduplication, SQLite persistence (`job-radar-database` schema), Gmail recruitment email monitoring with `Other`-only alert suppression, HTML email report delivery with duplicate-alert protection, and GitHub Actions CI + daily scan workflows are verified by 43 passing `pytest` tests and local live Gmail/Greenhouse runs. Telegram notifications are deferred for a later pass.

- **Next step:** Add GitHub Actions Secrets using [docs/github-actions-setup.md](docs/github-actions-setup.md), verify manual workflow runs, populate real job sources in `job-radar-database/config/preferences.json`, and complete Phase 7 portfolio polish.

## Project files

- [Project plan](docs/project-plan.md)
- [Gmail OAuth setup guide](docs/gmail-setup.md)
- [GitHub Actions setup guide](docs/github-actions-setup.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)

---

**Created by** kl · [krishnalaksheta@gmail.com](mailto:krishnalaksheta@gmail.com)  
**Generated with** AI: Gemini (Google)
