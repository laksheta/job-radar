# Job Radar

Automated daily job scanner and recruitment email monitor for engineering roles, built with Python and GitHub Actions. Sends daily summaries via Email and Telegram while keeping personal configuration and history in a separate private repository (`job-radar-database`).

![Job Radar system architecture showing GitHub Actions running daily job discovery and Gmail recruitment monitoring pipelines, syncing SQLite history and preferences with the private job-radar-database repository, and sending Email and Telegram reports](visuals/overview.jpg)

*Concept architecture diagram — Phases 1–7 (Gmail-only MVP, cloud GitHub Actions, and portfolio docs) are complete; Telegram alerts are deferred.*

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.main --mode all --dry-run
.venv\Scripts\python.exe -m pytest -v
```

## Status

MVP complete (Phases 1–7 verified). Job discovery (RSS/Atom, Greenhouse, Lever), eligibility filtering, rule-based scoring, deduplication, SQLite persistence (`job-radar-database`), Gmail recruitment monitoring with `Other`-only alert suppression, HTML email report delivery, cloud GitHub Actions CI + daily scan workflows (`09:00` / `09:20` WIB), sanitized sample reports, and security/limitations docs are complete and verified (43/43 `pytest` tests + live cloud runs). Telegram notifications are deferred for later.

- **Next step:** Expand job sources, keywords, and the matching/scoring algorithm in `job-radar-database/config/preferences.json` and `src/processors/`.

## Project files

- [Project plan](docs/project-plan.md)
- [Gmail OAuth setup guide](docs/gmail-setup.md)
- [GitHub Actions setup guide](docs/github-actions-setup.md)
- [Security & limitations](docs/security-and-limitations.md)
- [Sample job report (sanitized)](docs/sample-job-report.md)
- [Sample email report (sanitized)](docs/sample-email-report.md)
- [Validation plan and results](tests/README.md)
- [Example preferences](config/example_preferences.json)

---

**Created by** kl · [krishnalaksheta@gmail.com](mailto:krishnalaksheta@gmail.com)  
**Generated with** AI: Gemini (Google)
