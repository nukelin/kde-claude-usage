import json
import os
from pathlib import Path


class CredentialsError(Exception):
    pass


CREDENTIALS_PATH = Path.home() / ".claude" / ".credentials.json"


def load_token() -> str:
    if not CREDENTIALS_PATH.exists():
        raise CredentialsError(f"Credentials file not found: {CREDENTIALS_PATH}")
    try:
        with open(CREDENTIALS_PATH) as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise CredentialsError(f"Invalid JSON in credentials file: {e}")
    try:
        token = data["claudeAiOauth"]["accessToken"]
    except (KeyError, TypeError):
        raise CredentialsError("Could not find claudeAiOauth.accessToken in credentials")
    if not token:
        raise CredentialsError("Access token is empty")
    return token
