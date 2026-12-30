# GitHub Actions Setup Guide

[Project overview](../README.md) · [Gmail OAuth setup](gmail-setup.md)

This guide walks through configuring GitHub Actions Secrets so `Daily Job Scan`, `Daily Gemini Scan`, and `Daily Email Scan` can run automatically on GitHub's cloud runners and persist SQLite history and feeds to your private `job-radar-database` repository.

## 1. Workflow overview

| Workflow | File | Schedule | Purpose |
| --- | --- | --- | --- |
| CI | [.github/workflows/ci.yml](../.github/workflows/ci.yml) | Push / PR to `main`, manual | Runs `pytest -v` and CLI dry-runs (`--mode all` and `--mode gemini-scan`) |
| Daily Job Scan | [.github/workflows/daily_job_scan.yml](../.github/workflows/daily_job_scan.yml) | `0 2 * * *` (~09:00 WIB), manual | Scans configured sources, scores/deduplicates jobs, exports `feeds/job-radar.json`, sends HTML summary, commits `job_radar.db` and `feeds/job-radar.json` |
| Daily Gemini Scan | [.github/workflows/daily_gemini_scan.yml](../.github/workflows/daily_gemini_scan.yml) | **Paused (Pending)**, manual | Searches the live web via Gemini API + Google Search Grounding, verifies links, scores/filters roles, and commits `feeds/gemini.json` *(schedule commented out due to Free Tier Search Grounding cap)* |
| Daily Email Scan | [.github/workflows/daily_email_scan.yml](../.github/workflows/daily_email_scan.yml) | `20 2 * * *` (~09:20 WIB), manual | Reads automation Gmail inbox, classifies updates, skips `Other`-only alerts, commits `job_radar.db` |

> **Note:** GitHub Actions cron schedules run in UTC (`02:00 UTC` = `09:00 WIB`, `02:20 UTC` = `09:20 WIB`) and may experience minor delays during peak GitHub load. All three workflows share the `job-radar-database-sync` concurrency group so they never race when pushing updates.
>
> **Gemini Scan status (Pending / Paused):** `Daily Gemini Scan`'s `schedule:` trigger is paused because Google retired `gemini-2.5-*` text endpoints (`404 Not Found`) and locks Google Search Grounding on Gemini 3+ to `0/0` requests/day on the Free Tier (`429` quota exceeded). Re-enable the schedule if you attach a Google AI Studio billing account; manual `workflow_dispatch` remains available.

## 2. Create a fine-grained token (`DATA_REPO_TOKEN`)

Create a narrowly scoped GitHub token that can access **only** your private `job-radar-database` repository:

1. On GitHub, click your profile avatar (top right) → **Settings**.
2. In the left sidebar, scroll to **Developer settings** → **Personal access tokens** → **Fine-grained tokens**.
3. Click **Generate new token**.
4. Configure the token:
   - **Token name:** `job-radar-database-sync`
   - **Expiration:** Choose a reasonable expiry (e.g., 90 days) and set a calendar reminder to rotate it.
   - **Repository access:** Select **Only select repositories** → pick **`job-radar-database`** only.
   - **Permissions → Repository permissions:**
     - **Contents:** **Read and write** (required to check out `preferences.json` and push updated `database/job_radar.db`).
     - Leave all other permissions at **No access**.
5. Click **Generate token** and copy the token immediately (GitHub only shows it once).

## 3. Add secrets to the `job-radar` repository

1. Open your public **`job-radar`** repository on GitHub.
2. Go to **Settings** → **Secrets and variables** → **Actions**.
3. Under **Repository secrets**, click **New repository secret** and add each of the 6 secrets below:

| Secret name | Value |
| --- | --- |
| `DATA_REPO_TOKEN` | The fine-grained token from Step 2 |
| `GEMINI_API_KEY` | Free-tier Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey) (used by `Daily Gemini Scan`) |
| `GMAIL_CLIENT_ID` | From your local `.env` (see [Gmail OAuth setup](gmail-setup.md)) |
| `GMAIL_CLIENT_SECRET` | From your local `.env` |
| `GMAIL_REFRESH_TOKEN` | From your local `.env` |
| `GMAIL_RECIPIENT_EMAIL` | Your primary email address that receives daily HTML summaries |

> **Security check:** Never store OAuth tokens or `DATA_REPO_TOKEN` inside `job-radar` or `job-radar-database`. Keep all credentials exclusively in GitHub Actions Secrets (cloud) and `.env` (local, gitignored).

## 4. Verify `job-radar-database` layout

Confirm your private `job-radar-database` repository has:

- `config/preferences.json` — your personal roles, keywords, and job sources (if missing, workflows temporarily fall back to `config/example_preferences.json`).
- `database/job_radar.db` — created automatically if absent on the first non-dry-run scan. Make sure `.gitignore` in `job-radar-database` does **not** ignore `database/job_radar.db`.
- `feeds/job-radar.json` — created and updated automatically on each non-dry-run `Daily Job Scan` with the last 30 days of shortlisted jobs in Job Tracker `v1` JSON feed format. Make sure `.gitignore` in `job-radar-database` does **not** ignore `feeds/job-radar.json`.
- `feeds/gemini.json` — created and updated automatically on each non-dry-run `Daily Gemini Scan` with the last 30 days of Gemini Search Grounding jobs in Job Tracker `v1` JSON feed format. Make sure `.gitignore` in `job-radar-database` does **not** ignore `feeds/gemini.json`.

## 5. Run your first manual test in GitHub Actions

1. Open **`job-radar`** → **Actions** tab.
2. Confirm the **CI** workflow passed on your latest push.
3. Click **Daily Job Scan** → **Run workflow**:
   - First run with **`dry_run` checked (`true`)** to verify checkout of `job-radar-database`, Python setup, and config loading without sending emails or committing.
   - Then run with **`dry_run` unchecked (`false`)** to verify live collection, HTML email delivery, and the automated commit to `job-radar-database`.
4. Repeat for **Daily Gemini Scan** (`dry_run: true`, then `dry_run: false`) and **Daily Email Scan** (`dry_run: true`, then `dry_run: false`).

## 6. Maintenance & security reminders

- **Rotate `DATA_REPO_TOKEN`** before its expiration date and update the secret in `job-radar`.
- **Keep write access to `job-radar` restricted** to trusted maintainers, because workflow changes have access to repository secrets.
- **Google OAuth testing mode:** If your Google Cloud OAuth consent screen is still in *Testing* mode, refresh tokens expire every 7 days. Publish the app or re-authorize as noted in [Gmail OAuth setup](gmail-setup.md).
