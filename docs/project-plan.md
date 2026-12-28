# Engineering Job Intelligence System

## Project Proposal and Implementation Specification

**Version:** 1.0\
**Date:** 28 December 2026\
**Implementation approach:** Python + GitHub Actions\
**Cost target:** Free-first; avoid paid services unless a source or
feature genuinely requires them.

------------------------------------------------------------------------

## 1. Executive summary

Build an independent automation system to replace the existing
ChatGPT-scheduled job scanner. The system will run in the cloud on a
daily schedule, discover relevant engineering vacancies, assess their
suitability, monitor recruitment-related emails, and send concise
reports.

The project has two primary modules:

1.  **Job Intelligence Scanner** --- collects vacancies from permitted
    public sources, normalizes the data, filters and scores jobs against
    the user's engineering background, detects duplicates, and reports
    newly discovered opportunities.
2.  **Recruitment Email Monitor** --- monitors a dedicated automation
    Gmail account for recruitment messages, classifies updates, records
    processed messages, and reports interviews, assessments, rejections,
    and other application progress.

The source code will be a public portfolio project. Personal
preferences, job history, and other private records will be stored
separately in a private repository. Credentials will be stored in GitHub
Actions Secrets rather than committed to Git.

### Confirmed design choices

  -----------------------------------------------------------------------
  Area                                Decision
  ----------------------------------- -----------------------------------
  Repository structure                Two repositories: public
                                      application + private personal data

  Recruitment email transfer          Automatically forward selected
                                      recruitment emails from the primary
                                      Gmail account

  Job matching                        Hybrid: rule-based
                                      filtering/scoring first, optional
                                      AI evaluation for shortlisted jobs

  Schedule                            Daily, around 09:00 WIB

  Persistent storage                  Private GitHub data repository for
                                      the initial version

  Notifications                       Email + Telegram

  Development                         Local VS Code and Python; cloud
                                      execution through GitHub Actions
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 2. Objectives and scope

### 2.1 Job-search criteria

Preserve the existing job-search focus:

-   Power Electronics Engineer
-   Power Conversion Engineer
-   Embedded Engineer
-   Firmware Engineer
-   Control Engineer
-   Converter Control Engineer
-   Electrical Simulation Engineer
-   HIL Validation Engineer
-   Hardware-in-the-Loop Engineer
-   Power Electronics R&D / Electrical Research Engineer

Geographical coverage:

-   Indonesia, prioritizing Greater Jakarta while retaining strong
    opportunities elsewhere
-   Malaysia
-   Singapore
-   Vietnam
-   Thailand
-   Brunei
-   Other international locations when the opportunity is particularly
    relevant

The matching logic should account for the user's technical background:

-   Dual Active Bridge (DAB) converters
-   Power electronics and converter control
-   PLECS simulation
-   STM32 embedded development
-   Typhoon HIL
-   Electrical engineering and control systems

For each vacancy, assess or extract where available:

-   Fresh-graduate eligibility
-   Required years of experience
-   Education requirements
-   Work authorization requirements
-   Visa sponsorship
-   Application deadline
-   Vacancy status
-   Location and work arrangement

Do not infer that a company sponsors visas merely because it accepts
international applications. Use explicit values such as **Confirmed**,
**Not stated**, and **Not available/unclear**.

### 2.2 Recruitment email monitoring

The system should identify messages such as:

  Category     Examples
  ------------ ---------------------------------------------------
  Interview    Interview invitation, interview scheduling
  Assessment   Technical test, cognitive test, online assessment
  Rejection    Application unsuccessful
  Progress     Shortlisted, moved to next stage
  Recruiter    Recruiter outreach or follow-up
  Other        Other relevant recruitment correspondence

Avoid classifying generic articles or unrelated messages as personal
application updates. Classification should consider sender, subject,
body context, and known employer/application records.

### 2.3 Out of scope for the initial release

-   Automatically applying to jobs
-   Sending messages to recruiters without approval
-   Bypassing website access controls, CAPTCHAs, or anti-bot protections
-   Scraping sources in violation of their terms
-   Paying for job APIs or AI APIs by default
-   Building a full web dashboard before the core scanner is reliable

------------------------------------------------------------------------

## 3. System architecture

### 3.1 High-level workflow

1.  GitHub Actions starts the scheduled workflow.
2.  A GitHub-hosted Ubuntu runner checks out the public application
    repository.
3.  The workflow obtains the required credentials through GitHub
    Secrets.
4.  The application retrieves the latest personal configuration and
    historical data from the private data repository.
5.  The job scanner collects vacancies from configured sources.
6.  The processing pipeline normalizes, filters, scores, and
    deduplicates vacancies.
7.  The email monitor reads messages from the dedicated automation Gmail
    account.
8.  The system updates application and email-processing records.
9.  The notification module sends a report by email and Telegram.
10. Updated data is committed back to the private data repository.
11. The workflow records execution status and logs.

Job scanning and email monitoring should be independently executable. A
failure in one module should not automatically prevent the other from
running.

### 3.2 Architecture diagram

``` mermaid
flowchart TD
    A[GitHub Actions schedule] --> B[Ubuntu hosted runner]
    B --> C[Load secrets and configuration]
    C --> D[Retrieve private data]
    D --> E[Job discovery module]
    D --> F[Recruitment email module]
    E --> G[Normalize and validate jobs]
    G --> H[Rule-based filters and scoring]
    H --> I[Optional AI evaluation]
    I --> J[Deduplication and history]
    F --> K[Email classification]
    K --> L[Processed-message history]
    J --> M[Report generation]
    L --> M
    M --> N[Email notification]
    M --> O[Telegram notification]
    N --> P[Persist updated data]
    O --> P
    P --> Q[Private data repository]
```

### 3.3 Important execution detail

GitHub-hosted runners are temporary. Files written to the runner's local
disk do not automatically survive after the workflow ends. The system
must explicitly persist its data to the private data repository or
another durable storage service.

------------------------------------------------------------------------

## 4. Technology stack

  -----------------------------------------------------------------------
  Component               Proposed technology     Purpose
  ----------------------- ----------------------- -----------------------
  Programming language    Python 3.12             Main application

  Development environment VS Code                 Local development

  Version control         Git + GitHub            Source management

  Cloud scheduling        GitHub Actions          Daily execution

  Job collection          RSS, permitted public   Vacancy discovery
                          pages, available APIs   

  Email access            Gmail API               Recruitment monitoring

  Data processing         Python standard         Transformation and
                          library; Pandas if      analysis
                          useful                  

  Initial database        SQLite                  Structured history

  Configuration           JSON                    Search preferences and
                                                  source settings

  Local credentials       `.env`                  Local development only

  Cloud credentials       GitHub Actions Secrets  Workflow execution

  Testing                 Pytest                  Automated tests

  Notifications           Gmail API and Telegram  Reports and alerts
                          Bot API                 
  -----------------------------------------------------------------------

Use free services and public sources where possible. A free API should
not be assumed to exist for every job board. Source availability, terms,
rate limits, and access restrictions must be checked before
implementation.

------------------------------------------------------------------------

## 5. Repository architecture

Use two repositories to separate reusable software from personal
information.

### 5.1 Public repository: `engineering-job-intelligence`

Purpose: application source code, workflow definitions, tests,
documentation, and sanitized examples.

``` text
engineering-job-intelligence/
├── .github/
│   └── workflows/
│       ├── daily_job_scan.yml
│       └── daily_email_scan.yml
├── src/
│   ├── collectors/
│   │   ├── rss_collector.py
│   │   ├── career_page.py
│   │   └── job_api.py
│   ├── processors/
│   │   ├── job_filter.py
│   │   ├── job_scorer.py
│   │   └── deduplication.py
│   ├── email_monitor/
│   │   ├── gmail_client.py
│   │   └── email_classifier.py
│   ├── notifications/
│   │   ├── email_report.py
│   │   └── telegram_report.py
│   └── main.py
├── tests/
├── config/
│   └── example_preferences.json
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

### 5.2 Private repository: `job-scanner-data`

Purpose: personal configuration, vacancy history, application records,
email-processing metadata, and backups.

``` text
job-scanner-data/
├── database/
│   └── job_scanner.db
├── config/
│   └── preferences.json
└── backups/
```

Do not store OAuth tokens, passwords, bot tokens, or other credentials
in this data repository. Keep those in GitHub Secrets.

### 5.3 Private-data access

The public workflow needs a controlled way to access the private data
repository. Use a narrowly scoped credential, such as a fine-grained
GitHub token restricted to the data repository and only the permissions
required to read and update its contents.

Do not use a broad personal access token if a more limited credential
will work. Review token expiry and rotation.

A private repository is not a substitute for a secret manager. Personal
data should be kept separate from credentials, and repository access
should be restricted.

------------------------------------------------------------------------

## 6. Job discovery module

### 6.1 Source strategy

Use multiple source types rather than depending on one job board:

1.  RSS feeds where available.
2.  Company career pages that permit automated access.
3.  Public job APIs with suitable free access.
4.  Google Alerts as an auxiliary discovery channel.
5.  Other legitimate public listings where their access terms permit
    collection.

Potential sources to evaluate include LinkedIn Jobs, Indeed, company
career sites, and regional job platforms. Their availability and
automation rules vary. Do not bypass login requirements, CAPTCHAs,
access controls, or anti-bot mechanisms.

Start with a small number of reliable sources. Expand only after the
collector interface and error handling are stable.

### 6.2 Collector interface

Each collector should return the same normalized job structure,
regardless of its source.

Example:

``` python
job = {
    "title": "Power Electronics Engineer",
    "company": "Example Company",
    "location": "Malaysia",
    "country": "Malaysia",
    "description": "Job description text...",
    "url": "https://example.com/careers/job",
    "date_posted": "2026-12-28",
    "source": "Company Careers",
    "visa_sponsorship": "Unknown",
    "status": "New"
}
```

Use a consistent schema and validate required fields. Preserve the
original source URL and collection timestamp.

### 6.3 Normalization

Normalize:

-   Job title and company name
-   Country and location
-   Date formats and time zones
-   URLs and tracking parameters
-   Description text
-   Source identifiers

Do not discard the original title, description, or URL. Retaining raw
source information helps debugging and future rescoring.

### 6.4 Rule-based filtering and scoring

Use deterministic rules first to reduce irrelevant results. Then score
shortlisted jobs.

Illustrative initial scoring model:

  Criteria                          Weight
  ------------------------------ ---------
  Power electronics relevance           25
  Embedded/control engineering          20
  PLECS/simulation                      15
  HIL experience                        15
  STM32/firmware                        10
  Education eligibility                 10
  Location suitability                   5
  **Total**                        **100**

Suggested initial categories:

  Score      Category
  ---------- -----------------
  85--100    Excellent match
  70--84     Strong match
  55--69     Potential match
  Below 55   Usually exclude

These weights are starting assumptions, not final rules. Calibrate them
against real vacancies and user feedback.

Apply hard eligibility filters separately. For example, a vacancy
requiring substantial experience may be excluded or flagged even if its
technical keywords produce a high score.

### 6.5 Optional AI evaluation

The chosen approach is hybrid:

1.  Rule-based filtering and scoring runs first.
2.  Only shortlisted vacancies are considered for optional AI
    evaluation.
3.  AI may summarize the role, explain fit, identify missing
    qualifications, and extract sponsorship or eligibility statements.
4.  AI output must be treated as an assessment, not authoritative fact.
5.  The original job description and application link remain the source
    of truth.

The initial release must work without a paid AI API. AI evaluation can
be added later using an optional provider and explicit cost controls.

### 6.6 Duplicate detection

Use a stable fingerprint based on normalized employer, title, location,
and URL. Normalize URLs to remove tracking parameters where safe.

When a duplicate appears:

-   Update the existing record if relevant details changed.
-   Do not send another "new job" alert.
-   Retain first-seen and last-seen timestamps.
-   Track whether the vacancy is still available.

### 6.7 Vacancy status

Possible statuses:

-   New
-   Previously reported
-   Applied
-   Saved
-   Closed
-   Expired
-   Unavailable / could not verify

Do not mark a vacancy closed solely because one source temporarily
fails.

### 6.8 Job report format

Preserve the preferred table:

  ------------------------------------------------------------------------------------
         No. Status   Date     Role          Employer   Location       CV Fit Link
  ---------- -------- -------- ------------- ---------- ---------- ---------- --------
           1 New      28 Dec   Power         Example A  Malaysia           92 Apply
                               Electronics                                    
                               Engineer                                       

           2 New      28 Dec   HIL           Example B  Vietnam            85 Apply
                               Validation                                     
                               Engineer                                       
  ------------------------------------------------------------------------------------

Include sponsorship, eligibility, experience requirements, and source
details in the expanded entry or report section.

Prioritize new vacancies. Do not resend the same vacancy every day
unless its status or material details change.

------------------------------------------------------------------------

## 7. Recruitment email monitor

### 7.1 Dedicated Gmail account

Create a dedicated Gmail account for automation. Use it for job alerts,
forwarded recruitment messages, and notifications.

The primary Gmail account should remain separate. The dedicated account
should not receive broad access to the primary inbox.

### 7.2 Forward selected recruitment emails

Configure a Gmail filter in the primary account to forward only relevant
recruitment messages to the dedicated automation account.

Possible filter signals:

-   Known employer or recruiter senders
-   Application confirmation phrases
-   Interview, assessment, shortlist, or rejection terms
-   Job-platform notification senders

Review the filter periodically to reduce false positives and avoid
forwarding unrelated personal messages.

Do not configure broad forwarding of the entire primary inbox.

### 7.3 Gmail API and OAuth

Implementation sequence:

1.  Create a Google Cloud project.
2.  Enable Gmail API.
3.  Configure the OAuth consent screen.
4.  Create OAuth client credentials.
5.  Authorize the dedicated automation account.
6.  Obtain and securely store the refresh token.
7.  Add required values to GitHub Actions Secrets.
8.  Test reading messages with the narrowest practical permission.

Use read-only Gmail access for the initial monitoring implementation. If
the application sends reports through Gmail, add the minimum additional
sending permission needed.

OAuth tokens are sensitive credentials. Never commit them to Git, put
them in public logs, or include them in example configuration files.

### 7.4 Email classification

Start with deterministic rules and improve them using sender, subject,
body context, and employer/application records.

Initial categories:

-   Interview
-   Assessment
-   Rejection
-   Progress
-   Recruiter
-   Other

Example starting point:

``` python
def classify_email(subject, body):
    text = f"{subject} {body}".lower()

    if "interview" in text:
        return "Interview"
    if "assessment" in text or "technical test" in text:
        return "Assessment"
    if "unfortunately" in text:
        return "Rejection"
    if "shortlisted" in text:
        return "Progress"

    return "Other"
```

This is only a prototype. Production classification must account for
context and false positives. A rejection keyword in a quoted message or
unrelated content should not automatically determine the classification.

### 7.5 Message deduplication and history

Store Gmail message IDs or another stable provider identifier for
processed messages. Record:

-   Message ID
-   Sender
-   Subject
-   Received timestamp
-   Classification
-   Associated employer/application, if known
-   Processing timestamp
-   Notification status

Do not store full message bodies unless genuinely needed. Prefer minimal
metadata to reduce exposure of personal correspondence.

### 7.6 Email report

Example report:

**Recruitment Update --- 28 December 2026**

-   New messages: 2
-   Example Company: Interview invitation
-   Example Company B: Technical assessment

Each item should link to or identify the relevant message where
practical. Avoid including unnecessary personal email content in
Telegram notifications.

------------------------------------------------------------------------

## 8. Notifications

The selected channels are email and Telegram.

### 8.1 Email

Send the daily report to the primary Gmail address. The dedicated
automation Gmail account can send the report using an appropriately
scoped Gmail API permission.

### 8.2 Telegram

Create a Telegram bot using BotFather, configure the destination chat,
and store the bot token and chat identifier securely.

Use Telegram for concise alerts, for example:

-   New high-match vacancy discovered
-   Interview invitation received
-   Technical assessment received
-   Scanner execution failed

Do not send sensitive email bodies or OAuth information to Telegram.

### 8.3 Notification policy

-   Send a daily summary when there are meaningful new results.
-   Avoid repeated notifications for unchanged jobs or already processed
    emails.
-   Send a concise failure alert when a workflow fails.
-   Keep a record of notification attempts to prevent duplicate alerts
    after retries.

------------------------------------------------------------------------

## 9. Security design

### 9.1 Credential storage

  Credential or data              Storage
  ------------------------------- -------------------------
  Gmail OAuth client secret       GitHub Actions Secrets
  Gmail refresh token             GitHub Actions Secrets
  Telegram bot token              GitHub Actions Secrets
  Private data repository token   GitHub Actions Secrets
  Personal preferences            Private data repository
  Job history                     Private data repository
  Email-processing metadata       Private data repository
  Application source code         Public repository

For local development, use a `.env` file excluded by `.gitignore`. Use
`.env.example` with placeholders only.

### 9.2 GitHub Actions protections

-   Grant only required workflow permissions.
-   Restrict write access to trusted maintainers.
-   Review third-party Actions before use.
-   Pin third-party Actions to reviewed versions or commit SHAs where
    appropriate.
-   Never print secrets or authorization headers.
-   Avoid logging full email content.
-   Restrict the private data token to the data repository.
-   Set token expiry and rotate credentials.
-   Review workflow changes before merging.

A critical security point: secrets are available to workflow code when a
job explicitly receives them. A malicious workflow modification could
exfiltrate them. Public repository write access must therefore be
tightly controlled.

### 9.3 Public portfolio hygiene

The public repository may contain:

-   Reusable source code
-   Generic example preferences
-   Sanitized sample reports
-   Tests and documentation
-   Architecture diagrams

It must not contain:

-   OAuth tokens or refresh tokens
-   Gmail credentials
-   Telegram bot tokens
-   Private application history
-   Actual recruitment email content
-   Personal database files
-   Personal configuration that the user does not want public

------------------------------------------------------------------------

## 10. GitHub Actions scheduling and execution

Create separate workflows:

  ------------------------------------------------------------------------
  Workflow                 Schedule                Function
  ------------------------ ----------------------- -----------------------
  `daily_job_scan.yml`     Daily, around 09:00 WIB Discover and evaluate
                                                   vacancies

  `daily_email_scan.yml`   Daily, around           Monitor recruitment
                           09:15--09:30 WIB        updates
  ------------------------------------------------------------------------

GitHub Actions scheduled workflows use cron syntax. Scheduling can be
delayed during periods of high load, so exact-to-the-minute execution
should not be promised. Use the `Asia/Jakarta` time zone where supported
by the current GitHub schedule syntax, and verify the workflow's actual
behavior.

Both workflows should support manual execution using
`workflow_dispatch`.

### 10.1 Job workflow steps

1.  Check out the public repository.
2.  Set up Python.
3.  Install dependencies.
4.  Retrieve the required private configuration and history.
5.  Run job collectors.
6.  Normalize, filter, score, and deduplicate.
7.  Generate the job report.
8.  Send notifications if there are meaningful new results.
9.  Persist updated data.
10. Record execution status.

### 10.2 Email workflow steps

1.  Check out the public repository.
2.  Set up Python and dependencies.
3.  Load Gmail OAuth credentials from secrets.
4.  Retrieve email-processing history.
5.  Read new messages from the dedicated Gmail account.
6.  Classify relevant recruitment messages.
7.  Generate a summary.
8.  Send email and Telegram notifications.
9.  Persist updated message history.
10. Record execution status.

### 10.3 Reliability

Implement:

-   Timeouts for network requests
-   Retries with backoff for transient errors
-   Rate limiting
-   Per-source error handling
-   Structured logs
-   Failure notifications
-   Idempotent processing
-   Safe persistence and backup procedures

One collector failing should not necessarily fail every other collector.
One workflow failing should not prevent the independent workflow from
running.

------------------------------------------------------------------------

## 11. Persistent storage design

SQLite is suitable for the initial data model, but its file must be
persisted after every successful run.

Suggested initial tables:

### `jobs`

-   `job_id`
-   `source`
-   `source_job_id`
-   `title`
-   `company`
-   `location`
-   `country`
-   `description`
-   `url`
-   `date_posted`
-   `first_seen_at`
-   `last_seen_at`
-   `score`
-   `match_category`
-   `visa_sponsorship`
-   `eligibility_notes`
-   `status`

### `applications`

-   `application_id`
-   `job_id`
-   `application_date`
-   `application_status`
-   `notes`
-   `last_updated_at`

### `processed_emails`

-   `message_id`
-   `sender`
-   `subject`
-   `received_at`
-   `classification`
-   `employer`
-   `processed_at`
-   `notification_status`

### `scan_runs`

-   `run_id`
-   `workflow_name`
-   `started_at`
-   `finished_at`
-   `status`
-   `sources_attempted`
-   `sources_succeeded`
-   `jobs_found`
-   `errors`

### Storage cautions

A private Git repository is a pragmatic free-first storage option, not a
full database service. SQLite files and concurrent Git writes require
care.

-   Avoid running overlapping workflows that write the same database.
-   Use workflow concurrency controls.
-   Commit data only after successful processing.
-   Keep backups.
-   Do not store secrets in the database.
-   Consider a managed database if concurrency, size, or reliability
    requirements grow.

------------------------------------------------------------------------

## 12. Development roadmap

Develop and test incrementally. Do not attempt the complete system in
one step.

### Phase 1 --- Project initialization

Tasks:

-   Create the public application repository.
-   Create the private data repository.
-   Set up local VS Code and Python environment.
-   Initialize Git.
-   Create the project directory structure.
-   Add `.gitignore`, `.env.example`, and `requirements.txt`.
-   Create a minimal README.
-   Add a basic Python entry point.

**Deliverable:** A working, version-controlled Python project.

### Phase 2 --- Job discovery engine

Tasks:

-   Choose initial permitted job sources.
-   Implement RSS collector.
-   Implement a company-career-page collector where access is permitted.
-   Add source-specific parsing.
-   Normalize vacancy data.
-   Add network timeouts and error handling.
-   Save sample results.

**Deliverable:** A program that collects and normalizes vacancies.

### Phase 3 --- Job intelligence

Tasks:

-   Configure search preferences.
-   Implement hard eligibility filters.
-   Implement rule-based scoring.
-   Add match categories.
-   Implement duplicate detection.
-   Store job history.
-   Generate the preferred report table.

**Deliverable:** A filtered, deduplicated list of relevant vacancies.

### Phase 4 --- Gmail integration

Tasks:

-   Create dedicated automation Gmail account.
-   Configure selective forwarding from the primary account.
-   Create Google Cloud project.
-   Enable Gmail API.
-   Configure OAuth.
-   Implement message retrieval.
-   Implement classification.
-   Store processed-message IDs.

**Deliverable:** Working recruitment email monitoring.

### Phase 5 --- Notifications

Tasks:

-   Create HTML email report.
-   Configure report delivery.
-   Create Telegram bot.
-   Configure Telegram secrets.
-   Implement concise Telegram messages.
-   Add duplicate-notification protection.
-   Add failure notifications.

**Deliverable:** Email and Telegram reporting.

### Phase 6 --- Cloud deployment

Tasks:

-   Configure GitHub Secrets.
-   Configure restricted access to the private data repository.
-   Implement separate GitHub Actions workflows.
-   Test manual execution.
-   Test scheduled execution.
-   Verify persistence between runs.
-   Test failure and retry behavior.

**Deliverable:** Automated daily cloud execution.

### Phase 7 --- Portfolio preparation

Tasks:

-   Improve README.
-   Add architecture diagram.
-   Add installation instructions.
-   Add sanitized sample reports.
-   Add tests and CI checks.
-   Document configuration and security.
-   Add screenshots using synthetic data.

**Deliverable:** A publishable software engineering portfolio project.

### Estimated development time

A useful initial version may take approximately 1--2 weeks of part-time
development. The actual duration depends on source availability, parsing
complexity, Gmail OAuth setup, and testing.

------------------------------------------------------------------------

## 13. Cost estimate

Target recurring cost for the initial implementation:

  -----------------------------------------------------------------------
  Component                                                 Expected cost
  ------------------------------ ----------------------------------------
  Public GitHub repository                                           Free

  Standard GitHub-hosted Actions                                     Free
  runners for public             
  repositories                   

  Python                                                             Free

  VS Code                                                            Free

  Gmail account                                                      Free

  Gmail API                                 Free within applicable quotas

  SQLite                                                             Free

  RSS feeds                                          Free where available

  Google Alerts                                                      Free

  Telegram Bot API                        Free for ordinary bot messaging

  AI API                                           Not required initially

  VPS                                                        Not required
  -----------------------------------------------------------------------

**Target: Rp0/month**, assuming free-tier availability and usage limits
remain sufficient and selected job sources do not require paid access.

Check current GitHub, Google, and source-provider terms and quotas
before deployment. A free-first design does not guarantee that every
third-party source or future enhancement will remain free.

------------------------------------------------------------------------

## 14. Future enhancements

After the initial release is stable, consider:

1.  **Application analytics dashboard** --- applications, interviews,
    rejections, and response rates.
2.  **AI-based job evaluation** --- explain fit, missing qualifications,
    and role expectations for shortlisted vacancies.
3.  **Application Kanban board** --- track Saved, Applied, Assessment,
    Interview, Offer, and Rejected.
4.  **Telegram interaction** --- commands to view recent jobs or change
    application status.
5.  **More job sources** --- expand only when access is legitimate and
    maintenance is worthwhile.
6.  **CV variants** --- evaluate jobs against different versions of the
    user's CV.
7.  **Weekly summary** --- aggregate job-market activity and application
    progress.

These are future enhancements, not requirements for the first release.

------------------------------------------------------------------------

## 15. Acceptance criteria

The initial system is considered ready when:

-   [ ] The public application repository contains no personal
    credentials or private records.
-   [ ] The private data repository is accessible only through a
    restricted credential.
-   [ ] The job scanner collects vacancies from at least a few reliable,
    permitted sources.
-   [ ] Vacancies are normalized into a consistent schema.
-   [ ] Rule-based filters and scoring produce explainable results.
-   [ ] Duplicate vacancies are not repeatedly reported.
-   [ ] Visa sponsorship and eligibility are not guessed when
    information is absent.
-   [ ] The dedicated Gmail account can retrieve forwarded recruitment
    messages through OAuth.
-   [ ] Recruitment messages are classified and processed without
    repeated alerts.
-   [ ] Email and Telegram reports are delivered successfully.
-   [ ] Data persists between GitHub Actions runs.
-   [ ] Job and email workflows can run independently.
-   [ ] Workflows can be triggered manually.
-   [ ] Daily scheduled execution works.
-   [ ] Failures are logged and can be diagnosed.
-   [ ] Documentation explains setup, configuration, security, and
    limitations.

------------------------------------------------------------------------

## 16. First implementation session: Phase 1

Start with the foundation, before configuring Gmail or job sources.

1.  Confirm access to a GitHub account.
2.  Create the public repository `engineering-job-intelligence`.
3.  Create the private repository `job-scanner-data`.
4.  Clone the public repository to the local computer.
5.  Open it in VS Code.
6.  Create a Python virtual environment.
7.  Add the initial directory structure.
8.  Create `requirements.txt`, `.gitignore`, and `.env.example`.
9.  Add a minimal `main.py`.
10. Run the program locally.
11. Commit and push the initial project.
12. Verify that the repository contains no credentials or personal data.

Only after this works should we configure GitHub Actions.

------------------------------------------------------------------------

## 17. Reference documentation

-   GitHub Actions: https://docs.github.com/en/actions
-   GitHub Actions scheduling:
    https://docs.github.com/en/actions/using-workflows/events-that-trigger-workflows
-   GitHub Actions secrets:
    https://docs.github.com/en/actions/concepts/security/secrets
-   GitHub Actions billing:
    https://docs.github.com/en/billing/concepts/product-billing/github-actions
-   Google Cloud Console: https://console.cloud.google.com/
-   Gmail API Python quickstart:
    https://developers.google.com/workspace/gmail/api/quickstart/python
-   Gmail API OAuth scopes:
    https://developers.google.com/workspace/gmail/api/auth/scopes
-   Telegram Bot API: https://core.telegram.org/bots/api
-   Python: https://www.python.org/
-   Pytest: https://docs.pytest.org/

------------------------------------------------------------------------

## 18. Project guiding principles

1.  **Free-first:** use free and open tools wherever practical.
2.  **Security-first:** never commit credentials or private recruitment
    data.
3.  **Modular:** job discovery and email monitoring must be
    independently executable.
4.  **Explainable:** job scores and classifications should have
    understandable reasons.
5.  **Reliable:** handle source failures, retries, duplicate data, and
    persistence.
6.  **Respect source policies:** do not bypass access controls or
    prohibited scraping restrictions.
7.  **Portfolio-quality:** document the architecture, testing,
    limitations, and setup clearly.
8.  **Incremental development:** build, test, and verify each phase
    before moving forward.

**End goal:** an independent, maintainable engineering job intelligence
platform that runs automatically, keeps personal records separate from
public source code, and demonstrates practical Python and
cloud-automation skills.
