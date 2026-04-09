from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from .time_utils import utc_now_iso


class FileType(str, Enum):
    PDF = "pdf"
    IMAGE = "image"
    UNKNOWN = "unknown"


class DetectFileTypeInput(BaseModel):
    path: str


class DetectFileTypeOutput(BaseModel):
    file_type: FileType


class ExtractTextInput(BaseModel):
    path: str


class ExtractedText(BaseModel):
    text: str
    method: str
    confidence: float = 0.0
    notes: str = ""
    text_length: int = 0


class ExtractFieldsInput(BaseModel):
    extracted_text: str
    requested_fields: List[str]
    profile_hints: Dict[str, Any] = Field(default_factory=dict)


class FieldExtraction(BaseModel):
    field_name: str
    value: str
    confidence: float
    evidence: str


class FieldExtractionResult(BaseModel):
    fields: List[FieldExtraction]
    overall_confidence: float
    notes: str = ""


class NormalizeFieldsInput(BaseModel):
    fields_result: FieldExtractionResult
    profile_hints: Dict[str, Any] = Field(default_factory=dict)


class NormalizedField(BaseModel):
    field_name: str
    value: str
    notes: str = ""


class NormalizedResult(BaseModel):
    fields: List[NormalizedField]
    notes: str = ""


class ValidateFieldsInput(BaseModel):
    fields_result: FieldExtractionResult
    normalized_result: NormalizedResult
    min_confidence: float
    profile_hints: Dict[str, Any] = Field(default_factory=dict)


class ValidationIssue(BaseModel):
    field_name: str
    issue: str
    severity: str = "warning"


class ValidationResult(BaseModel):
    needs_review: bool
    issues: List[ValidationIssue] = Field(default_factory=list)
    notes: str = ""


class AppendRowsInput(BaseModel):
    destination_id: str
    sheet_name: str
    rows: List[Dict[str, Any]]
    requested_fields: List[str] = Field(default_factory=list)
    output_format: str = "long"
    column_map: Dict[str, str] = Field(default_factory=dict)
    include_metadata: bool = False
    include_page_context: bool = False


class UploadResult(BaseModel):
    success: bool
    row_count: int
    message: str


class PlanStep(BaseModel):
    step: str
    reasoning: str


class PipelineRequest(BaseModel):
    input_path: str
    extraction_input_path: Optional[str] = None
    fields: List[str]
    dest: str
    sheet: str
    spreadsheet_id: Optional[str] = None
    profile: Optional[str] = None
    mode: str = "kv"
    output_format: str = "wide"
    column_map: Dict[str, str] = Field(default_factory=dict)
    include_metadata: bool = False
    include_page_context: bool = False
    source_file_override: Optional[str] = None
    page_number: Optional[int] = None
    dry_run: bool = False
    debug_artifacts: bool = False
    min_confidence: float = 0.6


class KvRow(BaseModel):
    document_id: str
    source_file: str
    page_number: Optional[int] = None
    file_type: str
    field_name: str
    field_value: str
    confidence: float
    evidence: str
    overall_confidence: float
    needs_review: bool
    notes: str
    created_at: str


class PipelineOutput(BaseModel):
    document_id: str
    source_file: str
    file_type: str
    requested_fields: List[str]
    mode: str
    plan: List[PlanStep]
    extracted_text: ExtractedText
    extraction_result: FieldExtractionResult
    normalized_result: NormalizedResult
    validation_result: ValidationResult
    rows: List[KvRow]
    upload_result: Optional[UploadResult] = None
    needs_review: bool
    notes: str
    created_at: str = Field(default_factory=utc_now_iso)


def model_to_dict(model: BaseModel) -> Dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()
