import unittest

from src.schemas import FileType
from src.tools.ingest import detect_file_type


class TestDetectFileType(unittest.TestCase):
    def test_detect_pdf(self) -> None:
        result = detect_file_type("/tmp/sample.pdf")
        self.assertEqual(result.file_type, FileType.PDF)

    def test_detect_image(self) -> None:
        result = detect_file_type("/tmp/sample.JPG")
        self.assertEqual(result.file_type, FileType.IMAGE)

    def test_detect_unknown(self) -> None:
        result = detect_file_type("/tmp/sample.txt")
        self.assertEqual(result.file_type, FileType.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
