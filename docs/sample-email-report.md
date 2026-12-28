# Sample Recruitment Email Report (Sanitized)

[Project overview](../README.md) · [Sample job report](sample-job-report.md) · [Security & limitations](security-and-limitations.md)

> **Note:** All senders, employers, and subjects below are fictional placeholders illustrating the exact summary produced by `src/notifications/report_formatter.py` and `src/notifications/email_report.py`. Raw email body text is never stored in SQLite or included in reports.

---

**Recruitment Update — 2026-12-28**

- New messages: 3
- VoltGrid Systems: Interview — Interview Invitation: Power Electronics Engineer
- AeroDrive Labs: Assessment — Online Technical Assessment (Embedded & Control)
- NovaCharge Energy: Progress — Application Shortlisted for Next Stage

---

### Noise filtering & duplicate protection
- **Context-aware classification:** Quoted reply threads are stripped before matching keywords so an older rejection or status note in a thread does not override the newest reply.
- **`Other`-only alert suppression:** Messages classified as `Other` (such as OTPs, login codes, or generic newsletters) are still recorded in `processed_emails` and marked `Skipped` so they never trigger alert emails or clutter future summaries.
- **Idempotent processing:** Gmail message IDs are stored in `processed_emails`, ensuring each message is processed and notified at most once.
