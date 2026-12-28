# Agent instructions

- Keep the root `README.md` short. Open with a brief description, embed an overview visual from `visuals/` immediately after the intro (with descriptive alt text; caption concept visuals and mockups), summarize current **Status**, and link key files under **Project files**. Put detailed setup or design notes in `docs/` and link them from the root README.
- Keep detailed checks and measurements in [tests/README.md](tests/README.md). Record build and software test results with date, setup, and observed outcome. Report which checks you ran and which remain pending.
- Keep decisions, measurements, blockers, and next steps inside the repository so future sessions never depend on external chat history.
- When finishing a task or milestone, follow `.agents/skills/verify-and-ship/SKILL.md` to run applicable checks, update `tests/README.md` and `README.md`, commit cleanly, and push completed work to the configured remote.
- Keep Git commits focused on one coherent change. Start the subject with an imperative verb, keep the first line short, and omit the trailing period. Add a blank line and body only when reasoning or trade-offs need explanation.

## Project-specific notes

- **Stack / target:** Python 3.12+ (local Windows + GitHub Actions Ubuntu), SQLite, Gmail API, Telegram Bot API, timezone WIB (`Asia/Jakarta`).
- **Companion private repo:** `job-radar-database` (personal `preferences.json`, SQLite history, backups).
- **Run / build:** `.venv\Scripts\python.exe -m src.main --mode all --dry-run` (Windows) or `python -m src.main --mode all --dry-run` (Linux/CI).
- **Test / verify:** `.venv\Scripts\python.exe -m pytest -v` (Windows) or `pytest -v` (Linux/CI).
- **Constraints / gotchas:** Never commit `.env`, OAuth tokens, bot tokens, `*.db`, or real recruitment emails to this public repo. Never bypass CAPTCHAs or anti-bot controls, and never infer visa sponsorship when unstated.
