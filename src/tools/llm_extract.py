import json
import os
import re
import time
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from ..config import get_env
from ..schemas import ExtractFieldsInput, FieldExtraction, FieldExtractionResult

_RESULT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "field_name": {"type": "string"},
                    "value": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "evidence": {"type": "string"},
                },
                "required": ["field_name", "value", "confidence", "evidence"],
            },
        },
        "overall_confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "notes": {"type": "string"},
    },
    "required": ["fields", "overall_confidence", "notes"],
}

_BUILTIN_ALIASES: Dict[str, List[str]] = {
    "date": ["Print Time", "Print Date", "Pick Release", "Delivery Date/Time"],
    "time": ["Print Time", "Pick Release", "Delivery Date/Time"],
    "inventory_account": ["Inventory Account"],
    "service_order_number": ["Service Order #", "Service Order"],
}

_WEEKDAY_RE = r"(?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)"
_TIME_RE = re.compile(r"(?i)\b([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\b")
_DASH_DATE_RE = re.compile(r"(?i)\b([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4})\b")
_ISO_DATE_RE = re.compile(r"\b([0-9]{4}-[0-9]{2}-[0-9]{2})\b")
_PRINT_TIME_RE = re.compile(
    r"(?is)\bPrint\s*Time\s*:?\s*([0-9]{1,2}-[A-Za-z]{3,9}-[0-9]{4})\s+([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))\b"
)
_LONG_DATE_RE = re.compile(
    rf"(?i)\b(?:{_WEEKDAY_RE}\b)?[^A-Za-z0-9]{{0,6}}([A-Za-z]{{3,9}})[^A-Za-z0-9]{{0,6}}([0-9]{{1,2}})\s*,\s*([0-9]{{4}})\b"
)
_MONTH_MAP = {
    "JAN": 1,
    "JANUARY": 1,
    "FEB": 2,
    "FEBRUARY": 2,
    "MAR": 3,
    "MARCH": 3,
    "APR": 4,
    "APRIL": 4,
    "MAY": 5,
    "JUN": 6,
    "JUNE": 6,
    "JUL": 7,
    "JULY": 7,
    "AUG": 8,
    "AUGUST": 8,
    "SEP": 9,
    "SEPT": 9,
    "SEPTEMBER": 9,
    "OCT": 10,
    "OCTOBER": 10,
    "NOV": 11,
    "NOVEMBER": 11,
    "DEC": 12,
    "DECEMBER": 12,
}


def _build_prompt(extracted_text: str, requested_fields: List[str], profile_hints: Dict) -> str:
    fields_list = ", ".join(requested_fields)
    hints_json = json.dumps(profile_hints, ensure_ascii=True)
    schema_json = json.dumps(_RESULT_SCHEMA, ensure_ascii=True)
    return (
        "You are an extraction engine. Return ONLY valid JSON matching this JSON schema:\\n"
        f"{schema_json}\\n"
        "Rules:\\n"
        "- Use requested_fields exactly as provided.\\n"
        "- For missing fields, set value=\"\", confidence between 0.0 and 0.2, evidence=\"\".\\n"
        "- Evidence must be a short snippet from the text.\\n"
        "- Confidence must be between 0 and 1.\\n"
        "- No extra keys, no prose.\\n"
        f"Requested fields: {fields_list}\\n"
        f"Profile hints (JSON): {hints_json}\\n"
        "Document text:\\n"
        f"{extracted_text}\\n"
    )


def _build_fix_prompt(
    extracted_text: str,
    requested_fields: List[str],
    profile_hints: Dict,
    invalid_response: str,
) -> str:
    fields_list = ", ".join(requested_fields)
    hints_json = json.dumps(profile_hints, ensure_ascii=True)
    schema_json = json.dumps(_RESULT_SCHEMA, ensure_ascii=True)
    return (
        "The previous response was invalid JSON or did not match the schema. "
        "Fix it by returning ONLY valid JSON matching this JSON schema:\\n"
        f"{schema_json}\\n"
        "Rules:\\n"
        "- Use requested_fields exactly as provided.\\n"
        "- For missing fields, set value=\"\", confidence between 0.0 and 0.2, evidence=\"\".\\n"
        "- Evidence must be a short snippet from the text.\\n"
        "- Confidence must be between 0 and 1.\\n"
        "- No extra keys, no prose.\\n"
        f"Requested fields: {fields_list}\\n"
        f"Profile hints (JSON): {hints_json}\\n"
        "Invalid response:\\n"
        f"{invalid_response}\\n"
        "Document text:\\n"
        f"{extracted_text}\\n"
    )


def _call_openai_chat(prompt: str, model: str, api_key: str) -> str:
    mock_response = os.getenv("LLM_MOCK_RESPONSE")
    if mock_response:
        return mock_response
    from openai import OpenAI

    client = OpenAI(api_key=api_key, timeout=30)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "Return only strict JSON that matches the provided schema.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content if response.choices else None
    if not content:
        raise RuntimeError("OpenAI returned empty response")
    return content


def _call_ollama_chat(prompt: str, model: str, base_url: str) -> str:
    mock_response = os.getenv("LLM_MOCK_RESPONSE")
    if mock_response:
        return mock_response

    response = httpx.post(
        f"{base_url.rstrip('/')}/api/chat",
        json={
            "model": model,
            "stream": False,
            "messages": [
                {
                    "role": "system",
                    "content": "Return only strict JSON that matches the provided schema.",
                },
                {"role": "user", "content": prompt},
            ],
        },
        timeout=30.0,
    )
    response.raise_for_status()
    payload = response.json()
    content = ""
    if isinstance(payload, dict):
        message = payload.get("message")
        if isinstance(message, dict):
            content = (message.get("content") or "").strip()
        if not content:
            response_value = payload.get("response")
            if isinstance(response_value, str):
                content = response_value.strip()
    if not content:
        raise RuntimeError("Ollama returned empty response")
    return content


def _call_with_retry(
    call_name: str,
    call_fn,
    *args: Any,
) -> str:
    logger = logging.getLogger(__name__)
    max_attempts = 3
    base_delay = 0.5
    for attempt in range(1, max_attempts + 1):
        try:
            return call_fn(*args)
        except Exception as exc:
            if attempt == max_attempts:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                f"{call_name}_retry",
                extra={"attempt": attempt, "error": exc.__class__.__name__, "delay": delay},
            )
            time.sleep(delay)


def _call_openai_with_retry(prompt: str, model: str, api_key: str) -> str:
    return _call_with_retry("openai", _call_openai_chat, prompt, model, api_key)


def _call_ollama_with_retry(prompt: str, model: str, base_url: str) -> str:
    return _call_with_retry("ollama", _call_ollama_chat, prompt, model, base_url)


def _is_rate_limit_error(exc: Exception) -> bool:
    if exc.__class__.__name__ == "RateLimitError":
        return True
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    status = getattr(exc, "status", None)
    if status == 429:
        return True
    response = getattr(exc, "response", None)
    response_status = getattr(response, "status_code", None)
    return response_status == 429


def _validate_result_payload(payload: Dict[str, Any]) -> FieldExtractionResult:
    if hasattr(FieldExtractionResult, "model_validate"):
        return FieldExtractionResult.model_validate(payload)
    return FieldExtractionResult.parse_obj(payload)


def _match_print_time(extracted_text: str, profile_patterns: Dict[str, Any] | None = None) -> tuple[str, str, str]:
    patterns: List[re.Pattern[str] | str] = []
    if isinstance(profile_patterns, dict):
        configured = profile_patterns.get("print_time")
        if isinstance(configured, str) and configured:
            patterns.append(configured)
    patterns.append(_PRINT_TIME_RE)

    for pattern in patterns:
        try:
            match = re.search(pattern, extracted_text) if isinstance(pattern, str) else pattern.search(extracted_text)
        except re.error:
            continue
        if not match:
            continue
        try:
            raw_date = match.group(1).strip()
            raw_time = match.group(2).strip()
        except IndexError:
            continue
        date_value = _normalize_date_text(raw_date)
        time_value = _normalize_time_text(raw_time)
        if date_value and time_value:
            return date_value, time_value, match.group(0).strip()[:200]

    return "", "", ""


def _prefer_print_time_fields(
    result: FieldExtractionResult,
    extracted_text: str,
    requested_fields: List[str],
    profile_hints: Dict,
) -> FieldExtractionResult:
    if "date" not in requested_fields and "time" not in requested_fields:
        return result

    profile_patterns = profile_hints.get("patterns", {}) if isinstance(profile_hints, dict) else {}
    date_value, time_value, evidence = _match_print_time(extracted_text, profile_patterns)
    if not evidence:
        return result

    fields: List[FieldExtraction] = []
    changed = False
    for field in result.fields:
        if field.field_name == "date" and "date" in requested_fields:
            changed = changed or field.value != date_value or field.evidence != evidence
            fields.append(
                FieldExtraction(
                    field_name=field.field_name,
                    value=date_value,
                    confidence=max(float(field.confidence or 0.0), 0.9),
                    evidence=evidence,
                )
            )
        elif field.field_name == "time" and "time" in requested_fields:
            changed = changed or field.value != time_value or field.evidence != evidence
            fields.append(
                FieldExtraction(
                    field_name=field.field_name,
                    value=time_value,
                    confidence=max(float(field.confidence or 0.0), 0.9),
                    evidence=evidence,
                )
            )
        else:
            fields.append(field)

    if not changed:
        return result

    notes = result.notes or ""
    override_note = "date/time sourced from Print Time"
    if override_note not in notes:
        notes = f"{notes}; {override_note}".strip("; ")

    extracted_fields = [field for field in fields if field.value]
    overall_confidence = (
        sum(field.confidence for field in extracted_fields) / len(extracted_fields)
        if extracted_fields
        else result.overall_confidence
    )
    return FieldExtractionResult(
        fields=fields,
        overall_confidence=max(float(result.overall_confidence or 0.0), overall_confidence),
        notes=notes,
    )


def _parse_llm_response(
    response_text: str,
    requested_fields: List[str],
) -> FieldExtractionResult:
    payload = json.loads(response_text)
    raw_result = _validate_result_payload(payload)

    field_map = {field.field_name: field for field in raw_result.fields}
    normalized_fields: List[FieldExtraction] = []
    missing_fields: List[str] = []

    for field_name in requested_fields:
        if field_name in field_map:
            source = field_map[field_name]
            value = source.value or ""
            confidence = float(source.confidence or 0.0)
            evidence = source.evidence or ""
            if not value:
                confidence = min(confidence, 0.1)
                missing_fields.append(field_name)
            confidence = max(0.0, min(confidence, 1.0))
            normalized_fields.append(
                FieldExtraction(
                    field_name=field_name,
                    value=value,
                    confidence=confidence,
                    evidence=evidence,
                )
            )
        else:
            missing_fields.append(field_name)
            normalized_fields.append(
                FieldExtraction(
                    field_name=field_name,
                    value="",
                    confidence=0.0,
                    evidence="",
                )
            )

    notes = raw_result.notes or ""
    if missing_fields:
        missing_note = f"missing fields: {', '.join(missing_fields)}"
        notes = f"{notes}; {missing_note}".strip("; ")

    overall_confidence = float(raw_result.overall_confidence or 0.0)
    overall_confidence = max(0.0, min(overall_confidence, 1.0))

    return FieldExtractionResult(
        fields=normalized_fields,
        overall_confidence=overall_confidence,
        notes=notes,
    )


def _get_openai_config() -> tuple[str, Optional[str], Optional[str]]:
    provider = (get_env("LLM_PROVIDER", "regex") or "regex").strip().lower()
    model = get_env("LLM_MODEL", "gpt-4o-mini")
    api_key = get_env("OPENAI_API_KEY")
    return provider, model, api_key


def _get_ollama_config() -> tuple[str, str]:
    base_url = get_env("OLLAMA_BASE_URL", "http://localhost:11434")
    model = get_env("OLLAMA_MODEL", "llama3.2-vision")
    return base_url, model


def _candidate_labels_for_field(field_name: str, profile_aliases: Dict[str, Any]) -> List[str]:
    candidates: List[str] = []
    builtin = _BUILTIN_ALIASES.get(field_name, [])
    alias_values = profile_aliases.get(field_name) if isinstance(profile_aliases, dict) else None

    if isinstance(alias_values, list):
        for label in alias_values:
            if isinstance(label, str) and label.strip():
                candidates.append(label.strip())
    elif isinstance(alias_values, str) and alias_values.strip():
        candidates.append(alias_values.strip())

    for label in builtin:
        if isinstance(label, str) and label.strip():
            candidates.append(label.strip())

    deduped: List[str] = []
    seen: set[str] = set()
    for label in candidates:
        lowered = label.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        deduped.append(label)
    return deduped


def _normalize_date_text(value: str) -> str:
    if not value:
        return ""
    text = re.sub(r"\s+", " ", value.replace("\n", " ")).strip()

    dash_match = _DASH_DATE_RE.search(text)
    if dash_match:
        try:
            parsed = datetime.strptime(dash_match.group(1).upper(), "%d-%b-%Y")
            return parsed.strftime("%d-%b-%Y").upper()
        except ValueError:
            pass

    iso_match = _ISO_DATE_RE.search(text)
    if iso_match:
        return iso_match.group(1)

    long_match = _LONG_DATE_RE.search(text)
    if not long_match:
        return ""
    month_token = long_match.group(1).upper()
    day = int(long_match.group(2))
    year = int(long_match.group(3))
    month_number = _MONTH_MAP.get(month_token)
    if not month_number:
        return ""
    try:
        parsed = datetime(year=year, month=month_number, day=day)
    except ValueError:
        return ""
    return parsed.strftime("%d-%b-%Y").upper()


def _normalize_time_text(value: str) -> str:
    if not value:
        return ""
    text = re.sub(r"\s+", " ", value.replace("\n", " ")).strip()
    match = _TIME_RE.search(text)
    if not match:
        return ""
    try:
        parsed = datetime.strptime(match.group(1).upper(), "%I:%M %p")
    except ValueError:
        return ""
    return parsed.strftime("%I:%M %p")


def _coerce_field_value(field_name: str, value: str, evidence: str) -> str:
    if field_name == "date":
        return _normalize_date_text(value) or _normalize_date_text(evidence)
    if field_name == "time":
        return _normalize_time_text(value) or _normalize_time_text(evidence)
    return value.strip()


def _regex_fallback_extract(
    extracted_text: str,
    requested_fields: List[str],
    profile_hints: dict,
    error_note: str,
) -> FieldExtractionResult:
    confidence_by_match = {
        "pattern": 0.8,
        "alias": 0.6,
        "field_name": 0.4,
        "none": 0.0,
    }
    fields: List[FieldExtraction] = []
    missing_fields: List[str] = []
    matched_by_items: List[str] = []
    profile_patterns: Dict[str, Any] = {}
    profile_aliases: Dict[str, Any] = {}

    if isinstance(profile_hints, dict):
        profile_patterns = profile_hints.get("patterns", {}) or {}
        profile_aliases = profile_hints.get("aliases", {}) or {}

    print_time_date, print_time_value, print_time_evidence = _match_print_time(
        extracted_text,
        profile_patterns,
    )

    def _match_label(label: str, *, allow_loose_line: bool = True) -> tuple[str, str]:
        if not label:
            return "", ""
        escaped_label = re.escape(label)
        label_patterns = [
            re.compile(rf"(?im)^\s*{escaped_label}\s*[:\-]\s*(.+)$"),
            re.compile(
                rf"(?im)(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_])\s*[:\-]\s*(.+)$"
            ),
        ]
        for pattern in label_patterns:
            match = pattern.search(extracted_text)
            if match:
                value = match.group(1).strip()
                evidence = match.group(0).strip()[:200]
                return value, evidence

        if not allow_loose_line:
            return "", ""

        line_match = re.search(
            rf"(?im)^.*(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_]).*$",
            extracted_text,
        )
        if line_match:
            line = line_match.group(0).strip()
            cleaned = re.sub(
                rf"(?im)(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_])\s*[:\-]*\s*",
                "",
                line,
            )
            value = cleaned.strip()
            evidence = line[:200]
            return value, evidence
        return "", ""

    for field_name in requested_fields:
        value = ""
        evidence = ""
        matched_by = "none"

        if print_time_evidence and field_name in {"date", "time"}:
            if field_name == "date":
                value = print_time_date
            else:
                value = print_time_value
            evidence = print_time_evidence
            matched_by = "pattern" if value else "none"
        else:
            pattern_value = (
                profile_patterns.get(field_name)
                if isinstance(profile_patterns, dict)
                else None
            )
            if isinstance(pattern_value, str) and pattern_value:
                try:
                    pattern_match = re.search(pattern_value, extracted_text)
                except re.error:
                    pattern_match = None
                if pattern_match:
                    raw_value = pattern_match.group(1).strip()
                    evidence = pattern_match.group(0).strip()[:200]
                    value = _coerce_field_value(field_name, raw_value, evidence)
                    matched_by = "pattern" if value else "none"

            if not value:
                for alias in _candidate_labels_for_field(field_name, profile_aliases):
                    raw_value, candidate_evidence = _match_label(alias)
                    candidate_value = _coerce_field_value(field_name, raw_value, candidate_evidence)
                    if candidate_value:
                        value = candidate_value
                        evidence = candidate_evidence
                        matched_by = "alias"
                        break

            if not value:
                raw_value, evidence = _match_label(
                    field_name,
                    allow_loose_line=field_name not in {"date", "time"},
                )
                value = _coerce_field_value(field_name, raw_value, evidence)
                if value:
                    matched_by = "field_name"

        if not value:
            missing_fields.append(field_name)
            matched_by = "none"

        confidence = confidence_by_match[matched_by]
        matched_by_items.append(f"{field_name}={matched_by}")

        fields.append(
            FieldExtraction(
                field_name=field_name,
                value=value,
                confidence=confidence,
                evidence=evidence,
            )
        )

    extracted_fields = [field for field in fields if field.value]
    overall_confidence = (
        sum(field.confidence for field in extracted_fields) / len(extracted_fields)
        if extracted_fields
        else 0.0
    )
    matched_by_note = f"matched_by: {', '.join(matched_by_items)}"
    notes = f"{error_note}; regex fallback used; {matched_by_note}"
    if missing_fields:
        notes = f"{notes}; missing fields: {', '.join(missing_fields)}"

    return FieldExtractionResult(
        fields=fields,
        overall_confidence=overall_confidence,
        notes=notes,
    )


def extract_fields_llm(
    extracted_text: str,
    requested_fields: List[str],
    profile_hints: dict,
) -> FieldExtractionResult:
    logger = logging.getLogger(__name__)
    _input = ExtractFieldsInput(
        extracted_text=extracted_text,
        requested_fields=requested_fields,
        profile_hints=profile_hints,
    )
    provider, model, api_key = _get_openai_config()

    if provider == "openai" and api_key:
        prompt = _build_prompt(
            _input.extracted_text,
            _input.requested_fields,
            _input.profile_hints,
        )
        try:
            response_text = _call_openai_with_retry(prompt, model, api_key)
            try:
                return _prefer_print_time_fields(
                    _parse_llm_response(response_text, _input.requested_fields),
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                )
            except Exception:
                fix_prompt = _build_fix_prompt(
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                    response_text,
                )
                response_text = _call_openai_with_retry(fix_prompt, model, api_key)
                return _prefer_print_time_fields(
                    _parse_llm_response(response_text, _input.requested_fields),
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                )
        except Exception as exc:
            if _is_rate_limit_error(exc):
                logger.warning(
                    "openai_rate_limited",
                    extra={"error": exc.__class__.__name__},
                )
                note = "openai rate limited (429)"
            else:
                logger.warning(
                    "openai_failed",
                    extra={"error": exc.__class__.__name__},
                )
                note = f"openai error: {exc.__class__.__name__}"
            return _regex_fallback_extract(
                _input.extracted_text,
                _input.requested_fields,
                _input.profile_hints,
                note,
            )

    if provider == "ollama":
        ollama_base_url, ollama_model = _get_ollama_config()
        prompt = _build_prompt(
            _input.extracted_text,
            _input.requested_fields,
            _input.profile_hints,
        )
        try:
            response_text = _call_ollama_with_retry(prompt, ollama_model, ollama_base_url)
            try:
                return _prefer_print_time_fields(
                    _parse_llm_response(response_text, _input.requested_fields),
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                )
            except Exception:
                fix_prompt = _build_fix_prompt(
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                    response_text,
                )
                response_text = _call_ollama_with_retry(
                    fix_prompt,
                    ollama_model,
                    ollama_base_url,
                )
                return _prefer_print_time_fields(
                    _parse_llm_response(response_text, _input.requested_fields),
                    _input.extracted_text,
                    _input.requested_fields,
                    _input.profile_hints,
                )
        except Exception as exc:
            logger.warning(
                "ollama_failed",
                extra={"error": exc.__class__.__name__},
            )
            return _regex_fallback_extract(
                _input.extracted_text,
                _input.requested_fields,
                _input.profile_hints,
                f"ollama error: {exc.__class__.__name__}",
            )

    note = "llm disabled"
    if provider == "openai" and not api_key:
        note = "openai key missing"
    return _regex_fallback_extract(
        _input.extracted_text,
        _input.requested_fields,
        _input.profile_hints,
        note,
    )
