import unittest
from unittest.mock import patch

from src.schemas import AppendRowsInput
from src.uploader.google_sheets import (
    _build_wide_headers_and_row,
    append_rows_google_sheets,
    sheets_escape,
)


def _sample_rows() -> list[dict]:
    base = {
        "document_id": "doc-1",
        "source_file": "/tmp/sample.pdf",
        "file_type": "pdf",
        "overall_confidence": 0.8,
        "needs_review": False,
        "notes": "ok",
        "created_at": "2026-02-12T00:00:00Z",
    }
    return [
        {**base, "field_name": "date", "field_value": "17-NOV-2025"},
        {**base, "field_name": "time", "field_value": "08:35 AM"},
        {**base, "field_name": "inventory_account", "field_value": "92155"},
        {**base, "field_name": "service_order_number", "field_value": "112048799"},
    ]


class TestGoogleSheetsWide(unittest.TestCase):
    def test_wide_builder_uses_requested_field_order_without_column_map(self) -> None:
        headers, row = _build_wide_headers_and_row(
            rows=_sample_rows(),
            requested_fields=["date", "time", "inventory_account", "service_order_number"],
            column_map={},
            include_metadata=False,
            include_page_context=False,
        )
        self.assertEqual(
            headers,
            ["date", "time", "inventory_account", "service_order_number"],
        )
        self.assertEqual(row, ["17-NOV-2025", "08:35 AM", "92155", "112048799"])

    def test_wide_builder_places_values_by_column_map(self) -> None:
        headers, row = _build_wide_headers_and_row(
            rows=_sample_rows(),
            requested_fields=["date", "time", "inventory_account", "service_order_number"],
            column_map={
                "date": "B",
                "time": "D",
                "inventory_account": "A",
                "service_order_number": "C",
            },
            include_metadata=False,
            include_page_context=False,
        )
        self.assertEqual(headers, ["inventory_account", "date", "service_order_number", "time"])
        self.assertEqual(row, ["92155", "17-NOV-2025", "112048799", "08:35 AM"])

    def test_sheets_escape_blocks_formula_prefixes(self) -> None:
        self.assertEqual(sheets_escape("=1+1"), "'=1+1")
        self.assertEqual(sheets_escape("@something"), "'@something")

    def test_wide_builder_keeps_date_time_as_strings(self) -> None:
        headers, row = _build_wide_headers_and_row(
            rows=_sample_rows(),
            requested_fields=["date", "time"],
            column_map={},
            include_metadata=False,
            include_page_context=False,
        )
        self.assertEqual(headers, ["date", "time"])
        self.assertIsInstance(row[0], str)
        self.assertIsInstance(row[1], str)
        self.assertEqual(row[0], "17-NOV-2025")
        self.assertEqual(row[1], "08:35 AM")

    @patch("src.uploader.google_sheets._ensure_wide_header_row")
    @patch("src.uploader.google_sheets._get_sheets_service")
    def test_append_wide_uses_raw_and_escaped_payload(
        self,
        mock_get_sheets_service,
        _mock_ensure_header,
    ) -> None:
        class _FakeRequest:
            def __init__(self, payload):
                self.payload = payload

            def execute(self):
                return self.payload

        class _FakeValues:
            def __init__(self):
                self.append_kwargs = None

            def append(self, **kwargs):
                self.append_kwargs = kwargs
                return _FakeRequest({"updates": {"updatedRange": "Sheet1!A2:A2"}})

        class _FakeSpreadsheets:
            def __init__(self):
                self.values_api = _FakeValues()

            def values(self):
                return self.values_api

        class _FakeService:
            def __init__(self):
                self.spreadsheets_api = _FakeSpreadsheets()

            def spreadsheets(self):
                return self.spreadsheets_api

        service = _FakeService()
        mock_get_sheets_service.return_value = service

        append_rows_google_sheets(
            AppendRowsInput(
                destination_id="spreadsheet-id",
                sheet_name="Sheet1",
                rows=[{"field_name": "inventory_account", "field_value": "=1+1"}],
                requested_fields=["inventory_account"],
                output_format="wide",
            )
        )

        kwargs = service.spreadsheets().values().append_kwargs
        self.assertEqual(kwargs["valueInputOption"], "RAW")
        self.assertEqual(kwargs["insertDataOption"], "INSERT_ROWS")
        self.assertEqual(
            kwargs["body"]["values"][0][0],
            "'=1+1",
        )


if __name__ == "__main__":
    unittest.main()
