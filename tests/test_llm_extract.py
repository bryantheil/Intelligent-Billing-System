import json
import os
import unittest
from unittest.mock import Mock
from unittest.mock import patch

import httpx

from src.tools.llm_extract import extract_fields_llm


class TestLlmExtract(unittest.TestCase):
    @patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"})
    @patch("src.tools.llm_extract._call_openai_chat")
    def test_openai_response_parsing(self, mock_call) -> None:
        mock_payload = {
            "fields": [
                {
                    "field_name": "date",
                    "value": "2024-01-01",
                    "confidence": 0.9,
                    "evidence": "Date: 2024-01-01",
                }
            ],
            "overall_confidence": 0.8,
            "notes": "ok",
        }
        mock_call.return_value = json.dumps(mock_payload)

        result = extract_fields_llm("doc text", ["date", "time"], {})
        self.assertEqual(len(result.fields), 2)
        self.assertEqual(result.fields[0].field_name, "date")
        self.assertEqual(result.fields[0].value, "2024-01-01")
        self.assertEqual(result.fields[1].field_name, "time")
        self.assertEqual(result.fields[1].value, "")
        self.assertIn("missing fields", result.notes)
        mock_call.assert_called_once()

    @patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"})
    @patch("src.tools.llm_extract._call_openai_chat")
    def test_openai_response_prefers_print_time_over_delivery_datetime(self, mock_call) -> None:
        mock_payload = {
            "fields": [
                {
                    "field_name": "date",
                    "value": "31-MAR-2026",
                    "confidence": 0.9,
                    "evidence": "Delivery Date/Time: TUESDAY MARCH 31,2026/05:37 PM",
                },
                {
                    "field_name": "time",
                    "value": "05:37 PM",
                    "confidence": 0.9,
                    "evidence": "Delivery Date/Time: TUESDAY MARCH 31,2026/05:37 PM",
                },
            ],
            "overall_confidence": 0.9,
            "notes": "ok",
        }
        mock_call.return_value = json.dumps(mock_payload)
        text = "\n".join(
            [
                "Print Time: 31-MAR-2026 02:28 PM",
                "Delivery Date/Time: TUESDAY MARCH 31,2026/05:37 PM R7:",
            ]
        )

        result = extract_fields_llm(text, ["date", "time"], {})

        field_map = {field.field_name: field for field in result.fields}
        self.assertEqual(field_map["date"].value, "31-MAR-2026")
        self.assertEqual(field_map["time"].value, "02:28 PM")
        self.assertEqual(field_map["date"].evidence, "Print Time: 31-MAR-2026 02:28 PM")
        self.assertEqual(field_map["time"].evidence, "Print Time: 31-MAR-2026 02:28 PM")
        self.assertIn("date/time sourced from Print Time", result.notes)

    @patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"})
    @patch("src.tools.llm_extract._call_openai_chat")
    def test_openai_retry_on_bad_json(self, mock_call) -> None:
        bad_payload = "not json"
        good_payload = {
            "fields": [
                {
                    "field_name": "inventory_account",
                    "value": "92155",
                    "confidence": 0.95,
                    "evidence": "Inventory Account: 92155",
                }
            ],
            "overall_confidence": 0.9,
            "notes": "ok",
        }
        mock_call.side_effect = [bad_payload, json.dumps(good_payload)]

        result = extract_fields_llm("doc text", ["inventory_account"], {})
        self.assertEqual(result.fields[0].value, "92155")
        self.assertEqual(mock_call.call_count, 2)

    @patch.dict(os.environ, {}, clear=True)
    def test_regex_fallback_when_provider_unset(self) -> None:
        result = extract_fields_llm("date: 2024-01-01", ["date"], {})
        self.assertEqual(result.fields[0].value, "2024-01-01")
        self.assertEqual(result.fields[0].confidence, 0.4)
        self.assertEqual(result.overall_confidence, 0.4)
        self.assertIn("matched_by: date=field_name", result.notes)
        self.assertIn("regex fallback used", result.notes)

    @patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"})
    @patch("src.tools.llm_extract._call_openai_with_retry")
    def test_openai_rate_limit_falls_back_to_regex(self, mock_call) -> None:
        class RateLimitError(Exception):
            status_code = 429

        mock_call.side_effect = RateLimitError("rate limited")

        result = extract_fields_llm(
            "date: 2024-01-01",
            ["date"],
            {},
        )
        self.assertEqual(result.fields[0].value, "2024-01-01")
        self.assertEqual(result.fields[0].confidence, 0.4)
        self.assertIn("openai rate limited", result.notes)
        self.assertIn("regex fallback used", result.notes)

    @patch.dict(os.environ, {}, clear=True)
    def test_regex_fallback_splits_delivery_datetime_line(self) -> None:
        text = "Delivery Date/Time: THURSDAY MARCH — 26,2026/08:57 AM R7-"

        result = extract_fields_llm(text, ["date", "time"], {})

        field_map = {field.field_name: field.value for field in result.fields}
        self.assertEqual(field_map.get("date"), "26-MAR-2026")
        self.assertEqual(field_map.get("time"), "08:57 AM")
        self.assertIn("date=alias", result.notes)
        self.assertIn("time=alias", result.notes)

    @patch.dict(os.environ, {}, clear=True)
    def test_regex_fallback_prefers_print_time_over_delivery_datetime(self) -> None:
        text = "\n".join(
            [
                "UPS Supply Chain Solutions - Pick Slip Print Time 31-MAR-2026 05:37 PM",
                "Delivery Date/Time: TUESDAY APRIL 01,2026/10:30 AM R7:",
            ]
        )

        result = extract_fields_llm(text, ["date", "time"], {})

        field_map = {field.field_name: field.value for field in result.fields}
        self.assertEqual(field_map.get("date"), "31-MAR-2026")
        self.assertEqual(field_map.get("time"), "05:37 PM")
        self.assertIn("date=pattern", result.notes)
        self.assertIn("time=pattern", result.notes)

    @patch.dict(os.environ, {}, clear=True)
    def test_regex_fallback_splits_pick_release_line(self) -> None:
        text = "Warehouse Code: WCMH1 Pick Release: 20-MAR-2026 12:57 PM"

        result = extract_fields_llm(text, ["date", "time"], {})

        field_map = {field.field_name: field.value for field in result.fields}
        self.assertEqual(field_map.get("date"), "20-MAR-2026")
        self.assertEqual(field_map.get("time"), "12:57 PM")
        self.assertIn("date=alias", result.notes)
        self.assertIn("time=alias", result.notes)

    @patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True)
    @patch("src.tools.llm_extract.httpx.post")
    def test_ollama_response_parsing(self, mock_post) -> None:
        mock_payload = {
            "fields": [
                {
                    "field_name": "date",
                    "value": "2024-01-01",
                    "confidence": 0.9,
                    "evidence": "Date: 2024-01-01",
                }
            ],
            "overall_confidence": 0.8,
            "notes": "ok",
        }
        mock_response = Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"message": {"content": json.dumps(mock_payload)}}
        mock_post.return_value = mock_response

        result = extract_fields_llm("doc text", ["date"], {})
        self.assertEqual(result.fields[0].value, "2024-01-01")
        self.assertGreater(result.fields[0].confidence, 0.0)
        self.assertEqual(mock_post.call_count, 1)

    @patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True)
    @patch("src.tools.llm_extract.httpx.post")
    def test_ollama_retry_on_bad_json(self, mock_post) -> None:
        good_payload = {
            "fields": [
                {
                    "field_name": "inventory_account",
                    "value": "92155",
                    "confidence": 0.95,
                    "evidence": "Inventory Account: 92155",
                }
            ],
            "overall_confidence": 0.9,
            "notes": "ok",
        }

        bad_response = Mock()
        bad_response.raise_for_status.return_value = None
        bad_response.json.return_value = {"message": {"content": "not json"}}

        good_response = Mock()
        good_response.raise_for_status.return_value = None
        good_response.json.return_value = {"message": {"content": json.dumps(good_payload)}}

        mock_post.side_effect = [bad_response, good_response]

        result = extract_fields_llm("doc text", ["inventory_account"], {})
        self.assertEqual(result.fields[0].value, "92155")
        self.assertEqual(mock_post.call_count, 2)

    @patch.dict(os.environ, {"LLM_PROVIDER": "ollama"}, clear=True)
    @patch("src.tools.llm_extract.time.sleep", return_value=None)
    @patch("src.tools.llm_extract.httpx.post")
    def test_ollama_connection_error_falls_back_to_regex(self, mock_post, _mock_sleep) -> None:
        mock_post.side_effect = httpx.ConnectError("connect failed")

        result = extract_fields_llm(
            "date: 2024-01-01",
            ["date"],
            {},
        )
        self.assertEqual(result.fields[0].value, "2024-01-01")
        self.assertEqual(result.fields[0].confidence, 0.4)
        self.assertIn("ollama error", result.notes)
        self.assertIn("regex fallback used", result.notes)


if __name__ == "__main__":
    unittest.main()
