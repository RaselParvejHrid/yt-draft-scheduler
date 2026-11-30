
"""Google OAuth authentication for Curiousee Scheduler."""

from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow


# Resolve the project root from this file's location.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Keep OAuth credentials and user tokens outside the source directory.
CLIENT_SECRETS_FILE = PROJECT_ROOT / "secrets" / "client_secret.json"
TOKEN_FILE = PROJECT_ROOT / "secrets" / "token.json"


SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


def get_credentials() -> Credentials:
    """Load, refresh, or obtain Google OAuth credentials."""

    if not CLIENT_SECRETS_FILE.is_file():
        raise FileNotFoundError(
            "OAuth client credentials were not found. "
            f"Expected file: {CLIENT_SECRETS_FILE}"
        )

    credentials = None

    # Reuse an existing authorization if we have one.
    if TOKEN_FILE.is_file():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE),
            SCOPES,
        )

    # An unexpired access token can be used immediately.
    if credentials and credentials.valid:
        return credentials

    # If the access token expired, try using its refresh token.
    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError:
            # The authorization may have expired or been revoked.
            # Obtain a new authorization below.
            credentials = None

    # No usable authorization remains: start the browser-based OAuth flow.
    if not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRETS_FILE),
            SCOPES,
        )

        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="select_account consent",
        )

    if not credentials.valid:
        raise RuntimeError("Google OAuth did not return valid credentials.")

    # Store the token securely for subsequent executions.
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")

    return credentials
