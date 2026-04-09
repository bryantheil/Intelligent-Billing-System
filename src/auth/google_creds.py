from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from .token_store import load_tokens, save_tokens


def _parse_expiry(raw: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _normalize_expiry_for_google_auth(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    # google-auth compares against a naive UTC datetime internally.
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _serialize_expiry(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def get_oauth_credentials(user_key: str = "local-dev") -> Credentials:
    token_data = load_tokens(user_key)
    if not token_data:
        raise ValueError("Google not connected")

    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    if not access_token and not refresh_token:
        raise ValueError("Google not connected")

    scopes = token_data.get("scopes")
    if isinstance(scopes, str):
        scopes = [scopes]
    if scopes is not None and not isinstance(scopes, list):
        scopes = None

    credentials = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri=token_data.get("token_uri"),
        client_id=token_data.get("client_id"),
        client_secret=token_data.get("client_secret"),
        scopes=scopes,
    )

    parsed_expiry = _parse_expiry(token_data.get("expiry"))
    if parsed_expiry is not None:
        credentials.expiry = _normalize_expiry_for_google_auth(parsed_expiry)

    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except Exception as exc:
            raise ValueError("Google not connected") from exc

        updated = dict(token_data)
        updated["access_token"] = credentials.token
        updated["expiry"] = _serialize_expiry(credentials.expiry)
        if credentials.refresh_token:
            updated["refresh_token"] = credentials.refresh_token
        save_tokens(user_key, updated)

    if not credentials.token and not credentials.refresh_token:
        raise ValueError("Google not connected")

    return credentials


def get_connected_email(user_key: str = "local-dev") -> str | None:
    token_data = load_tokens(user_key)
    if not token_data:
        return None
    email = token_data.get("email")
    if isinstance(email, str) and email.strip():
        return email.strip()
    return None
