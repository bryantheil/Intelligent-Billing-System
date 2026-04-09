import unittest
from unittest.mock import patch

from src.pipeline import run_pipeline
from src.schemas import (
    DetectFileTypeOutput,
    ExtractedText,
    FieldExtraction,
    FieldExtractionResult,
    FileType,
    NormalizedField,
    NormalizedResult,
    PipelineRequest,
    UploadResult,
    ValidationIssue,
    ValidationResult,
)


class TestPipelineRows(unittest.TestCase):
    @patch("src.pipeline.validate_fields")
    @patch("src.pipeline.normalize_fields")
    @patch("src.pipeline.extract_fields_llm")
    @patch("src.pipeline._extract_text_with_fallback")
    @patch("src.pipeline.detect_file_type")
    def test_kv_row_schema_and_needs_review(
        self,
        mock_detect,
        mock_extract_text,
        mock_extract_fields,
        mock_normalize,
        mock_validate,
    ) -> None:
        mock_detect.return_value = DetectFileTypeOutput(file_type=FileType.PDF)
        mock_extract_text.return_value = ExtractedText(
            text="doc text",
            method="pdf_text_first",
            confidence=0.9,
            notes="",
            text_length=8,
        )
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.9,
                    evidence="Date: 2024-01-01",
                ),
                FieldExtraction(
                    field_name="time",
                    value="08:35 AM",
                    confidence=0.4,
                    evidence="Time: 08:35 AM",
                ),
            ],
            overall_confidence=0.7,
            notes="",
        )
        mock_extract_fields.return_value = extraction_result
        mock_normalize.return_value = NormalizedResult(
            fields=[
                NormalizedField(field_name="date", value="2024-01-01"),
                NormalizedField(field_name="time", value="08:35 AM"),
            ],
            notes="",
        )
        mock_validate.return_value = ValidationResult(
            needs_review=True,
            issues=[
                ValidationIssue(field_name="time", issue="low confidence", severity="warning"),
            ],
            notes="validation complete",
        )

        request = PipelineRequest(
            input_path="/tmp/sample.pdf",
            fields=["date", "time"],
            dest="google_sheets",
            sheet="Sheet1",
            profile=None,
            mode="kv",
            dry_run=True,
            debug_artifacts=False,
            min_confidence=0.6,
        )

        result = run_pipeline(request)
        self.assertTrue(result.needs_review)
        self.assertEqual(len(result.rows), 2)
        expected_keys = {
            "document_id",
            "source_file",
            "page_number",
            "file_type",
            "field_name",
            "field_value",
            "confidence",
            "evidence",
            "overall_confidence",
            "needs_review",
            "notes",
            "created_at",
        }
        row_dict = result.rows[0].model_dump() if hasattr(result.rows[0], "model_dump") else result.rows[0].dict()
        self.assertEqual(set(row_dict.keys()), expected_keys)

    @patch("src.pipeline.validate_fields")
    @patch("src.pipeline.normalize_fields")
    @patch("src.pipeline.extract_fields_llm")
    @patch("src.pipeline._extract_text_with_fallback")
    @patch("src.pipeline.detect_file_type")
    def test_pipeline_uses_extraction_input_path_when_provided(
        self,
        mock_detect,
        mock_extract_text,
        mock_extract_fields,
        mock_normalize,
        mock_validate,
    ) -> None:
        mock_detect.side_effect = [
            DetectFileTypeOutput(file_type=FileType.PDF),
            DetectFileTypeOutput(file_type=FileType.PDF),
        ]
        mock_extract_text.return_value = ExtractedText(
            text="doc text",
            method="pdf_text_first",
            confidence=0.9,
            notes="",
            text_length=8,
        )
        mock_extract_fields.return_value = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.9,
                    evidence="Date: 2024-01-01",
                ),
            ],
            overall_confidence=0.9,
            notes="ok",
        )
        mock_normalize.return_value = NormalizedResult(
            fields=[NormalizedField(field_name="date", value="2024-01-01")],
            notes="",
        )
        mock_validate.return_value = ValidationResult(
            needs_review=False,
            issues=[],
            notes="validation complete",
        )

        request = PipelineRequest(
            input_path="/tmp/sample__page-001.pdf",
            extraction_input_path="/tmp/sample.pdf",
            fields=["date"],
            dest="google_sheets",
            sheet="Sheet1",
            profile=None,
            mode="kv",
            dry_run=True,
            debug_artifacts=False,
            min_confidence=0.6,
        )

        result = run_pipeline(request)
        self.assertFalse(result.needs_review)
        mock_extract_text.assert_called_once_with(
            "/tmp/sample.pdf",
            FileType.PDF,
            200,
        )

    @patch("src.pipeline.validate_fields")
    @patch("src.pipeline.normalize_fields")
    @patch("src.pipeline.extract_fields_llm")
    @patch("src.pipeline._extract_text_with_fallback")
    @patch("src.pipeline.detect_file_type")
    def test_regex_fallback_does_not_force_needs_review_when_validation_passes(
        self,
        mock_detect,
        mock_extract_text,
        mock_extract_fields,
        mock_normalize,
        mock_validate,
    ) -> None:
        mock_detect.return_value = DetectFileTypeOutput(file_type=FileType.PDF)
        mock_extract_text.return_value = ExtractedText(
            text="doc text",
            method="pdf_text_first",
            confidence=0.9,
            notes="",
            text_length=8,
        )
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.8,
                    evidence="Date: 2024-01-01",
                ),
                FieldExtraction(
                    field_name="time",
                    value="08:35 AM",
                    confidence=0.8,
                    evidence="Time: 08:35 AM",
                ),
            ],
            overall_confidence=0.8,
            notes="llm disabled; regex fallback used; matched_by: date=pattern, time=pattern",
        )
        mock_extract_fields.return_value = extraction_result
        mock_normalize.return_value = NormalizedResult(
            fields=[
                NormalizedField(field_name="date", value="2024-01-01"),
                NormalizedField(field_name="time", value="08:35 AM"),
            ],
            notes="",
        )
        mock_validate.return_value = ValidationResult(
            needs_review=False,
            issues=[],
            notes="validation complete",
        )

        request = PipelineRequest(
            input_path="/tmp/sample.pdf",
            fields=["date", "time"],
            dest="google_sheets",
            sheet="Sheet1",
            profile=None,
            mode="kv",
            dry_run=True,
            debug_artifacts=False,
            min_confidence=0.5,
        )

        result = run_pipeline(request)
        self.assertFalse(result.needs_review)
        self.assertIn("regex fallback used", result.validation_result.notes)

    @patch("src.pipeline.append_rows_google_sheets")
    @patch("src.pipeline.ensure_sheet_exists_google_sheets")
    @patch("src.pipeline.validate_fields")
    @patch("src.pipeline.normalize_fields")
    @patch("src.pipeline.extract_fields_llm")
    @patch("src.pipeline._extract_text_with_fallback")
    @patch("src.pipeline.detect_file_type")
    def test_google_sheets_upload_defaults_to_wide_format(
        self,
        mock_detect,
        mock_extract_text,
        mock_extract_fields,
        mock_normalize,
        mock_validate,
        mock_ensure_sheet,
        mock_append,
    ) -> None:
        mock_detect.return_value = DetectFileTypeOutput(file_type=FileType.PDF)
        mock_extract_text.return_value = ExtractedText(
            text="doc text",
            method="pdf_text_first",
            confidence=0.9,
            notes="",
            text_length=8,
        )
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.9,
                    evidence="Date: 2024-01-01",
                ),
                FieldExtraction(
                    field_name="time",
                    value="08:35 AM",
                    confidence=0.8,
                    evidence="Time: 08:35 AM",
                ),
            ],
            overall_confidence=0.85,
            notes="ok",
        )
        mock_extract_fields.return_value = extraction_result
        mock_normalize.return_value = NormalizedResult(
            fields=[
                NormalizedField(field_name="date", value="2024-01-01"),
                NormalizedField(field_name="time", value="08:35 AM"),
            ],
            notes="",
        )
        mock_validate.return_value = ValidationResult(
            needs_review=False,
            issues=[],
            notes="validation complete",
        )
        mock_append.return_value = UploadResult(
            success=True,
            row_count=1,
            message="appended rows to Google Sheets",
        )

        request = PipelineRequest(
            input_path="/tmp/sample.pdf",
            fields=["date", "time"],
            dest="google_sheets",
            sheet="Sheet1",
            profile=None,
            mode="kv",
            dry_run=False,
            debug_artifacts=False,
            min_confidence=0.6,
        )

        run_pipeline(request)
        mock_ensure_sheet.assert_called_once()
        mock_append.assert_called_once()
        append_input = mock_append.call_args.args[0]
        self.assertEqual(append_input.output_format, "wide")
        self.assertEqual(append_input.requested_fields, ["date", "time"])

    @patch("src.pipeline.append_rows_google_sheets")
    @patch("src.pipeline.ensure_sheet_exists_google_sheets")
    @patch("src.pipeline.validate_fields")
    @patch("src.pipeline.normalize_fields")
    @patch("src.pipeline.extract_fields_llm")
    @patch("src.pipeline._extract_text_with_fallback")
    @patch("src.pipeline.detect_file_type")
    def test_google_sheets_upload_keeps_long_format_when_requested(
        self,
        mock_detect,
        mock_extract_text,
        mock_extract_fields,
        mock_normalize,
        mock_validate,
        mock_ensure_sheet,
        mock_append,
    ) -> None:
        mock_detect.return_value = DetectFileTypeOutput(file_type=FileType.PDF)
        mock_extract_text.return_value = ExtractedText(
            text="doc text",
            method="pdf_text_first",
            confidence=0.9,
            notes="",
            text_length=8,
        )
        mock_extract_fields.return_value = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.9,
                    evidence="Date: 2024-01-01",
                )
            ],
            overall_confidence=0.9,
            notes="ok",
        )
        mock_normalize.return_value = NormalizedResult(
            fields=[NormalizedField(field_name="date", value="2024-01-01")],
            notes="",
        )
        mock_validate.return_value = ValidationResult(
            needs_review=False,
            issues=[],
            notes="validation complete",
        )
        mock_append.return_value = UploadResult(
            success=True,
            row_count=1,
            message="appended rows to Google Sheets",
        )

        request = PipelineRequest(
            input_path="/tmp/sample.pdf",
            fields=["date"],
            dest="google_sheets",
            sheet="Sheet1",
            profile=None,
            mode="kv",
            output_format="long",
            dry_run=False,
            debug_artifacts=False,
            min_confidence=0.6,
        )

        run_pipeline(request)
        mock_ensure_sheet.assert_called_once()
        mock_append.assert_called_once()
        append_input = mock_append.call_args.args[0]
        self.assertEqual(append_input.output_format, "long")


if __name__ == "__main__":
    unittest.main()
