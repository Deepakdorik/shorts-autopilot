"""One-time step: sign in to the YouTube channel and save the access token locally."""
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from . import config
from .youtube import SCOPES, TOKEN_FILE, check_channel


def main() -> None:
    client_file = config.ROOT / "secrets" / "client_secret.json"
    if not client_file.exists():
        raise SystemExit(f"Put the Google OAuth file here first: {client_file}")
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES)
    credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    if not credentials.refresh_token:
        raise SystemExit("Google did not return a refresh token. Run this command again.")
    try:
        check_channel(build("youtube", "v3", credentials=credentials, cache_discovery=False))
    except RuntimeError as error:
        raise SystemExit(f"Not saved. {error}. Run this again and choose {config.CHANNEL_NAME}.")
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")
    print(f"Connected to {config.CHANNEL_HANDLE}. Token saved to {TOKEN_FILE}")


if __name__ == "__main__":
    main()
