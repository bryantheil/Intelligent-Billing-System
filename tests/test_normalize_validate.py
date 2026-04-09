import unittest

from src.schemas import FieldExtraction, FieldExtractionResult
from src.tools.normalize_validate import normalize_fields, validate_fields


class TestNormalizeValidate(unittest.TestCase):
    def test_default_min_confidence_is_point_five(self) -> None:
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="2024-01-01",
                    confidence=0.5,
                    evidence="Date: 2024-01-01",
                ),
                FieldExtraction(
                    field_name="time",
                    value="08:35 AM",
                    confidence=0.4,
                    evidence="Time: 08:35 AM",
                ),
            ],
            overall_confidence=0.45,
            notes="",
        )
        normalized = normalize_fields(extraction_result, {})
        validation = validate_fields(
            extraction_result,
            normalized,
            profile_hints={},
        )
        issues = {(issue.field_name, issue.issue) for issue in validation.issues}
        self.assertTrue(validation.needs_review)
        self.assertIn(("time", "low confidence"), issues)
        self.assertNotIn(("date", "low confidence"), issues)

    def test_needs_review_on_missing_and_low_confidence(self) -> None:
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
                    value="",
                    confidence=0.4,
                    evidence="",
                ),
            ],
            overall_confidence=0.7,
            notes="",
        )
        normalized = normalize_fields(extraction_result, {})
        validation = validate_fields(
            extraction_result,
            normalized,
            min_confidence=0.6,
            profile_hints={"validation": {"date": r"^\d{4}-\d{2}-\d{2}$"}},
        )

        issues = {(issue.field_name, issue.issue) for issue in validation.issues}
        self.assertTrue(validation.needs_review)
        self.assertIn(("time", "missing value"), issues)
        self.assertIn(("time", "low confidence"), issues)
        self.assertNotIn(("date", "validation failed"), issues)

    def test_validation_rule_failure_sets_needs_review(self) -> None:
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="date",
                    value="bad-date",
                    confidence=0.9,
                    evidence="Date: bad-date",
                ),
            ],
            overall_confidence=0.9,
            notes="",
        )
        normalized = normalize_fields(extraction_result, {})
        validation = validate_fields(
            extraction_result,
            normalized,
            min_confidence=0.6,
            profile_hints={"validation": {"date": r"^\d{4}-\d{2}-\d{2}$"}},
        )

        issues = {(issue.field_name, issue.issue) for issue in validation.issues}
        self.assertTrue(validation.needs_review)
        self.assertIn(("date", "validation failed"), issues)

    def test_builtin_profile_validators_numeric_date_time(self) -> None:
        extraction_result = FieldExtractionResult(
            fields=[
                FieldExtraction(
                    field_name="inventory_account",
                    value="A2155",
                    confidence=0.9,
                    evidence="Inventory Account: A2155",
                ),
                FieldExtraction(
                    field_name="service_order_number",
                    value="112048799",
                    confidence=0.9,
                    evidence="Service Order #: 112048799",
                ),
                FieldExtraction(
                    field_name="date",
                    value="not-a-date",
                    confidence=0.9,
                    evidence="Date: not-a-date",
                ),
                FieldExtraction(
                    field_name="time",
                    value="08:35 XM",
                    confidence=0.9,
                    evidence="Time: 08:35 XM",
                ),
            ],
            overall_confidence=0.9,
            notes="",
        )
        normalized = normalize_fields(extraction_result, {})
        validation = validate_fields(
            extraction_result,
            normalized,
            profile_hints={
                "validation": {
                    "inventory_account": "",
                    "service_order_number": "",
                    "date": "",
                    "time": "",
                }
            },
        )

        issues = {(issue.field_name, issue.issue) for issue in validation.issues}
        self.assertTrue(validation.needs_review)
        self.assertIn(("inventory_account", "validation failed"), issues)
        self.assertNotIn(("service_order_number", "validation failed"), issues)
        self.assertIn(("date", "validation failed"), issues)
        self.assertIn(("time", "validation failed"), issues)


if __name__ == "__main__":
    unittest.main()
