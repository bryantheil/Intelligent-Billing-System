import unittest
from unittest.mock import patch

from src.pipeline import _extract_text_with_fallback
from src.schemas import ExtractedText, FileType


class TestRouting(unittest.TestCase):
    @patch("src.pipeline.extract_text_ocr_pdf")
    @patch("src.pipeline.extract_text_pdf_textfirst")
    def test_pdf_fallback_to_ocr(self, mock_textfirst, mock_ocr) -> None:
        mock_textfirst.return_value = ExtractedText(
            text="short",
            method="pdf_text_first",
            confidence=0.0,
            notes="",
            text_length=5,
        )
        mock_ocr.return_value = ExtractedText(
            text="ocr text",
            method="pdf_ocr",
            confidence=0.0,
            notes="",
            text_length=8,
        )

        result = _extract_text_with_fallback("/tmp/sample.pdf", FileType.PDF, min_length=10)
        self.assertEqual(result.method, "pdf_ocr")
        mock_ocr.assert_called_once()

    @patch("src.pipeline.extract_text_ocr_pdf")
    @patch("src.pipeline.extract_text_pdf_textfirst")
    def test_pdf_text_first_used(self, mock_textfirst, mock_ocr) -> None:
        mock_textfirst.return_value = ExtractedText(
            text="long enough",
            method="pdf_text_first",
            confidence=0.0,
            notes="",
            text_length=20,
        )

        result = _extract_text_with_fallback("/tmp/sample.pdf", FileType.PDF, min_length=10)
        self.assertEqual(result.method, "pdf_text_first")
        mock_ocr.assert_not_called()

    @patch("src.pipeline.extract_text_ocr_image")
    def test_image_uses_ocr(self, mock_ocr) -> None:
        mock_ocr.return_value = ExtractedText(
            text="image text",
            method="image_ocr",
            confidence=0.0,
            notes="",
            text_length=10,
        )

        result = _extract_text_with_fallback("/tmp/sample.png", FileType.IMAGE, min_length=10)
        self.assertEqual(result.method, "image_ocr")
        mock_ocr.assert_called_once()


if __name__ == "__main__":
    unittest.main()
