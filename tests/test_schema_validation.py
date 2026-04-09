import unittest

from pydantic import ValidationError

from src.schemas import FieldExtractionResult


class TestSchemaValidation(unittest.TestCase):
    def test_field_extraction_result_requires_fields(self) -> None:
        with self.assertRaises(ValidationError):
            FieldExtractionResult(fields="bad", overall_confidence=0.5)


if __name__ == "__main__":
    unittest.main()
