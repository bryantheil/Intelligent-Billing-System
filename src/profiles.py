from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, List

import yaml


def _profiles_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "profiles"


def _profile_path(profile_name: str) -> Path:
    normalized = (profile_name or "").strip()
    if not normalized:
        raise ValueError("profile name is required")
    if any(part in normalized for part in ("/", "\\", "..")):
        raise ValueError("invalid profile name")
    return _profiles_dir() / f"{normalized}.yaml"


def _coerce_aliases(value: Any) -> Dict[str, List[str]]:
    if not isinstance(value, dict):
        return {}
    result: Dict[str, List[str]] = {}
    for key, raw_aliases in value.items():
        if not isinstance(key, str):
            continue
        field = key.strip()
        if not field:
            continue
        aliases: List[str] = []
        seen = set()
        if isinstance(raw_aliases, str):
            raw_aliases = [raw_aliases]
        if isinstance(raw_aliases, list):
            for alias in raw_aliases:
                if not isinstance(alias, str):
                    continue
                cleaned = alias.strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    aliases.append(cleaned)
        if aliases:
            result[field] = aliases
    return result


def _coerce_patterns(value: Any) -> Dict[str, str]:
    if not isinstance(value, dict):
        return {}
    result: Dict[str, str] = {}
    for key, raw_pattern in value.items():
        if not isinstance(key, str):
            continue
        field = key.strip()
        if not field:
            continue
        if isinstance(raw_pattern, str):
            result[field] = raw_pattern
    return result


def _sanitize_profile_payload(data: Any) -> Dict[str, Any]:
    payload = data if isinstance(data, dict) else {}
    sanitized: Dict[str, Any] = dict(payload)
    sanitized["aliases"] = _coerce_aliases(payload.get("aliases"))
    sanitized["patterns"] = _coerce_patterns(payload.get("patterns"))
    return sanitized


def list_profiles() -> List[str]:
    directory = _profiles_dir()
    if not directory.exists():
        return []
    return sorted(path.stem for path in directory.glob("*.yaml") if path.is_file())


def load_profile(profile_name: str | None) -> Dict[str, Any]:
    if not profile_name:
        return {}

    profile_path = _profile_path(profile_name)
    if not profile_path.exists():
        return {}

    with profile_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return _sanitize_profile_payload(data)


def get_profile_mappings(profile_name: str) -> Dict[str, Any]:
    data = load_profile(profile_name)
    if not data:
        raise FileNotFoundError(f"profile not found: {profile_name}")
    return {
        "name": profile_name,
        "aliases": data.get("aliases", {}),
        "patterns": data.get("patterns", {}),
    }


def upsert_profile_mappings(
    profile_name: str,
    field_name: str,
    aliases: List[str] | None = None,
    pattern: str | None = None,
) -> Dict[str, Any]:
    field = (field_name or "").strip()
    if not field:
        raise ValueError("field_name is required")

    cleaned_aliases = [alias.strip() for alias in (aliases or []) if isinstance(alias, str) and alias.strip()]
    cleaned_pattern = pattern.strip() if isinstance(pattern, str) else ""

    if not cleaned_aliases and not cleaned_pattern:
        raise ValueError("at least one of aliases or pattern is required")

    profile_path = _profile_path(profile_name)
    profile_path.parent.mkdir(parents=True, exist_ok=True)

    existing_data: Dict[str, Any] = {}
    if profile_path.exists():
        with profile_path.open("r", encoding="utf-8") as handle:
            existing_data = yaml.safe_load(handle) or {}

    sanitized = _sanitize_profile_payload(existing_data)
    aliases_map = sanitized.get("aliases", {})
    patterns_map = sanitized.get("patterns", {})

    if cleaned_aliases:
        current_aliases = aliases_map.get(field, [])
        seen = set(current_aliases)
        for alias in cleaned_aliases:
            if alias not in seen:
                current_aliases.append(alias)
                seen.add(alias)
        aliases_map[field] = current_aliases

    if cleaned_pattern:
        patterns_map[field] = cleaned_pattern

    sanitized["aliases"] = aliases_map
    sanitized["patterns"] = patterns_map

    backup_path = profile_path.with_suffix(".yaml.bak")
    if profile_path.exists():
        shutil.copy2(profile_path, backup_path)
    else:
        backup_path.write_text("{}\n", encoding="utf-8")

    profile_path.write_text(
        yaml.safe_dump(sanitized, sort_keys=False, allow_unicode=False),
        encoding="utf-8",
    )

    try:
        with profile_path.open("r", encoding="utf-8") as handle:
            written = yaml.safe_load(handle) or {}
        validated = _sanitize_profile_payload(written)
        if not isinstance(validated.get("aliases"), dict) or not isinstance(validated.get("patterns"), dict):
            raise ValueError("invalid profile structure")
    except Exception:
        shutil.copy2(backup_path, profile_path)
        raise

    return {
        "name": profile_name,
        "aliases": validated.get("aliases", {}),
        "patterns": validated.get("patterns", {}),
    }
