from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List
from uuid import uuid4

from .config import get_env
from .profiles import load_profile
from .schemas import (
    AppendRowsInput,
    ExtractedText,
    FieldExtractionResult,
    FileType,
    KvRow,
    PipelineOutput,
    PipelineRequest,
    PlanStep,
    UploadResult,
    ValidationResult,
)
from .time_utils import utc_now_iso
from .tools.ingest import detect_file_type
from .tools.llm_extract import extract_fields_llm
from .tools.normalize_validate import normalize_fields, validate_fields
from .tools.ocr import extract_text_ocr_image
from .tools.pdf_text import extract_text_ocr_pdf, extract_text_pdf_textfirst
from .uploader.google_sheets import (
    append_rows_google_sheets,
    ensure_sheet_exists_google_sheets,
)
from .uploader.onedrive_excel import (
    append_rows_onedrive_excel,
    ensure_sheet_exists_onedrive_excel,
)


def _build_plan() -> List[PlanStep]:
    return [
        PlanStep(step="detect_file_type", reasoning="route extraction based on file type"),
        PlanStep(step="extract_text", reasoning="text-first for PDF, OCR fallback"),
        PlanStep(step="extract_fields", reasoning="LLM extraction for user-requested fields"),
        PlanStep(step="normalize_validate", reasoning="apply profile hints and confidence checks"),
        PlanStep(step="build_rows", reasoning="emit extracted rows for destination formatting"),
        PlanStep(step="upload", reasoning="append rows to destination sheet"),
    ]


TEXT_LENGTH_THRESHOLD = 200


def _extract_text_with_fallback(
    path: str,
    file_type: FileType,
    min_length: int = TEXT_LENGTH_THRESHOLD,
) -> ExtractedText:
    if file_type == FileType.PDF:
        primary = extract_text_pdf_textfirst(path)
        if primary.text_length < min_length:
            fallback = extract_text_ocr_pdf(path)
            fallback.notes = (
                f"text-first length {primary.text_length} below {min_length}; "
                f"used OCR. {fallback.notes}"
            ).strip()
            return fallback
        return primary
    if file_type == FileType.IMAGE:
        return extract_text_ocr_image(path)
    return extract_text_ocr_pdf(path)


def _save_debug_artifacts(document_id: str, extracted_text: ExtractedText) -> str:
    artifacts_dir = Path("artifacts") / document_id
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    artifacts_path = artifacts_dir / "extracted_text.txt"
    artifacts_path.write_text(extracted_text.text, encoding="utf-8")
    return str(artifacts_dir)


def _write_trace(
    path: str,
    run_id: str,
    document_id: str,
    plan: List[PlanStep],
    extraction_result: FieldExtractionResult,
    normalized_result,
    validation_result: ValidationResult,
    upload_result: UploadResult | None,
    debug_artifacts: bool,
) -> None:
    trace_payload = {
        "run_id": run_id,
        "document_id": document_id,
        "plan": [step.model_dump() if hasattr(step, "model_dump") else step.dict() for step in plan],
        "extraction_result": {
            "fields": [
                {
                    "field_name": field.field_name,
                    "value": field.value,
                    "confidence": field.confidence,
                    "evidence": field.evidence if debug_artifacts else "",
                }
                for field in extraction_result.fields
            ],
            "overall_confidence": extraction_result.overall_confidence,
            "notes": extraction_result.notes,
        },
        "normalized_result": {
            "fields": [
                {"field_name": field.field_name, "value": field.value}
                for field in normalized_result.fields
            ],
            "notes": normalized_result.notes,
        },
        "validation_result": {
            "needs_review": validation_result.needs_review,
            "issues": [
                {"field_name": issue.field_name, "issue": issue.issue, "severity": issue.severity}
                for issue in validation_result.issues
            ],
            "notes": validation_result.notes,
        },
        "upload_result": upload_result.model_dump() if hasattr(upload_result, "model_dump") else (upload_result.dict() if upload_result else None),
    }
    Path(path).write_text(json.dumps(trace_payload, indent=2), encoding="utf-8")


def run_pipeline(request: PipelineRequest) -> PipelineOutput:
    logger = logging.getLogger(__name__)
    run_id = get_env("RUN_ID", "") or str(uuid4())
    plan = _build_plan()
    profile_hints = load_profile(request.profile)
    aliases = profile_hints.get("aliases", {}) if isinstance(profile_hints, dict) else {}
    patterns = profile_hints.get("patterns", {}) if isinstance(profile_hints, dict) else {}
    alias_keys = sorted(aliases.keys()) if isinstance(aliases, dict) else []
    pattern_keys = sorted(patterns.keys()) if isinstance(patterns, dict) else []
    logger.debug(
        "profile_loaded",
        extra={
            "profile": request.profile,
            "profile_empty": not bool(profile_hints),
            "profile_keys": sorted(profile_hints.keys()) if isinstance(profile_hints, dict) else [],
            "alias_keys": alias_keys,
            "pattern_keys": pattern_keys,
            "alias_count": len(alias_keys),
            "pattern_count": len(pattern_keys),
        },
    )
    requested_fields = request.fields or profile_hints.get("default_fields", [])
    document_id = str(uuid4())

    detect_output = detect_file_type(request.input_path)
    extraction_input_path = (request.extraction_input_path or "").strip() or request.input_path
    extraction_file_type = detect_output
    if extraction_input_path != request.input_path:
        extraction_file_type = detect_file_type(extraction_input_path)
    raw_extracted_text = _extract_text_with_fallback(
        extraction_input_path,
        extraction_file_type.file_type,
        TEXT_LENGTH_THRESHOLD,
    )
    if request.debug_artifacts:
        artifacts_dir = _save_debug_artifacts(document_id, raw_extracted_text)
        raw_extracted_text.notes = (
            f"{raw_extracted_text.notes} artifacts={artifacts_dir}"
        ).strip()

    logger.debug(
        "profile_for_extraction",
        extra={
            "profile": request.profile,
            "profile_empty": not bool(profile_hints),
            "alias_count": len(alias_keys),
            "pattern_count": len(pattern_keys),
        },
    )
    extraction_result: FieldExtractionResult = extract_fields_llm(
        extracted_text=raw_extracted_text.text,
        requested_fields=requested_fields,
        profile_hints=profile_hints,
    )

    normalized_result = normalize_fields(extraction_result, profile_hints)
    validation_result = validate_fields(
        extraction_result,
        normalized_result,
        request.min_confidence,
        profile_hints,
    )
    needs_review = validation_result.needs_review

    fallback_note = ""
    if extraction_result.notes and "regex fallback used" in extraction_result.notes:
        fallback_note = extraction_result.notes
        combined_notes = validation_result.notes
        if fallback_note not in combined_notes:
            combined_notes = f"{combined_notes}; {fallback_note}".strip("; ")
        validation_result = ValidationResult(
            needs_review=validation_result.needs_review,
            issues=validation_result.issues,
            notes=combined_notes,
        )
        needs_review = validation_result.needs_review

    normalized_map: Dict[str, str] = {
        field.field_name: field.value for field in normalized_result.fields
    }

    created_at = utc_now_iso()
    source_file_value = request.source_file_override or request.input_path
    rows: List[KvRow] = []
    for field in extraction_result.fields:
        rows.append(
            KvRow(
                document_id=document_id,
                source_file=source_file_value,
                page_number=request.page_number,
                file_type=detect_output.file_type.value,
                field_name=field.field_name,
                field_value=normalized_map.get(field.field_name, field.value),
                confidence=field.confidence,
                evidence=field.evidence,
                overall_confidence=extraction_result.overall_confidence,
                needs_review=needs_review,
                notes=validation_result.notes,
                created_at=created_at,
            )
        )

    upload_result = None
    if request.dry_run:
        dry_row_count = len(rows)
        if request.dest == "google_sheets" and request.output_format == "wide":
            dry_row_count = 1 if requested_fields else 0
        upload_result = UploadResult(
            success=True,
            row_count=dry_row_count,
            message="dry-run: no upload performed",
        )
    else:
        if request.dest == "google_sheets":
            spreadsheet_id = (request.spreadsheet_id or "").strip() or get_env(
                "GSHEETS_SPREADSHEET_ID",
                "",
            )
            ensure_sheet_exists_google_sheets(spreadsheet_id, request.sheet)
            payload = [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
            upload_result = append_rows_google_sheets(
                AppendRowsInput(
                    destination_id=spreadsheet_id,
                    sheet_name=request.sheet,
                    rows=payload,
                    requested_fields=requested_fields,
                    output_format=request.output_format or "wide",
                    column_map=request.column_map or {},
                    include_metadata=request.include_metadata,
                    include_page_context=request.include_page_context,
                )
            )
        elif request.dest == "onedrive_excel":
            file_id = get_env("EXCEL_FILE_ID", "MISSING_FILE_ID")
            ensure_sheet_exists_onedrive_excel(file_id, request.sheet)
            payload = [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
            upload_result = append_rows_onedrive_excel(file_id, request.sheet, payload)
        else:
            upload_result = UploadResult(
                success=False,
                row_count=0,
                message=f"unsupported destination: {request.dest}",
            )

    field_confidences = {
        field.field_name: field.confidence for field in extraction_result.fields
    }
    logger.info(
        "pipeline_complete",
        extra={
            "run_id": run_id,
            "document_id": document_id,
            "route": raw_extracted_text.method,
            "file_type": detect_output.file_type.value,
            "requested_fields": requested_fields,
            "field_confidences": field_confidences,
            "needs_review": needs_review,
            "notes": validation_result.notes,
            "extraction_method": raw_extracted_text.method,
            "extracted_text_length": raw_extracted_text.text_length,
        },
    )

    trace_file = get_env("TRACE_FILE", "")
    if trace_file:
        _write_trace(
            trace_file,
            run_id,
            document_id,
            plan,
            extraction_result,
            normalized_result,
            validation_result,
            upload_result,
            request.debug_artifacts,
        )

    output_extracted_text = raw_extracted_text
    if not request.debug_artifacts:
        output_extracted_text = ExtractedText(
            text="",
            method=raw_extracted_text.method,
            confidence=raw_extracted_text.confidence,
            notes=raw_extracted_text.notes,
            text_length=raw_extracted_text.text_length,
        )

    return PipelineOutput(
        document_id=document_id,
        source_file=request.input_path,
        file_type=detect_output.file_type.value,
        requested_fields=requested_fields,
        mode=request.mode,
        plan=plan,
        extracted_text=output_extracted_text,
        extraction_result=extraction_result,
        normalized_result=normalized_result,
        validation_result=validation_result,
        rows=rows,
        upload_result=upload_result,
        needs_review=needs_review,
        notes=f"run_id={run_id} stub pipeline run",
        created_at=created_at,
    )
