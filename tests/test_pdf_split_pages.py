from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter

import src.api as api
from src.pdf_splitter import PdfPreprocessOptions, count_pdf_pages, preprocess_document


def _make_pdf_bytes(page_count: int) -> bytes:
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=72, height=144)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_preprocess_document_non_pdf_returns_original(tmp_path) -> None:
    input_file = tmp_path / "invoice.txt"
    input_file.write_text("plain text", encoding="utf-8")

    result = preprocess_document(
        input_path=str(input_file),
        output_dir=str(tmp_path / "out"),
        display_name="invoice.txt",
        options=PdfPreprocessOptions(split_pdf_pages=True, auto_rotate_pages=True),
    )

    assert result.file_type == "unknown"
    assert result.was_split is False
    assert result.pages_created == 1
    assert result.rotation_applied is False
    assert len(result.processed_files) == 1
    assert result.processed_files[0].processed_file == str(input_file)


def test_preprocess_document_split_pdf_returns_structured_pages(tmp_path) -> None:
    input_pdf = tmp_path / "invoice.pdf"
    input_pdf.write_bytes(_make_pdf_bytes(3))

    result = preprocess_document(
        input_path=str(input_pdf),
        output_dir=str(tmp_path / "preprocessed"),
        display_name="invoice.pdf",
        options=PdfPreprocessOptions(split_pdf_pages=True, auto_rotate_pages=False),
    )

    assert result.was_split is True
    assert result.pages_created == 3
    assert result.rotation_applied is False
    assert len(result.processed_files) == 3
    assert result.processed_files[2].display_name == "invoice.pdf#page-003"
    assert result.processed_files[2].page_number == 3
    assert result.processed_files[2].page_count == 3
    assert result.processed_files[2].processed_file.endswith("invoice__page-003.pdf")
    assert count_pdf_pages(result.processed_files[2].processed_file) == 1


def test_preprocess_job_file_entries_split_pages_keep_original_extraction_path(tmp_path) -> None:
    input_pdf = tmp_path / "invoice.pdf"
    input_pdf.write_bytes(_make_pdf_bytes(2))

    entries = api._preprocess_job_file_entries(
        job_id="job-123",
        file_entries=[{"filename": "invoice.pdf", "path": str(input_pdf)}],
        split_pdf_pages=True,
        auto_rotate_pages=False,
    )

    assert len(entries) == 2
    assert entries[0]["path"].endswith("invoice__page-001.pdf")
    assert entries[0]["extraction_path"] == str(input_pdf)
    assert entries[1]["path"].endswith("invoice__page-002.pdf")
    assert entries[1]["extraction_path"] == str(input_pdf)


def test_preprocess_document_auto_rotate_writes_normalized_copy(tmp_path) -> None:
    input_pdf = tmp_path / "rotated.pdf"
    input_pdf.write_bytes(_make_pdf_bytes(1))

    with patch("src.pdf_splitter._detect_rotation_from_ocr_osd", return_value=(90, ("rotation derived from OCR orientation detection",))):
        result = preprocess_document(
            input_path=str(input_pdf),
            output_dir=str(tmp_path / "preprocessed"),
            display_name="rotated.pdf",
            options=PdfPreprocessOptions(split_pdf_pages=False, auto_rotate_pages=True),
        )

    assert result.was_split is False
    assert result.pages_created == 1
    assert result.rotation_applied is True
    assert len(result.processed_files) == 1
    assert result.processed_files[0].processed_file.endswith("rotated__upright.pdf")
    assert Path(result.processed_files[0].processed_file).exists()


def test_batch_job_split_expands_total_and_filenames() -> None:
    client = TestClient(api.app)
    pdf_bytes = _make_pdf_bytes(3)

    with patch("src.api._start_batch_job_worker") as mock_start_worker:
        response = client.post(
            "/jobs",
            data={
                "fields": "date,time",
                "dest": "google_sheets",
                "sheet": "Sheet1",
                "spreadsheet_id": "12345678901234567890",
                "split_pdf_pages": "true",
                "dry_run": "true",
            },
            files=[("files", ("invoice.pdf", pdf_bytes, "application/pdf"))],
        )
        mock_start_worker.assert_called_once()

    assert response.status_code == 202
    payload = response.json()
    assert payload["total"] == 3
    assert payload["processed"] == 0

    job_id = payload["job_id"]
    details = client.get(f"/jobs/{job_id}")
    assert details.status_code == 200
    details_payload = details.json()
    assert details_payload["total"] == 3
    assert [item["filename"] for item in details_payload["results"]] == [
        "invoice.pdf#page-001",
        "invoice.pdf#page-002",
        "invoice.pdf#page-003",
    ]

    cleanup = client.post(f"/jobs/{job_id}/cleanup_temp")
    assert cleanup.status_code == 200
    assert cleanup.json()["ok"] is True


def test_single_run_split_multi_page_returns_job() -> None:
    client = TestClient(api.app)
    pdf_bytes = _make_pdf_bytes(2)

    with patch("src.api.load_tokens", return_value={"access_token": "x"}):
        with patch("src.api._start_batch_job_worker") as mock_start_worker:
            response = client.post(
                "/run",
                data={
                    "fields": "date,time",
                    "dest": "google_sheets",
                    "sheet": "Sheet1",
                    "spreadsheet_id": "12345678901234567890",
                    "split_pdf_pages": "true",
                    "dry_run": "true",
                },
                files={"file": ("invoice.pdf", pdf_bytes, "application/pdf")},
            )
            mock_start_worker.assert_called_once()

    assert response.status_code == 202
    payload = response.json()
    assert payload["total"] == 2
    assert payload["status"] == "queued"

    cleanup = client.post(f"/jobs/{payload['job_id']}/cleanup_temp")
    assert cleanup.status_code == 200
