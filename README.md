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

**Live MVP complete (Phases 1–7 verified) + Job Tracker `v1` feed publishing wired (`feeds/job-radar.json` live; `Daily Gemini Scan` paused/pending).** Running daily in the cloud via GitHub Actions (~09:00 WIB job scan, ~09:20 WIB email scan), syncing SQLite history and `feeds/job-radar.json` (last 30 days of shortlisted jobs) to `job-radar-database`, and optionally sending HTML email summaries to Gmail.

- **Working & verified:** Permitted public collectors (RSS/Atom, Greenhouse, Lever), word-boundary rule-based scoring, strict Indonesia/SEA/Taiwan location filtering, deduplication, SQLite persistence, Job Tracker `v1` JSON feed exporter (`--feed-output`), Gmail recruitment monitoring with `Other`-only alert suppression, CI + scheduled GitHub Actions workflows, sanitized sample reports, and security/limitations docs (**65/65 `pytest` tests passing** + live cloud runs verified).
- **Pending / Paused — Daily Gemini Scan:** Code and unit tests (`--mode gemini-scan`) are complete, but the daily cloud schedule is **paused** due to a Google AI Studio Free Tier limit: `gemini-2.5-*` text endpoints are retired (`404 Not Found`) and Google Search Grounding on Gemini 3+ is capped at `0/0` requests/day on the Free Tier (`429` quota exceeded). Manual `workflow_dispatch` remains available if billing is enabled later.
- **Live companion feed (`feeds/agent.json`):** Zero-cost live web discovery is now published to `job-radar-database/feeds/agent.json` via an Antigravity scheduled automation (reusing `job-radar`'s scoring engine) and connected alongside `feeds/job-radar.json` in Job Tracker.
- **Planned next:** Optional Telegram Bot alerts remain deferred.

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
