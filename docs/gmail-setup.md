# Gmail OAuth Setup (Bare-Minimum Notification & Email Monitor)

This guide covers configuring the dedicated automation Gmail account for reading forwarded recruitment emails and sending daily HTML reports. Telegram notifications are deferred and not required.

## 1. Dedicated Gmail account & selective forwarding

1. Create a dedicated Gmail account solely for Job Radar automation.
2. In your primary Gmail account, create a filter that forwards **only** recruitment-related emails (known employers, interview/assessment/shortlist/rejection terms, or job-board alerts) to the dedicated automation account.
3. Do **not** forward your entire primary inbox.

## 2. Google Cloud OAuth 2.0 credentials

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a project (e.g. `job-radar`).
2. Enable **Gmail API** (`APIs & Services` → `Library` → `Gmail API`).
3. Configure the **OAuth consent screen** (`External`, add your dedicated automation Gmail address under **Test users**).
4. Create an **OAuth client ID** (`Desktop app` or `Web application` with `https://developers.google.com/oauthplayground` as an authorized redirect URI if using OAuth Playground).
5. Request only the minimum scopes needed:
   - `https://www.googleapis.com/auth/gmail.readonly` (read forwarded recruitment emails)
   - `https://www.googleapis.com/auth/gmail.send` (send daily HTML summary reports)
6. Authorize the **dedicated automation Gmail account** and save the resulting `refresh_token`.

## 3. Local configuration (`.env`)

Copy `.env.example` to `.env` (never commit `.env`) and fill in:

```env
GMAIL_CLIENT_ID=...
GMAIL_CLIENT_SECRET=...
GMAIL_REFRESH_TOKEN=...
GMAIL_RECIPIENT_EMAIL=your_primary_email@example.com
```

## 4. Test locally

```powershell
# 1. Validate config with zero network calls
.venv\Scripts\python.exe -m src.main --mode email-scan --dry-run

# 2. Run live email monitor + send HTML summary if new recruitment messages exist
.venv\Scripts\python.exe -m src.main --mode email-scan --notify-email --db local_job_radar.db
```

Already-notified messages are recorded in `processed_emails` with `notification_status = 'Sent'` so rerunning will not send duplicate emails.
