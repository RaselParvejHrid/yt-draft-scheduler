# Curiousee Scheduler — Codebase Guide

This document explains the internal organization, architecture, execution flow, and responsibilities of the modules in Curiousee Scheduler.

It is intended for developers who want to understand how the application works before reading or modifying its source code.

---

## 1. Project Overview

Curiousee Scheduler is a Python application that retrieves existing YouTube draft videos, prepares a proposed publishing schedule, and schedules approved videos using the official YouTube Data API v3.

The application follows a two-step workflow:

1. **Prepare Preschedule** — Retrieve existing channel data and generate an editable scheduling plan.
2. **Schedule Videos** — Validate the reviewed plan, update existing YouTube drafts, and verify the results.

These operations are deliberately separated. Preparing a schedule does not modify YouTube. Scheduling requires a separate review and confirmation process.

### Architectural principles

- Modular separation of responsibilities.
- Official YouTube Data API v3 integration.
- OAuth 2.0 authentication for desktop applications.
- Configuration separated from application logic.
- Secrets excluded from source control.
- Persistent scheduling records for recovery and duplicate protection.
- Validation before any YouTube modifications.
- Post-update verification.
- Automated tests for important application behavior.

---

## 2. Project Structure

The repository is organized as follows:

```text
Curiousee-Scheduler/
│
├── config/
│   └── publishing.json
│
├── data/
│   ├── preschedule.json
│   ├── preschedule_review_*.json
│   ├── reports/
│   └── scheduling_runs/
│
├── logs/
│
├── secrets/
│   ├── client_secret.json
│   └── token.json
│
├── src/
│   └── curiousee_scheduler/
│       ├── __init__.py
│       ├── auth.py
│       ├── youtube.py
│       ├── drafts.py
│       ├── preschedule.py
│       ├── validation.py
│       ├── updates.py
│       ├── journal.py
│       ├── scheduler.py
│       ├── execution.py
│       ├── reports.py
│       └── main.py
│
├── tests/
│   ├── test_updates.py
│   ├── test_youtube_updates.py
│   ├── test_scheduler.py
│   ├── test_journal.py
│   ├── test_validation.py
│   ├── test_execution.py
│   ├── test_preschedule_generation.py
│   └── test_reports.py
│
├── .gitignore
├── pyproject.toml
├── uv.lock
├── README.md
├── SETUP.md
├── USER MANUAL.md
└── CODEBASE.md
```

Some directories and files are generated at runtime and may not exist in a fresh Git clone.

### Directory responsibilities

| Directory               | Responsibility                                     |
| ----------------------- | -------------------------------------------------- |
| `config/`               | User-adjustable application settings               |
| `data/`                 | Preschedule files, scheduling records, and reports |
| `data/reports/`         | Generated scheduling reports                       |
| `data/scheduling_runs/` | Execution journals and recovery information        |
| `logs/`                 | Application logs, where applicable                 |
| `secrets/`              | OAuth credentials and authentication tokens        |
| `src/`                  | Application source code                            |
| `tests/`                | Automated tests                                    |

**Important:** `secrets/`, `data/`, and `logs/` are excluded from Git. They contain private information or runtime-generated files.

---

## 3. Application Entry Point

### `main.py`

Location: `src/curiousee_scheduler/main.py`

This is the application's entry point and command-line interface.

Its responsibilities include:

- Displaying the main menu.
- Accepting the user's operation selection.
- Starting the preschedule preparation workflow.
- Starting the scheduling workflow.
- Handling user confirmations.
- Managing the high-level recovery interaction.

The main menu provides two separate operations:

```text
Curiousee Scheduler

1. Prepare Preschedule
2. Schedule Videos
```

The entry point coordinates the application but delegates the actual work to specialized modules.

This keeps the user interface separate from business logic.

---

## 4. Module Responsibilities

### 4.1 Authentication — `auth.py`

Handles Google OAuth 2.0 authentication.

Responsibilities:

- Load the OAuth Desktop application credentials.
- Authenticate the Google account.
- Obtain and refresh access tokens when possible.
- Store authentication tokens locally.
- Create an authenticated YouTube API service.

The application uses the `youtube.force-ssl` OAuth scope.

Authentication credentials and tokens are stored in `secrets/` and must never be committed to Git.

### 4.2 YouTube API Integration — `youtube.py`

Provides the application's interface to the official YouTube Data API v3.

Responsibilities include:

- Creating authenticated API requests.
- Retrieving channel information.
- Finding the channel's uploads playlist.
- Retrieving uploaded video IDs.
- Fetching video metadata.
- Updating existing video resources.
- Handling API pagination.

The module separates API communication from the application's scheduling logic.

It works with existing YouTube videos rather than uploading replacement video files.

### 4.3 Draft Identification — `drafts.py`

Identifies eligible draft videos from the retrieved channel data.

It distinguishes private drafts from videos that have already been scheduled or published.

Video IDs are used as permanent identifiers. Titles are never treated as unique identifiers.

The module also provides consistent ordering of draft videos for preschedule preparation.

### 4.4 Preschedule Preparation — `preschedule.py`

Builds the proposed publishing plan.

Responsibilities:

- Retrieve eligible draft information through the other application modules.
- Preserve existing video metadata.
- Generate proposed metadata and publication times.
- Apply configured publishing rules.
- Skip occupied publishing slots.
- Use the configured timezone.
- Generate a reviewable JSON file.
- Avoid overwriting existing review files.

The generated preschedule contains the information needed for the next stage, including permanent Video IDs, metadata, proposed settings, disclosure information, and validation-related fields.

Preschedule preparation is read-only with respect to YouTube.

### 4.5 Validation — `validation.py`

Validates a proposed scheduling plan before any modifications are made.

Validation includes:

- JSON structure and required fields.
- Video ID validity.
- Current YouTube video status.
- Publication time validity.
- Metadata values.
- Duplicate video protection.
- Scheduling conflicts.
- Disclosure-related checks.
- Existing scheduling execution records.

Validation helps prevent invalid requests and unintended changes.

### 4.6 Update Construction — `updates.py`

Prepares the writable YouTube API resource data.

Its responsibilities include:

- Building the metadata update payload.
- Preserving existing values when fields are not being changed.
- Preparing the video status and publication time.
- Separating writable API properties from internal application metadata.

YouTube's API does not make every visible YouTube Studio setting writable.

For example, paid-promotion disclosure requires manual handling in YouTube Studio. The application must not claim that this setting was changed through the API.

### 4.7 Execution Journal — `journal.py`

Maintains persistent records of scheduling operations.

The journal supports:

- Tracking individual video operations.
- Recording execution attempts.
- Recording operation states.
- Storing API response summaries.
- Protecting against accidental duplicate execution.
- Supporting interrupted-execution recovery.
- Associating an execution with its approved preschedule through a SHA-256 fingerprint.

The journal is particularly important because an application can stop unexpectedly while processing multiple videos.

Persistent records help determine which operations succeeded and which still need attention.

### 4.8 Scheduling Coordination — `scheduler.py`

Coordinates the scheduling preflight and confirmation process.

Responsibilities include:

- Checking the selected preschedule.
- Matching it with the appropriate execution journal.
- Performing preflight validation.
- Preparing the final execution summary.
- Requiring explicit confirmation before scheduling.
- Supporting the recovery workflow.

This module ensures that the user has an opportunity to review the proposed changes before they are sent to YouTube.

### 4.9 Scheduling Execution — `execution.py`

Performs the actual scheduling operations.

Responsibilities:

1. Process eligible videos.
2. Construct the appropriate update request.
3. Update the existing YouTube draft.
4. Verify the resulting video information.
5. Record the outcome in the execution journal.
6. Handle failures and recovery states.

The application updates existing drafts. It does not upload replacement files or intentionally publish videos immediately.

Each video's outcome is recorded so that failures can be distinguished from successful operations.

### 4.10 Reporting — `reports.py`

Generates the final scheduling report.

The report is saved as:

```text
data/reports/scheduling_report.csv
```

It includes information such as:

- Video ID.
- Original and final title.
- Scheduled publication date and time.
- Timezone.
- Disclosure verification.
- Operation status.
- Errors and manual-action requirements.

The report distinguishes successful, already scheduled, skipped, failed, and manual-action-required operations.

---

## 5. Configuration

### `config/publishing.json`

Stores adjustable publishing preferences.

Example:

```json
{
    "timezone": "Asia/Dhaka",
    "publishing_days": [0, 2, 4],
    "publishing_time": "19:00",
    "default_disclosures": {
        "paid_promotion": false,
        "ai_assistance_used": true,
        "contains_synthetic_media": true
    }
}
```

Publishing days use Python's weekday numbering:

| Value | Day       |
| ----: | --------- |
|     0 | Monday    |
|     1 | Tuesday   |
|     2 | Wednesday |
|     3 | Thursday  |
|     4 | Friday    |
|     5 | Saturday  |
|     6 | Sunday    |

The current configuration schedules videos on Monday, Wednesday, and Friday at 7:00 PM in `Asia/Dhaka`.

Configuration values are kept outside the source code so publishing preferences can be changed without modifying application logic.

---

## 6. Application Execution Flow

### Step 1 — Prepare Preschedule

The preparation workflow follows this general sequence:

```text
main.py
   |
   v
auth.py
   |
   v
youtube.py
   |
   v
drafts.py
   |
   v
preschedule.py
   |
   v
data/preschedule_review_*.json
```

1. The user selects **Prepare Preschedule**.
2. The application authenticates with Google.
3. The YouTube API retrieves channel and video information.
4. Eligible drafts are identified.
5. Existing scheduled videos are considered when finding available slots.
6. Proposed publication times and metadata are generated.
7. A new review file is created.

No YouTube video is modified during this workflow.

The user then manually reviews and edits the JSON file.

### Step 2 — Schedule Videos

The scheduling workflow follows this general sequence:

```text
main.py
   |
   v
validation.py
   |
   v
scheduler.py
   |
   v
journal.py
   |
   v
updates.py
   |
   v
execution.py
   |
   +----> youtube.py
   |
   +----> journal.py
   |
   v
reports.py
   |
   v
scheduling_report.csv
```

1. The user selects **Schedule Videos**.
2. The user selects a previously reviewed preschedule file.
3. The application authenticates with Google.
4. The plan is validated against current YouTube information.
5. A summary of proposed changes is displayed.
6. The user confirms the reviewed plan.
7. The application updates eligible existing drafts.
8. Each update is verified.
9. Execution results are recorded.
10. A CSV report is generated.

The scheduling operation requires explicit confirmation. Generating a preschedule never automatically starts scheduling.

---

## 7. Publishing Schedule and Timezones

The publishing schedule is configurable.

Current defaults:

- Monday — 7:00 PM
- Wednesday — 7:00 PM
- Friday — 7:00 PM
- Timezone — `Asia/Dhaka`

The application uses timezone-aware date and time handling.

Existing scheduled videos are considered when assigning new slots. Occupied slots are skipped, and videos are assigned to consecutive available publishing slots.

The scheduling logic must account for:

- Past publication times.
- Duplicate time slots.
- Month boundaries.
- Year boundaries.
- Timezone conversion.
- Existing scheduled videos.

Publication times in the preschedule can be manually edited before execution.

---

## 8. Disclosure Handling

The application distinguishes between disclosure information that can be managed through the API and settings that require manual action.

### AI and synthetic-media disclosure

The YouTube API supports the `status.containsSyntheticMedia` property.

This property indicates whether a video contains realistic altered or synthetic content requiring disclosure.

It does not simply mean that AI was used somewhere during production.

### Paid-promotion disclosure

Paid-promotion disclosure is not available as a documented writable property in the YouTube Data API v3 video update resource.

Consequently, the application flags this setting for manual review in YouTube Studio rather than claiming that it has changed the setting.

Internal review information is not automatically sent to YouTube as an API property.

---

## 9. Reliability and Recovery

Scheduling multiple videos involves multiple API requests. An interruption can occur after some videos have been successfully updated.

The application therefore uses persistent execution journals and recovery checks.

Important safeguards include:

- Preschedule fingerprints.
- Persistent operation states.
- Duplicate protection.
- API response recording.
- Post-update verification.
- Failure tracking.
- Recovery of interrupted operations.

Recovery must use the original approved preschedule associated with the execution journal. A different or modified plan must not silently replace it.

Failed operations and manual-action-required operations are distinguished from successful operations.

---

## 10. Testing

Automated tests are located in `tests/`.

They cover important areas of application behavior, including:

- API update construction.
- YouTube update handling.
- Scheduling calculations.
- Journal behavior.
- Validation.
- Execution.
- Preschedule generation.
- Report generation.

Run the complete test suite from the project root:

```powershell
uv run python -m unittest discover -s tests -v
```

The tests help detect regressions when application modules are modified.

A passing test suite does not replace final verification against YouTube after real scheduling operations.

---

## 11. Dependencies and Packaging

The project uses `uv` for Python environment and dependency management.

The main dependencies are:

| Package                    | Purpose                                   |
| -------------------------- | ----------------------------------------- |
| `google-api-python-client` | Communicates with the YouTube Data API v3 |
| `google-auth-oauthlib`     | Implements Google OAuth authentication    |
| `tzdata`                   | Provides timezone database information    |

The project uses a `src/` package layout.

The package is installed through the project configuration in `pyproject.toml`.

The console entry point is:

```toml
[project.scripts]
curiousee-scheduler = "curiousee_scheduler.main:main"
```

This allows the application to be launched with:

```powershell
uv run curiousee-scheduler
```

`uv.lock` records the resolved dependency versions to help maintain consistent environments.

---

## 12. Guidelines for Contributors

When modifying the codebase:

1. Keep each module focused on its existing responsibility.
2. Avoid placing API communication directly inside the command-line interface.
3. Keep secrets outside source code and configuration files intended for Git.
4. Never use video titles as unique identifiers.
5. Preserve existing video metadata unless the user explicitly requests changes.
6. Never replace existing video uploads.
7. Do not bypass the review and confirmation workflow.
8. Keep API limitations explicit.
9. Add or update tests when changing application behavior.
10. Verify that failures and recovery states are reported accurately.

### Before submitting changes

Run:

```powershell
uv sync
uv run python -m unittest discover -s tests -v
```

Inspect the Git changes:

```powershell
git status
git diff
```

Never commit OAuth credentials, tokens, private scheduling data, execution journals, or logs.

---

## 13. Further Development

The current architecture is designed to support future expansion without requiring the application to be rewritten.

Potential future improvements include:

- A graphical desktop interface.
- Multiple authorized YouTube channels.
- Metadata templates.
- Batch management.
- Scheduling analytics.
- Additional reporting capabilities.
- Content-production integrations.

These features should be introduced incrementally while preserving the existing separation of responsibilities and scheduling safeguards.

---

## 14. Where to Start Reading the Code

For developers exploring the project for the first time, this is a useful reading order:

1. `main.py` — Understand how the application starts and interacts with the user.
2. `auth.py` — Understand authentication.
3. `youtube.py` — Understand communication with YouTube.
4. `drafts.py` — Understand draft identification.
5. `preschedule.py` — Understand schedule generation.
6. `validation.py` — Understand pre-execution checks.
7. `updates.py` — Understand API update construction.
8. `journal.py` — Understand persistent execution records.
9. `scheduler.py` — Understand scheduling coordination.
10. `execution.py` — Understand actual scheduling operations.
11. `reports.py` — Understand result reporting.

Reading the modules in this order provides a natural progression from application entry point to external API communication, business logic, execution, and reporting.

---

**Curiousee Scheduler**

*Prepare carefully. Review deliberately. Schedule reliably.*