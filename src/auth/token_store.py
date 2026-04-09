from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
_TOKENS_PATH = _DATA_DIR / "tokens.json"
_DEFAULT_USER_KEY = "local-dev"
_ALLOWED_FIELDS = {
    "access_token",
    "refresh_token",
    "token_uri",
    "client_id",
    "client_secret",
    "scopes",
    "expiry",
    "email",
}


def _read_store() -> dict[str, Any]:
    if not _TOKENS_PATH.exists():
        return {}
    try:
        payload = json.loads(_TOKENS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return payload


def _write_store(store: dict[str, Any]) -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = _TOKENS_PATH.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(store, indent=2, ensure_ascii=True), encoding="utf-8")
    temp_path.replace(_TOKENS_PATH)


def _normalize_user_key(user_key: str) -> str:
    key = (user_key or "").strip()
    return key or _DEFAULT_USER_KEY


def save_tokens(user_key: str, data: dict) -> None:
    key = _normalize_user_key(user_key)
    if not isinstance(data, dict):
        return
    filtered = {name: data.get(name) for name in _ALLOWED_FIELDS if name in data}
    store = _read_store()
    store[key] = filtered
    _write_store(store)


def load_tokens(user_key: str) -> Optional[dict]:
    key = _normalize_user_key(user_key)
    store = _read_store()
    payload = store.get(key)
    if not isinstance(payload, dict):
        return None
    return payload


def delete_tokens(user_key: str) -> None:
    key = _normalize_user_key(user_key)
    store = _read_store()
    if key not in store:
        return
    store.pop(key, None)
    _write_store(store)
