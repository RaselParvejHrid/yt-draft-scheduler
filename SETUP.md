# Setup Guide

This guide explains how to download Curiousee Scheduler from GitHub,
install its Python dependencies, configure Google Cloud OAuth, and run
it for the first time.

## 1. Requirements

Install the following:

1.  **Python 3.15 or later.** The project currently declares Python
    `>=3.15` in `pyproject.toml`.
2.  **uv**, the Python project and package manager:
    <https://docs.astral.sh/uv/getting-started/installation/>.
3.  **Git**, if you plan to clone the repository:
    <https://git-scm.com/downloads>.
4.  A Google account with direct access to the YouTube channel you want
    to manage.

You can check the installations in a terminal:

``` bash
python --version
uv --version
git --version
```

The Python version should satisfy the requirement in `pyproject.toml`.

## 2. Download the repository

### Option A --- Clone with Git

Open a terminal and run:

``` bash
git clone https://github.com/RaselParvejHrid/yt-draft-scheduler
cd Curiousee-Scheduler
```

Replace `https://github.com/RaselParvejHrid/yt-draft-scheduler` with the repository's actual GitHub
clone URL.

### Option B --- Download ZIP

1.  Open the repository on GitHub.
2.  Select **Code → Download ZIP**.
3.  Extract the ZIP file.
4.  Open a terminal in the extracted `Curiousee-Scheduler` folder.

## 3. Install project dependencies

From the repository's root directory, run:

``` bash
uv sync
```

`uv` reads `pyproject.toml` and `uv.lock`, creates or updates the
project environment, and installs the required packages.

Do not install dependencies manually unless you have a specific reason
to do so. The lock file is intended to keep installations reproducible.

## 4. Configure Google Cloud

Curiousee Scheduler uses the official YouTube Data API v3 and Google
OAuth 2.0. It does not ask for your Google password.

### 4.1 Create or select a Google Cloud project

1.  Open <https://console.cloud.google.com/>.
2.  Sign in to the Google account you will use for YouTube.
3.  Create a Google Cloud project or select an existing project.

### 4.2 Enable YouTube Data API v3

1.  Open **APIs & Services → Library**.
2.  Search for **YouTube Data API v3**.
3.  Open it and select **Enable**.

### 4.3 Configure OAuth consent

1.  Open **Google Auth Platform** in the Google Cloud Console.
2.  Configure the app information and audience as required by Google's
    current setup flow.
3.  If the app is External and remains in Testing mode, add the Google
    account you will use as a test user.
4.  Add the YouTube scope requested by the application:

``` text
https://www.googleapis.com/auth/youtube.force-ssl
```

This is the OAuth scope used by the application for reading
channel/video data and updating eligible video resources. It is a broad
YouTube scope; approve it only for a copy of the application you trust.

Google's console labels and navigation can change. Follow the current
Google Cloud instructions if the screens differ.

### 4.4 Create a Desktop OAuth client

1.  In Google Auth Platform, open **Clients**.
2.  Create an OAuth client.
3.  Choose **Desktop app** as the application type.
4.  Create the client and download its JSON file.

Do not create a Web application OAuth client for this desktop
application.

## 5. Place the OAuth client file

In the repository root, create the `secrets` directory if it does not
already exist.

Place the downloaded OAuth client JSON file at exactly:

``` text
secrets/client_secret.json
```

The application expects this path. Do not rename it to `token.json`.

The application creates and stores its OAuth token separately at:

``` text
secrets/token.json
```

Both files contain sensitive authentication information. Never commit
them to GitHub or send them to another person.

Before continuing, verify that `.gitignore` excludes at least:

``` gitignore
secrets/
```

Also check Git's view of the files before pushing:

``` bash
git status --short
```

The contents of `secrets/` must not appear as files staged for commit.

## 6. Run the application

From the repository root:

``` bash
uv run curiousee-scheduler
```

On the first run, a browser window should open for Google OAuth consent.

1.  Sign in with the Google account that owns or directly controls the
    target YouTube channel.
2.  Review the requested permissions.
3.  Approve access.
4.  Return to the terminal after authentication completes.

The application stores the resulting token in `secrets/token.json` for
subsequent runs.

If the OAuth flow fails, check that: - You enabled YouTube Data API v3
in the correct Google Cloud project. - The downloaded JSON is a Desktop
OAuth client. - The file is named `client_secret.json` and is in
`secrets/`. - Your Google account is an allowed test user if the app is
in Testing mode. - You signed in with the correct channel-owning
account.

**Channel access note:** Inviting a Google account through YouTube
Studio's Channel Permissions does not automatically grant that delegate
YouTube Data API access. Use the original channel-owning Google account
where necessary.

## 7. Verify the installation

Run the test suite:

``` bash
uv run python -m unittest discover -s tests -v
```

A successful run should end with an `OK` result and no failing tests.

Then launch the application:

``` bash
uv run curiousee-scheduler
```

The menu should offer:

``` text
1. Prepare Preschedule
2. Schedule Videos
0. Exit
```

For the first operational run, choose **1. Prepare Preschedule**. Follow
[USER MANUAL.md](USER%20MANUAL.md) before scheduling anything.

## 8. Updating the application

If you cloned the repository with Git:

``` bash
git pull
uv sync
uv run python -m unittest discover -s tests -v
```

Then launch it again:

``` bash
uv run curiousee-scheduler
```

Before updating, back up any preschedule files you have manually edited.
Never assume a new version will preserve uncommitted local changes.

## Troubleshooting

### `uv` is not recognized

Install uv using its official instructions, close and reopen the
terminal, and run:

``` bash
uv --version
```

### Python version is incompatible

Check:

``` bash
python --version
```

Install a Python version that satisfies `requires-python` in
`pyproject.toml`. The current project requires Python 3.15 or later.

### OAuth client file not found

Confirm this exact path exists:

``` text
secrets/client_secret.json
```

### OAuth access denied

Check the OAuth consent configuration, test-user list, enabled API,
requested scope, and Google account.

### No channel or videos are found

Confirm that the browser OAuth flow used the correct Google account. The
authenticated account must have the necessary direct API access to the
channel.

### Refresh token expires

If the OAuth consent configuration is External and in Testing status,
Google may issue refresh tokens that expire after seven days. Review the
current OAuth publishing-status requirements and configure the consent
screen appropriately for your use case.

## Security checklist

-   [ ] `secrets/client_secret.json` exists locally.
-   [ ] `secrets/token.json` is generated locally after OAuth.
-   [ ] `secrets/` is ignored by Git.
-   [ ] No credentials or tokens are committed.
-   [ ] The correct Google account authenticated.
-   [ ] The automated tests pass.
