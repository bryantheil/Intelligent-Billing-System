import os
import unittest
from pathlib import Path
from unittest.mock import patch

from src.profiles import load_profile
from src.tools.normalize_validate import normalize_fields, validate_fields
from src.tools.llm_extract import extract_fields_llm


class TestUpsProfileRegex(unittest.TestCase):
    def test_ups_regex_fallback_extracts_expected_values(self) -> None:
        fixture_path = Path(__file__).resolve().parent / "fixtures" / "ups_ocr.txt"
        extracted_text = fixture_path.read_text(encoding="utf-8")
        profile_hints = load_profile("ups")

        requested_fields = [
            "inventory_account",
            "service_order_number",
            "date",
            "time",
        ]

        with patch.dict(os.environ, {"LLM_PROVIDER": "regex"}, clear=False):
            result = extract_fields_llm(extracted_text, requested_fields, profile_hints)

        field_map = {field.field_name: field.value for field in result.fields}
        confidence_map = {field.field_name: field.confidence for field in result.fields}
        self.assertEqual(field_map.get("inventory_account"), "92155")
        self.assertEqual(field_map.get("service_order_number"), "112048799")
        self.assertEqual(field_map.get("date"), "17-NOV-2025")
        self.assertEqual(field_map.get("time"), "08:35 AM")
        self.assertGreaterEqual(confidence_map.get("inventory_account", 0.0), 0.6)
        self.assertGreaterEqual(confidence_map.get("service_order_number", 0.0), 0.6)
        self.assertGreaterEqual(confidence_map.get("date", 0.0), 0.6)
        self.assertGreaterEqual(confidence_map.get("time", 0.0), 0.6)
        self.assertGreaterEqual(result.overall_confidence, 0.6)
        self.assertIn("matched_by:", result.notes)
        self.assertIn("inventory_account=pattern", result.notes)
        self.assertIn("service_order_number=pattern", result.notes)
        self.assertIn("date=pattern", result.notes)
        self.assertIn("time=pattern", result.notes)

        normalized = normalize_fields(result, profile_hints)
        validation = validate_fields(result, normalized, profile_hints=profile_hints)
        self.assertFalse(validation.needs_review)

    def test_ups_regex_fallback_prefers_print_time_fixture(self) -> None:
        fixture_path = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "ups_print_time_with_delivery_ocr.txt"
        )
        extracted_text = fixture_path.read_text(encoding="utf-8")
        profile_hints = load_profile("ups")

        with patch.dict(os.environ, {"LLM_PROVIDER": "regex"}, clear=False):
            result = extract_fields_llm(extracted_text, ["date", "time"], profile_hints)

        field_map = {field.field_name: field for field in result.fields}
        self.assertEqual(field_map["date"].value, "31-MAR-2026")
        self.assertEqual(field_map["time"].value, "02:28 PM")
        self.assertEqual(
            field_map["date"].evidence,
            "Print Time: 31-MAR-2026 02:28 PM",
        )
        self.assertEqual(
            field_map["time"].evidence,
            "Print Time: 31-MAR-2026 02:28 PM",
        )
        self.assertIn("date=pattern", result.notes)
        self.assertIn("time=pattern", result.notes)


if __name__ == "__main__":
    unittest.main()
