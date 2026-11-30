# Curiousee Scheduler

A Python desktop command-line application for preparing and scheduling
existing YouTube draft videos through the official **YouTube Data API
v3**.

Curiousee Scheduler separates planning from execution. It retrieves your
channel's existing drafts, creates an editable JSON preschedule,
validates your changes, and---only after explicit confirmation---updates
those existing videos with scheduled publication dates.

> **Important:** This project is designed to schedule existing YouTube
> drafts. It does not upload video files, replace videos, delete videos,
> or publish videos immediately.

## Features

-   Google OAuth 2.0 authentication using a Desktop application.
-   Retrieves the authenticated channel's uploaded videos and identifies
    eligible private drafts.
-   Preserves permanent YouTube Video IDs.
-   Generates an editable `data/preschedule_review_*.json` file.
-   Proposes publication slots using a configurable weekly schedule and
    timezone.
-   Validates the edited plan and checks it against current YouTube data
    before execution.
-   Updates existing drafts through `videos.update` and verifies the
    result.
-   Maintains execution journals to support interruption recovery and
    duplicate protection.
-   Generates a CSV scheduling report.
-   Keeps credentials and OAuth tokens separate from source code.

## How it works

The application has two separate operations:

### 1. Prepare Preschedule

1.  Authenticate with the Google account that owns or directly controls
    the YouTube channel.
2.  Retrieve channel and video information.
3.  Identify eligible drafts.
4.  Generate a new review file in `data/`.
5.  Manually edit the proposed titles, metadata, settings, publication
    times, and disclosure values as needed.

This operation is read-only. It does not modify YouTube videos.

### 2. Schedule Videos

1.  Select the exact preschedule file you reviewed and edited.
2.  Confirm that you reviewed it.
3.  Let the application validate the file against current YouTube data.
4.  Review the final execution summary.
5.  Type `SCHEDULE` to authorize the updates.
6.  The application updates and verifies each video, records the
    results, and generates a CSV report.

The application does not schedule anything until the final confirmation
is provided.

## Technology

-   Python 3.15 or later
-   [uv](https://docs.astral.sh/uv/) for Python and dependency
    management
-   [Google API Python
    Client](https://github.com/googleapis/google-api-python-client)
-   [Google Auth
    libraries](https://github.com/googleapis/google-auth-library-python)
-   YouTube Data API v3
-   JSON configuration and preschedule files
-   CSV execution reports

## Project structure

``` text
Curiousee-Scheduler/
├── config/
│   └── publishing.json
├── data/
│   ├── preschedule*.json
│   ├── reports/
│   └── scheduling_runs/
├── logs/
├── secrets/
│   ├── client_secret.json
│   └── token.json
├── src/
│   └── curiousee_scheduler/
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
├── tests/
├── .gitignore
├── pyproject.toml
├── uv.lock
├── README.md
├── SETUP.md
└── USER MANUAL.md
```

The exact contents may evolve as the project develops.

## Configuration

Scheduling defaults are stored in `config/publishing.json`.

The initial configuration uses:

-   Timezone: `Asia/Dhaka`
-   Monday, Wednesday, and Friday
-   7:00 PM local time

Change these values in the configuration file if you want a different
publishing schedule. Proposed dates are also editable in each generated
preschedule.

## Disclosure settings

The project distinguishes between AI assistance and YouTube's altered or
synthetic content disclosure.

-   **AI assistance used** is recorded in the preschedule as
    user-provided information. It is not a YouTube API disclosure field.
-   **Contains synthetic media** maps to YouTube's
    `status.containsSyntheticMedia` property. It should be set according
    to YouTube's disclosure criteria; AI assistance alone does not
    automatically mean this value should be `true`.
-   **Paid promotion** must be checked and set manually in YouTube
    Studio. The application does not claim to change it through the Data
    API.

Review disclosure settings for each video before scheduling.

## Requirements and limitations

-   Use the Google account that owns the channel or has the necessary
    direct account access. YouTube Channel Permissions delegates do not
    automatically receive YouTube Data API access to the channel.
-   The Google Cloud project must have the YouTube Data API v3 enabled
    and a Desktop OAuth client configured.
-   OAuth testing-mode refresh tokens may expire after seven days when
    the application is configured as an external app in Testing status.
-   YouTube API availability and writable properties are governed by
    Google's API. The application does not use browser automation as a
    workaround.
-   Paid-promotion disclosure requires manual action in YouTube Studio.
-   The application only updates existing eligible drafts. It does not
    upload replacement files.

## Installation

See [SETUP.md](SETUP.md) for the complete installation, Google Cloud
configuration, OAuth, and first-run instructions.

## Everyday use

After setup, run:

``` bash
uv run curiousee-scheduler
```

Choose **1. Prepare Preschedule** to retrieve drafts and create a review
file.

Edit that file, then choose **2. Schedule Videos** to validate and
schedule the approved plan.

See [USER MANUAL.md](USER%20MANUAL.md) for the full operating procedure
and safety checks.

## Testing

Run the automated test suite:

``` bash
uv run python -m unittest discover -s tests -v
```

Tests should be run before using a changed version of the application.

## Security

-   Never commit `secrets/client_secret.json` or `secrets/token.json`.
-   Never share OAuth credentials or access tokens publicly.
-   Keep `.gitignore` in place and verify that secret files are excluded
    before pushing to GitHub.
-   Do not paste private credentials into issue trackers, chats, or
    source files.
-   Treat preschedule files, journals, and reports as channel data.

## License

No license has been specified yet. Unless a license is added to this
repository, normal copyright restrictions apply; others do not
automatically receive permission to reuse, modify, or distribute the
code.
