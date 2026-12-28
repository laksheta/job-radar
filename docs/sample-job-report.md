# Sample Job Radar Report (Sanitized)

[Project overview](../README.md) · [Sample email report](sample-email-report.md) · [Security & limitations](security-and-limitations.md)

> **Note:** All employers, roles, and URLs below are fictional placeholders illustrating the exact Markdown/HTML output produced by `src/notifications/report_formatter.py` and `src/notifications/email_report.py`.

---

# Job Radar Summary — 2026-12-28

| No. | Status | Date | Role | Employer | Location | CV Fit | Link |
| ---: | --- | --- | --- | --- | --- | ---: | --- |
| 1 | New | 28 Dec | Power Electronics Engineer (DAB Converters) | VoltGrid Systems | Jakarta, Indonesia | 90 | [Apply](https://careers.example.com/jobs/power-electronics-dab) |
| 2 | New | 27 Dec | HIL Validation & Firmware Engineer | AeroDrive Labs | Penang, Malaysia | 82 | [Apply](https://careers.example.com/jobs/hil-validation-firmware) |
| 3 | New | 26 Dec | Embedded Converter Control Engineer | NovaCharge Energy | Singapore | 74 | [Apply](https://careers.example.com/jobs/embedded-converter-control) |

## Details

1. **Power Electronics Engineer (DAB Converters)** — VoltGrid Systems (Excellent match)  
   - **Visa sponsorship:** Not stated  
   - **Eligibility:** Fresh-graduate friendly; B.Sc./B.Eng. Electrical Engineering matched  
   - **Source:** Greenhouse:VoltGrid
2. **HIL Validation & Firmware Engineer** — AeroDrive Labs (Strong match)  
   - **Visa sponsorship:** Confirmed  
   - **Eligibility:** 0–2 years experience; Typhoon HIL and STM32 firmware matched  
   - **Source:** Lever:AeroDrive
3. **Embedded Converter Control Engineer** — NovaCharge Energy (Strong match)  
   - **Visa sponsorship:** Not available/unclear  
   - **Eligibility:** Entry-level eligible; PLECS simulation and converter control matched  
   - **Source:** RSS:Regional Engineering Feed

---

### How deduplication works
Once a summary email is delivered, reported vacancies are updated from `New` to `Previously reported` in the private SQLite database (`job-radar-database/database/job_radar.db`) so unchanged listings are never emailed twice.
