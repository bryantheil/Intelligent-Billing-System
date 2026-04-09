from datetime import datetime
from typing import Any, Dict, List

from ..schemas import (
    FieldExtractionResult,
    NormalizeFieldsInput,
    NormalizedField,
    NormalizedResult,
    ValidateFieldsInput,
    ValidationIssue,
    ValidationResult,
)


def normalize_fields(
    fields_result: FieldExtractionResult,
    profile_hints: Dict,
) -> NormalizedResult:
    _input = NormalizeFieldsInput(fields_result=fields_result, profile_hints=profile_hints)
    normalization_rules = (
        _input.profile_hints.get("normalization", {}) if _input.profile_hints else {}
    )
    normalized: List[NormalizedField] = []

    for field in _input.fields_result.fields:
        raw_value = field.value or ""
        rule = normalization_rules.get(field.field_name)
        value, notes = _apply_normalization_rule(raw_value, rule)
        normalized.append(
            NormalizedField(
                field_name=field.field_name,
                value=value,
                notes=notes,
            )
        )

    return NormalizedResult(fields=normalized, notes="normalized with profile hints")


def validate_fields(
    fields_result: FieldExtractionResult,
    normalized_result: NormalizedResult,
    min_confidence: float = 0.5,
    profile_hints: Dict | None = None,
) -> ValidationResult:
    effective_min_confidence = min_confidence if min_confidence is not None else 0.5
    _input = ValidateFieldsInput(
        fields_result=fields_result,
        normalized_result=normalized_result,
        min_confidence=effective_min_confidence,
        profile_hints=profile_hints or {},
    )
    validation_rules = _input.profile_hints.get("validation", {}) if _input.profile_hints else {}
    issues: List[ValidationIssue] = []
    confidence_map = {field.field_name: field.confidence for field in _input.fields_result.fields}
    has_missing = False
    has_low_confidence = False
    has_validation_failure = False

    for field in _input.normalized_result.fields:
        if not field.value:
            has_missing = True
            issues.append(
                ValidationIssue(
                    field_name=field.field_name,
                    issue="missing value",
                    severity="warning",
                )
            )

        confidence = float(confidence_map.get(field.field_name, 0.0))
        if confidence < _input.min_confidence:
            has_low_confidence = True
            issues.append(
                ValidationIssue(
                    field_name=field.field_name,
                    issue="low confidence",
                    severity="warning",
                )
            )

        rule = validation_rules.get(field.field_name)
        has_rule = field.field_name in validation_rules
        if has_rule and not _apply_builtin_validation_rule(field.field_name, field.value, rule):
            has_validation_failure = True
            issues.append(
                ValidationIssue(
                    field_name=field.field_name,
                    issue="validation failed",
                    severity="warning",
                )
            )

        if rule is not None:
            valid = _apply_validation_rule(field.value, rule)
            if not valid:
                has_validation_failure = True
                issues.append(
                    ValidationIssue(
                        field_name=field.field_name,
                        issue="validation failed",
                        severity="warning",
                    )
                )

    needs_review = has_missing or has_low_confidence or has_validation_failure
    return ValidationResult(
        needs_review=needs_review,
        issues=issues,
        notes="validation complete",
    )


def _apply_normalization_rule(value: str, rule: Any) -> tuple[str, str]:
    if rule is None or rule == "":
        return value, ""
    if callable(rule):
        try:
            return str(rule(value)), "normalized"
        except Exception:
            return value, "normalization failed"
    if isinstance(rule, str):
        if rule == "strip":
            return value.strip(), "normalized"
        if rule == "upper":
            return value.upper(), "normalized"
        if rule == "lower":
            return value.lower(), "normalized"
    if isinstance(rule, dict):
        regex_pattern = rule.get("regex")
        if isinstance(regex_pattern, str) and regex_pattern:
            import re

            match = re.search(regex_pattern, value)
            if match:
                return match.group(1) if match.groups() else match.group(0), "normalized"
        replace = rule.get("replace")
        if isinstance(replace, dict):
            pattern = replace.get("pattern", "")
            repl = replace.get("with", "")
            if pattern:
                import re

                return re.sub(pattern, repl, value), "normalized"
    return value, ""


def _apply_validation_rule(value: str, rule: Any) -> bool:
    if callable(rule):
        try:
            return bool(rule(value))
        except Exception:
            return False
    if isinstance(rule, str):
        if not rule:
            return True
        import re

        try:
            return re.search(rule, value) is not None
        except re.error:
            return False
    if isinstance(rule, dict):
        regex_pattern = rule.get("regex") or rule.get("pattern")
        if isinstance(regex_pattern, str) and regex_pattern:
            import re

            try:
                return re.search(regex_pattern, value) is not None
            except re.error:
                return False
    return True


def _resolve_builtin_rule_kind(field_name: str, rule: Any) -> str:
    if isinstance(rule, dict):
        candidate = rule.get("type") or rule.get("kind") or ""
        if isinstance(candidate, str):
            lowered = candidate.strip().lower()
            if lowered in {"numeric", "number", "int", "integer"}:
                return "numeric"
            if lowered in {"date"}:
                return "date"
            if lowered in {"time"}:
                return "time"
    if isinstance(rule, str):
        lowered = rule.strip().lower()
        if lowered in {"numeric", "number", "int", "integer"}:
            return "numeric"
        if lowered in {"date"}:
            return "date"
        if lowered in {"time"}:
            return "time"
        if lowered:
            return ""
    if field_name in {"inventory_account", "service_order_number"}:
        return "numeric"
    if field_name == "date":
        return "date"
    if field_name == "time":
        return "time"
    return ""


def _apply_builtin_validation_rule(field_name: str, value: str, rule: Any) -> bool:
    if not value:
        return True

    kind = _resolve_builtin_rule_kind(field_name, rule)
    if not kind:
        return True
    if kind == "numeric":
        return value.isdigit()
    if kind == "date":
        date_formats = [
            "%d-%b-%Y",
            "%Y-%m-%d",
            "%m/%d/%Y",
            "%d/%m/%Y",
            "%B %d, %Y",
            "%b %d, %Y",
        ]
        return _parses_any_datetime_format(value, date_formats)
    if kind == "time":
        time_formats = [
            "%I:%M %p",
            "%H:%M",
            "%H:%M:%S",
        ]
        return _parses_any_datetime_format(value, time_formats)
    return True


def _parses_any_datetime_format(value: str, formats: List[str]) -> bool:
    cleaned = " ".join(value.strip().split())
    for fmt in formats:
        try:
            datetime.strptime(cleaned, fmt)
            return True
        except ValueError:
            continue
    return False
