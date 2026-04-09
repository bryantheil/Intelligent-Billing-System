from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Tuple

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from ..schemas import AppendRowsInput, UploadResult

_KV_COLUMNS: List[str] = [
    "document_id",
    "source_file",
    "file_type",
    "field_name",
    "field_value",
    "confidence",
    "evidence",
    "overall_confidence",
    "needs_review",
    "notes",
    "created_at",
]

_WIDE_METADATA_COLUMNS: List[str] = [
    "document_id",
    "source_file",
    "file_type",
    "overall_confidence",
    "needs_review",
    "notes",
    "created_at",
]

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
_COL_RE = re.compile(r"^[A-Za-z]+$")
_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _get_env_or_raise(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"missing required env var: {name}")
    return value


def _get_service_account_sheets_service():
    creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    credentials = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
    return build("sheets", "v4", credentials=credentials, cache_discovery=False)


def _allow_service_account_fallback() -> bool:
    return (os.getenv("ALLOW_SERVICE_ACCOUNT_FALLBACK") or "").strip().lower() == "true"


def _get_sheets_service():
    oauth_error: Exception | None = None
    try:
        from ..auth.google_creds import get_oauth_credentials

        oauth_credentials = get_oauth_credentials("local-dev")
        return build("sheets", "v4", credentials=oauth_credentials, cache_discovery=False)
    except Exception as exc:
        oauth_error = exc

    if _allow_service_account_fallback():
        return _get_service_account_sheets_service()

    raise RuntimeError("Google Sheets not connected. Click 'Connect Google' first.") from oauth_error


def _rows_to_values(rows: list[dict[str, Any]]) -> List[List[object]]:
    values: List[List[object]] = []
    for row in rows:
        values.append(
            [format_for_sheets(column, row.get(column, "")) for column in _KV_COLUMNS]
        )
    return values


def sheets_escape(value: str) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def format_for_sheets(field: str, value: str) -> str:
    del field
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    return sheets_escape(text)


def _column_letter_to_index(column_letter: str) -> int:
    cleaned = (column_letter or "").strip().upper()
    if not _COL_RE.fullmatch(cleaned):
        raise ValueError(f"invalid column letter: {column_letter}")
    index = 0
    for char in cleaned:
        index = index * 26 + (ord(char) - ord("A") + 1)
    return index - 1


def _index_to_column_letter(index: int) -> str:
    if index < 0:
        raise ValueError("index must be >= 0")
    letters: List[str] = []
    current = index + 1
    while current > 0:
        current, rem = divmod(current - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _extract_values_by_field(rows: list[dict[str, Any]]) -> Dict[str, str]:
    values_by_field: Dict[str, str] = {}
    for row in rows:
        field_name = str(row.get("field_name", "")).strip()
        if not field_name:
            continue
        values_by_field[field_name] = format_for_sheets(
            field_name,
            row.get("field_value", ""),
        )
    return values_by_field


def _extract_metadata(rows: list[dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {}
    first_row = rows[0]
    return {key: first_row.get(key, "") for key in _WIDE_METADATA_COLUMNS}


def _build_wide_headers_and_row(
    rows: list[dict[str, Any]],
    requested_fields: list[str],
    column_map: dict[str, str],
    include_metadata: bool,
    include_page_context: bool,
) -> Tuple[List[str], List[object]]:
    fields = [field for field in requested_fields if isinstance(field, str) and field.strip()]
    values_by_field = _extract_values_by_field(rows)
    normalized_map: Dict[str, int] = {}

    if isinstance(column_map, dict):
        for field in fields:
            mapped = column_map.get(field)
            if isinstance(mapped, str) and mapped.strip():
                normalized_map[field] = _column_letter_to_index(mapped)

    if normalized_map:
        placements: Dict[str, int] = {}
        for field in fields:
            if field in normalized_map:
                placements[field] = normalized_map[field]
        next_index = max(normalized_map.values()) + 1
        for field in fields:
            if field not in placements:
                placements[field] = next_index
                next_index += 1
        size = max(placements.values()) + 1 if placements else 0
        headers: List[str] = [""] * size
        row: List[object] = [""] * size
        for field in fields:
            column_index = placements[field]
            headers[column_index] = field
            row[column_index] = format_for_sheets(field, values_by_field.get(field, ""))
    else:
        headers = list(fields)
        row = [format_for_sheets(field, values_by_field.get(field, "")) for field in fields]

    if include_metadata:
        metadata = _extract_metadata(rows)
        for key in _WIDE_METADATA_COLUMNS:
            if include_page_context and key == "source_file":
                continue
            headers.append(key)
            row.append(format_for_sheets(key, metadata.get(key, "")))

    if include_page_context:
        metadata = _extract_metadata(rows)
        headers.append("source_file")
        row.append(format_for_sheets("source_file", metadata.get("source_file", "")))
        headers.append("page_number")
        row.append(format_for_sheets("page_number", metadata.get("page_number", "")))

    return headers, row


def _header_matches(existing_header: list[str], expected_header: list[str]) -> bool:
    for index, expected in enumerate(expected_header):
        if not expected:
            continue
        existing = existing_header[index].strip() if index < len(existing_header) else ""
        if existing != expected:
            return False
    return True


def _ensure_wide_header_row(
    service,
    destination_id: str,
    sheet_name: str,
    headers: list[str],
) -> None:
    if not headers:
        return
    logger = logging.getLogger(__name__)
    first_row = service.spreadsheets().values().get(
        spreadsheetId=destination_id,
        range=f"{sheet_name}!1:1",
    ).execute()
    values = first_row.get("values", [])
    existing_header = values[0] if values and isinstance(values[0], list) else []
    existing_header = [str(item).strip() for item in existing_header]

    if not any(existing_header):
        end_col = _index_to_column_letter(len(headers) - 1)
        header_range = f"{sheet_name}!A1:{end_col}1"
        service.spreadsheets().values().update(
            spreadsheetId=destination_id,
            range=header_range,
            valueInputOption="RAW",
            body={"values": [headers]},
        ).execute()
        logger.info(
            "google_sheets_header_written",
            extra={"sheet": sheet_name, "range": header_range},
        )
        return

    if _header_matches(existing_header, headers):
        return

    window = service.spreadsheets().values().get(
        spreadsheetId=destination_id,
        range=f"{sheet_name}!A1:ZZ25",
    ).execute()
    rows = window.get("values", [])
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, list) and _header_matches([str(item).strip() for item in row], headers):
                return

    append_response = service.spreadsheets().values().append(
        spreadsheetId=destination_id,
        range=f"{sheet_name}!A1",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": [headers]},
    ).execute()
    updated_range = (
        append_response.get("updates", {}).get("updatedRange", "")
        if isinstance(append_response, dict)
        else ""
    )
    logger.info(
        "google_sheets_header_written",
        extra={"sheet": sheet_name, "range": updated_range},
    )


def append_rows_google_sheets(inp: AppendRowsInput) -> UploadResult:
    destination_id = inp.destination_id or os.getenv("GSHEETS_SPREADSHEET_ID", "")
    if not destination_id:
        raise RuntimeError("missing GSHEETS_SPREADSHEET_ID for Google Sheets upload")

    logger = logging.getLogger(__name__)
    service = _get_sheets_service()
    output_format = (inp.output_format or "long").strip().lower()

    if output_format == "wide":
        headers, row = _build_wide_headers_and_row(
            rows=inp.rows,
            requested_fields=inp.requested_fields or [],
            column_map=inp.column_map or {},
            include_metadata=bool(inp.include_metadata),
            include_page_context=bool(inp.include_page_context),
        )
        if not headers and not row:
            return UploadResult(success=True, row_count=0, message="appended rows to Google Sheets")
        _ensure_wide_header_row(service, destination_id, inp.sheet_name, headers)
        response = service.spreadsheets().values().append(
            spreadsheetId=destination_id,
            range=f"{inp.sheet_name}!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        ).execute()
        updated_range = (
            response.get("updates", {}).get("updatedRange", "")
            if isinstance(response, dict)
            else ""
        )
        logger.info(
            "google_sheets_append",
            extra={"sheet": inp.sheet_name, "output_format": "wide", "updated_range": updated_range},
        )
        return UploadResult(
            success=True,
            row_count=1,
            message="appended rows to Google Sheets",
        )

    if output_format != "long":
        raise ValueError("output_format must be 'wide' or 'long'")

    values = _rows_to_values(inp.rows)
    if not values:
        return UploadResult(success=True, row_count=0, message="appended rows to Google Sheets")
    response = service.spreadsheets().values().append(
        spreadsheetId=destination_id,
        range=f"{inp.sheet_name}!A1",
        valueInputOption="RAW",
        insertDataOption="INSERT_ROWS",
        body={"values": values},
    ).execute()
    updated_range = (
        response.get("updates", {}).get("updatedRange", "")
        if isinstance(response, dict)
        else ""
    )
    logger.info(
        "google_sheets_append",
        extra={"sheet": inp.sheet_name, "output_format": "long", "updated_range": updated_range},
    )
    return UploadResult(
        success=True,
        row_count=len(inp.rows),
        message="appended rows to Google Sheets",
    )


def ensure_sheet_exists_google_sheets(spreadsheet_id: str, sheet_name: str) -> UploadResult:
    destination_id = spreadsheet_id or os.getenv("GSHEETS_SPREADSHEET_ID", "")
    if not destination_id:
        raise RuntimeError("missing GSHEETS_SPREADSHEET_ID for Google Sheets upload")

    service = _get_sheets_service()
    spreadsheet = service.spreadsheets().get(spreadsheetId=destination_id).execute()
    existing = {
        sheet["properties"]["title"]
        for sheet in spreadsheet.get("sheets", [])
        if "properties" in sheet and "title" in sheet["properties"]
    }
    if sheet_name in existing:
        return UploadResult(success=True, row_count=0, message="sheet exists")

    try:
        service.spreadsheets().batchUpdate(
            spreadsheetId=destination_id,
            body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]},
        ).execute()
        return UploadResult(success=True, row_count=0, message="sheet created")
    except Exception as exc:
        raise RuntimeError(
            "sheet missing and could not be created; verify sheet name and permissions"
        ) from exc


def smoke_test_google_sheets() -> None:
    spreadsheet_id = _get_env_or_raise("GSHEETS_SPREADSHEET_ID")
    sheet_name = "SmokeTest"
    ensure_sheet_exists_google_sheets(spreadsheet_id, sheet_name)
    rows = [{column: f"smoke-{column}" for column in _KV_COLUMNS}]
    append_rows_google_sheets(
        AppendRowsInput(
            destination_id=spreadsheet_id,
            sheet_name=sheet_name,
            rows=rows,
            output_format="long",
        )
    )
