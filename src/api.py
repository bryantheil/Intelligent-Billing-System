from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

import json
import logging
import os
import re
import shutil
import threading
import tempfile
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from google_auth_oauthlib.flow import Flow
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware


from .auth.token_store import delete_tokens, load_tokens, save_tokens
from .pipeline import TEXT_LENGTH_THRESHOLD, _extract_text_with_fallback, run_pipeline
from .pdf_splitter import PdfPreprocessOptions, preprocess_document
from .profiles import (
    get_profile_mappings,
    list_profiles,
    load_profile,
    upsert_profile_mappings,
)
from .schemas import PipelineRequest, model_to_dict
from .storage import (
    cancel_pending_job_items as db_cancel_pending_job_items,
    create_job as db_create_job,
    fetch_job as db_fetch_job,
    fetch_recent_jobs as db_fetch_recent_jobs,
    init_storage,
    is_job_cancel_requested as db_is_job_cancel_requested,
    request_job_cancel as db_request_job_cancel,
    update_job_counts as db_update_job_counts,
    update_job_item as db_update_job_item,
    update_job_status as db_update_job_status,
)
from .time_utils import utc_now_iso
from .tools.ingest import detect_file_type



app = FastAPI(title="Intelligent Document Billing System")
_STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
_FRONTEND_DIST_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_FRONTEND_INDEX_PATH = _FRONTEND_DIST_DIR / "index.html"
_FRONTEND_ASSETS_DIR = _FRONTEND_DIST_DIR / "assets"
_SESSION_SECRET = (os.getenv("SESSION_SECRET") or "dev-session-secret-change-me").strip()
if SessionMiddleware is not None:
    app.add_middleware(SessionMiddleware, secret_key=_SESSION_SECRET)
else:
    class _SessionFallbackMiddleware:
        def __init__(self, app, secret_key: str):
            self.app = app
            self.secret_key = secret_key

        async def __call__(self, scope, receive, send):
            if scope.get("type") == "http":
                scope.setdefault("session", {})
            await self.app(scope, receive, send)

    app.add_middleware(_SessionFallbackMiddleware, secret_key=_SESSION_SECRET)
if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
if _FRONTEND_ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_ASSETS_DIR)), name="frontend-assets")


class MappingUpsertPayload(BaseModel):
    field_name: str
    aliases: Optional[list[str]] = None
    pattern: Optional[str] = None


class MappingPreviewPayload(BaseModel):
    field_name: str
    aliases: Optional[list[str]] = None
    pattern: Optional[str] = None
    extracted_text: Optional[str] = None
    run_id: Optional[str] = None


_RUN_PREVIEW_CACHE: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
_RUN_PREVIEW_CACHE_LIMIT = 50
_RUN_PREVIEW_CACHE_TTL_SECONDS = 900
_PREVIEW_CONTEXT_EXPIRED_MSG = "Preview context expired; please rerun."
_GOOGLE_SHEETS_SCOPE = ["https://www.googleapis.com/auth/spreadsheets"]
_GOOGLE_OAUTH_SCOPES = [
  "https://www.googleapis.com/auth/spreadsheets",
  "openid",
  "https://www.googleapis.com/auth/userinfo.email",
]
_SPREADSHEET_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9-_]+)")
_COL_RE = re.compile(r"^[A-Za-z]+$")
_TMP_JOBS_BASE_DIR = Path("data") / "tmp" / "jobs"

init_storage()


def _parse_fields(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def _parse_bool(raw: str | bool | None) -> bool:
    if isinstance(raw, bool):
        return raw
    if raw is None:
        return False
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _allow_service_account_fallback() -> bool:
    return (os.getenv("ALLOW_SERVICE_ACCOUNT_FALLBACK") or "").strip().lower() == "true"


def _parse_output_format(raw: str | None) -> str:
    value = (raw or "wide").strip().lower()
    if value not in {"wide", "long"}:
        raise ValueError("output_format must be 'wide' or 'long'")
    return value


def _parse_column_map(raw: str | None) -> dict[str, str]:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "column_map must be valid JSON object, e.g. {\"date\":\"A\",\"time\":\"B\"}"
        ) from exc
    if not isinstance(payload, dict):
        raise ValueError("column_map must be a JSON object")

    parsed: dict[str, str] = {}
    for field_name, column in payload.items():
        if not isinstance(field_name, str) or not field_name.strip():
            raise ValueError("column_map keys must be non-empty field names")
        if not isinstance(column, str) or not _COL_RE.fullmatch(column.strip()):
            raise ValueError(
                f"column_map value for '{field_name}' must be column letters like A or AA"
            )
        parsed[field_name.strip()] = column.strip().upper()
    return parsed


def _extract_spreadsheet_id(spreadsheet: str) -> str:
    value = (spreadsheet or "").strip()
    if not value:
        raise ValueError("spreadsheet is required")

    match = _SPREADSHEET_ID_RE.search(value)
    if match:
        return match.group(1)

    if re.fullmatch(r"[a-zA-Z0-9-_]{20,}", value):
        return value
    raise ValueError("invalid spreadsheet link or id")


def _resolve_spreadsheet_id(spreadsheet_id: str | None, spreadsheet: str | None) -> str:
    direct = (spreadsheet_id or "").strip()
    if direct:
        return _extract_spreadsheet_id(direct)
    raw = (spreadsheet or "").strip()
    if raw:
        return _extract_spreadsheet_id(raw)
    return ""


def _frontend_default_redirect() -> str:
    configured = (os.getenv("FRONTEND_APP_URL") or "").strip()
    if configured:
        return configured
    if _FRONTEND_INDEX_PATH.exists():
        return "/"
    return "/legacy"


def _frontend_index_html() -> str | None:
    if not _FRONTEND_INDEX_PATH.exists():
        return None
    return _FRONTEND_INDEX_PATH.read_text(encoding="utf-8")


def _get_service_account_email() -> str:
    creds_path = (os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or "").strip()
    if not creds_path:
        return ""
    try:
        payload = json.loads(Path(creds_path).read_text(encoding="utf-8"))
    except Exception:
        return ""
    email = payload.get("client_email")
    return email.strip() if isinstance(email, str) else ""


def _fetch_google_sheet_tabs(spreadsheet_id: str) -> list[str]:
    credentials = None
    try:
        from .auth.google_creds import get_oauth_credentials

        credentials = get_oauth_credentials("local-dev")
    except Exception as exc:
        if not _allow_service_account_fallback():
            raise ValueError("Connect Google to list tabs") from exc
        creds_path = (os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or "").strip()
        if not creds_path:
            raise RuntimeError("missing GOOGLE_APPLICATION_CREDENTIALS")
        credentials = Credentials.from_service_account_file(
            creds_path,
            scopes=_GOOGLE_SHEETS_SCOPE,
        )

    service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
    spreadsheet = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    tabs: list[str] = []
    for sheet in spreadsheet.get("sheets", []):
        properties = sheet.get("properties", {}) if isinstance(sheet, dict) else {}
        title = properties.get("title")
        if isinstance(title, str) and title:
            tabs.append(title)
    return tabs


def _get_google_oauth_client_config() -> dict[str, Any]:
    load_dotenv()
    client_id = (os.getenv("GOOGLE_OAUTH_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("GOOGLE_OAUTH_CLIENT_SECRET") or "").strip()
    redirect_url = (os.getenv("GOOGLE_OAUTH_REDIRECT_URL") or "").strip()
    if not client_id or not client_secret or not redirect_url:
        raise ValueError(
            "missing Google OAuth config; set GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, GOOGLE_OAUTH_REDIRECT_URL"
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_url],
        }
    }


def _build_google_oauth_flow(state: str | None = None) -> Flow:
    redirect_url = (os.getenv("GOOGLE_OAUTH_REDIRECT_URL") or "").strip()
    flow = Flow.from_client_config(
        _get_google_oauth_client_config(),
        scopes=_GOOGLE_OAUTH_SCOPES,
        state=state,
    )
    flow.redirect_uri = redirect_url
    return flow


def _fetch_google_user_email(access_token: str) -> str | None:
    if not access_token:
        return None
    request = urllib.request.Request(
        "https://openidconnect.googleapis.com/v1/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    email = payload.get("email")
    if isinstance(email, str) and email.strip():
        return email.strip()
    return None


def _assert_local_request(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host in {"127.0.0.1", "::1", "localhost", "testclient"}:
        return
    if host.startswith("127."):
        return
    raise HTTPException(status_code=403, detail="profile editor is local-only")


def _extract_run_id(notes: Any) -> str:
    if not isinstance(notes, str):
        return ""
    match = re.search(r"run_id=([A-Za-z0-9-]+)", notes)
    return match.group(1) if match else ""


def _store_run_preview_source(run_id: str, input_path: str) -> None:
    if not run_id:
        return
    _RUN_PREVIEW_CACHE[run_id] = {
        "input_path": input_path,
        "created_at": _now_seconds(),
    }
    _RUN_PREVIEW_CACHE.move_to_end(run_id)
    _prune_preview_cache()


def _now_seconds() -> float:
    return time.time()


def _prune_preview_cache() -> None:
    cutoff = _now_seconds() - _RUN_PREVIEW_CACHE_TTL_SECONDS
    expired_ids = [
        key for key, context in _RUN_PREVIEW_CACHE.items() if context.get("created_at", 0) < cutoff
    ]
    for key in expired_ids:
        _RUN_PREVIEW_CACHE.pop(key, None)

    while len(_RUN_PREVIEW_CACHE) > _RUN_PREVIEW_CACHE_LIMIT:
        _RUN_PREVIEW_CACHE.popitem(last=False)


def _get_preview_context(run_id: str) -> dict[str, Any] | None:
    _prune_preview_cache()
    context = _RUN_PREVIEW_CACHE.get(run_id)
    if context:
        _RUN_PREVIEW_CACHE.move_to_end(run_id)
    return context


def _extract_text_for_preview(input_path: str) -> str:
    detect_output = detect_file_type(input_path)
    extracted = _extract_text_with_fallback(
        input_path,
        detect_output.file_type,
        TEXT_LENGTH_THRESHOLD,
    )
    return extracted.text or ""


def _match_label_value(extracted_text: str, label: str) -> tuple[str, str]:
    escaped_label = re.escape(label)
    patterns = [
        re.compile(rf"(?im)^\s*{escaped_label}\s*[:\-]\s*(.+)$"),
        re.compile(
            rf"(?im)(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_])\s*[:\-]\s*(.+)$"
        ),
    ]
    for pattern in patterns:
        match = pattern.search(extracted_text)
        if match:
            return match.group(1).strip(), match.group(0).strip()[:300]

    line_match = re.search(
        rf"(?im)^.*(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_]).*$",
        extracted_text,
    )
    if line_match:
        line = line_match.group(0).strip()
        cleaned = re.sub(
            rf"(?im)(?<![A-Za-z0-9_]){escaped_label}(?![A-Za-z0-9_])\s*[:\-]*\s*",
            "",
            line,
        )
        return cleaned.strip(), line[:300]
    return "", ""


def _preview_mapping_match(
    extracted_text: str,
    field_name: str,
    aliases: list[str],
    pattern: str,
) -> dict:
    if pattern:
        try:
            match = re.search(pattern, extracted_text)
        except re.error as exc:
            raise ValueError(f"invalid pattern: {exc}") from exc
        if match:
            value = match.group(1).strip() if match.groups() else match.group(0).strip()
            return {
                "value": value,
                "evidence": match.group(0).strip()[:300],
                "matched_by": "pattern",
            }

    for alias in aliases:
        value, evidence = _match_label_value(extracted_text, alias)
        if value:
            return {"value": value, "evidence": evidence, "matched_by": "alias"}

    value, evidence = _match_label_value(extracted_text, field_name)
    if value:
        return {"value": value, "evidence": evidence, "matched_by": "field_name"}

    return {"value": "", "evidence": "", "matched_by": "none"}


def _resolve_preview_text(payload: MappingPreviewPayload) -> str:
    text = (payload.extracted_text or "").strip()
    if text:
        return text

    run_id = (payload.run_id or "").strip()
    if not run_id:
        raise ValueError("extracted_text or run_id is required for preview")

    cached = _get_preview_context(run_id)
    if not cached:
        raise KeyError(_PREVIEW_CONTEXT_EXPIRED_MSG)

    input_path = cached.get("input_path", "")
    if not input_path:
        raise KeyError(_PREVIEW_CONTEXT_EXPIRED_MSG)

    return _extract_text_for_preview(input_path)


def _run_pipeline_for_path(
    input_path: str,
    extraction_input_path: str | None,
    fields: str,
    dest: str,
    sheet: str,
    spreadsheet_id: str,
    profile: Optional[str],
    mode: str,
    output_format: str,
    column_map: dict[str, str],
    include_metadata: bool,
    include_page_context: bool,
    dry_run: str | bool | None,
    source_file_override: str | None = None,
    page_number: int | None = None,
    source_display_name: str | None = None,
) -> dict[str, Any]:
    request = PipelineRequest(
        input_path=input_path,
        extraction_input_path=extraction_input_path,
        fields=_parse_fields(fields),
        dest=dest,
        sheet=sheet,
        spreadsheet_id=spreadsheet_id,
        profile=profile,
        mode=mode,
        output_format=output_format,
        column_map=column_map,
        include_metadata=include_metadata,
        include_page_context=include_page_context,
        source_file_override=source_file_override,
        page_number=page_number,
        dry_run=_parse_bool(dry_run),
        debug_artifacts=False,
        min_confidence=0.6,
    )
    result = run_pipeline(request)
    payload = model_to_dict(result)
    if source_display_name:
        payload["source_file"] = source_display_name
    run_id = _extract_run_id(payload.get("notes"))
    _store_run_preview_source(run_id, input_path)
    return payload


def _compact_extracted_fields(payload: dict[str, Any]) -> list[dict[str, Any]]:
    extraction = payload.get("extraction_result", {}) if isinstance(payload, dict) else {}
    fields = extraction.get("fields", []) if isinstance(extraction, dict) else []
    compact: list[dict[str, Any]] = []
    if not isinstance(fields, list):
        return compact

    for item in fields:
        if not isinstance(item, dict):
            continue
        compact.append(
            {
                "field_name": item.get("field_name", ""),
                "field_value": item.get("value", ""),
                "confidence": item.get("confidence", 0.0),
            }
        )
    return compact


def _utc_now_iso() -> str:
    return utc_now_iso()


def _safe_result_filename(item_index: int, filename: str) -> str:
    base = Path(filename or "uploaded_file").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if not cleaned:
        cleaned = "uploaded_file"
    if not cleaned.lower().endswith(".json"):
        cleaned = f"{cleaned}.json"
    return f"{item_index:04d}_{cleaned}"


def _safe_temp_filename(filename: str, fallback: str = "uploaded_file") -> str:
    base = Path(filename or fallback).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned or fallback


def _job_tmp_dir(job_id: str) -> Path:
    return _TMP_JOBS_BASE_DIR / job_id


def _job_uploads_dir(job_id: str) -> Path:
    return _job_tmp_dir(job_id) / "uploads"


def _job_preprocess_dir(job_id: str) -> Path:
    return _job_tmp_dir(job_id) / "preprocessed"


def _path_within(base: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(base.resolve())
        return True
    except Exception:
        return False


def _cleanup_temp_path(path: Path) -> bool:
    if not _path_within(_TMP_JOBS_BASE_DIR, path):
        return False
    if not path.exists():
        return False
    if path.is_dir():
        shutil.rmtree(path)
        return True
    path.unlink()
    return True


def _cleanup_job_temp_dir(job_id: str) -> bool:
    return _cleanup_temp_path(_job_tmp_dir(job_id))


async def _persist_upload_file_for_job(
    upload: UploadFile,
    job_id: str,
    item_index: int,
) -> dict[str, Any]:
    uploads_dir = _job_uploads_dir(job_id)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    original_filename = upload.filename or "uploaded_file"
    target_name = f"{item_index:04d}_{_safe_temp_filename(original_filename)}"
    target_path = uploads_dir / target_name
    target_path.write_bytes(await upload.read())
    return {
        "filename": original_filename,
        "path": str(target_path),
    }


def _preprocess_job_file_entries(
    job_id: str,
    file_entries: list[dict[str, Any]],
    split_pdf_pages: bool,
    auto_rotate_pages: bool,
) -> list[dict[str, Any]]:
    expanded: list[dict[str, Any]] = []
    item_index = 0
    preprocess_dir = _job_preprocess_dir(job_id)
    for source_index, entry in enumerate(file_entries):
        source_filename = str(entry.get("filename", "uploaded_file"))
        source_path = str(entry.get("path", ""))
        entry_output_dir = preprocess_dir / f"{source_index:04d}_{_safe_temp_filename(source_filename)}"
        preprocess_result = preprocess_document(
            input_path=source_path,
            output_dir=str(entry_output_dir),
            display_name=source_filename,
            options=PdfPreprocessOptions(
                split_pdf_pages=split_pdf_pages,
                auto_rotate_pages=auto_rotate_pages,
            ),
        )
        for processed_file in preprocess_result.processed_files:
            expanded.append(
                {
                    "item_index": item_index,
                    "filename": processed_file.display_name,
                    "path": processed_file.processed_file,
                    "extraction_path": (
                        processed_file.original_file
                        if preprocess_result.was_split
                        else processed_file.processed_file
                    ),
                    "source_file": source_filename,
                    "page_number": processed_file.page_number,
                    "page_count": processed_file.page_count,
                    "rotation_applied": processed_file.rotation_applied,
                    "rotation_applied_degrees": processed_file.rotation_applied_degrees,
                }
            )
            item_index += 1
    return expanded


def _write_job_result(job_id: str, item_index: int, filename: str, payload: dict[str, Any]) -> str:
    target_dir = Path("artifacts") / "jobs" / job_id
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / _safe_result_filename(item_index, filename)
    file_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return str(file_path)


def _build_batch_result(filename: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
    upload_result = payload.get("upload_result", {}) if isinstance(payload, dict) else {}
    upload_message = upload_result.get("message", "") if isinstance(upload_result, dict) else ""
    success = bool(upload_result.get("success")) if isinstance(upload_result, dict) else False
    item_status = "completed" if success else "failed"
    result = {
        "filename": filename,
        "document_id": payload.get("document_id", ""),
        "status": item_status,
        "needs_review": bool(payload.get("needs_review", True)),
        "upload_message": upload_message,
        "extracted_fields": _compact_extracted_fields(payload),
    }
    return result, success, item_status


def _build_failed_batch_result(filename: str, exc: Exception) -> dict[str, Any]:
    return {
        "filename": filename,
        "document_id": "",
        "status": "failed",
        "needs_review": True,
        "upload_message": f"failed: {exc.__class__.__name__}",
        "extracted_fields": [],
    }


def _load_result_payload(path: str) -> dict[str, Any]:
    if not path:
        return {}
    result_path = Path(path)
    if not result_path.exists():
        return {}
    try:
        return json.loads(result_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _public_job_view_from_db(job: dict[str, Any], items: list[dict[str, Any]], include_results: bool) -> dict[str, Any]:
    completed = int(job.get("completed", 0) or 0)
    failed = int(job.get("failed", 0) or 0)
    successes = max(0, completed - failed)
    view = {
        "job_id": job["job_id"],
        "status": job["status"],
        "message": job.get("message", ""),
        "created_at": job["created_at"],
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"),
        "total": job["total"],
        "processed": completed,
        "successes": successes,
        "failures": failed,
    }
    if include_results:
        results: list[dict[str, Any]] = []
        for item in items:
            payload = _load_result_payload(item.get("result_json_path", ""))
            upload_result = payload.get("upload_result", {}) if isinstance(payload, dict) else {}
            upload_message = (
                upload_result.get("message", "")
                if isinstance(upload_result, dict)
                else item.get("status", "")
            )
            document_id = item.get("document_id", "") or payload.get("document_id", "")
            needs_review_value = item.get("needs_review")
            if needs_review_value is None:
                needs_review = bool(payload.get("needs_review", item.get("status") != "completed"))
            else:
                needs_review = bool(needs_review_value)
            results.append(
                {
                    "filename": item.get("filename", ""),
                    "document_id": document_id,
                    "status": item.get("status", ""),
                    "needs_review": needs_review,
                    "upload_message": upload_message,
                    "extracted_fields": _compact_extracted_fields(payload),
                }
            )
        view["results"] = results
    return view


def _run_batch_job(
    job_id: str,
    file_entries: list[dict[str, Any]],
    fields: str,
    dest: str,
    sheet: str,
    spreadsheet_id: str,
    profile: Optional[str],
    mode: str,
    output_format: str,
    column_map: dict[str, str],
    include_metadata: bool,
    include_page_context: bool,
    dry_run: str | bool | None,
    cleanup_temp_on_failure: bool,
) -> None:
    logger = logging.getLogger(__name__)
    db_update_job_status(job_id, status="running", started_at=_utc_now_iso())
    completed = 0
    failed = 0
    crashed = False
    cancelled = False
    try:
        for entry in file_entries:
            if db_is_job_cancel_requested(job_id) and completed < len(file_entries):
                cancelled = True
                break
            item_index = int(entry.get("item_index", 0))
            filename = entry.get("filename", "uploaded_file")
            path = entry.get("path", "")
            source_file = str(entry.get("source_file", filename))
            page_number_raw = entry.get("page_number")
            page_number = int(page_number_raw) if isinstance(page_number_raw, int) else None
            try:
                payload = _run_pipeline_for_path(
                    input_path=path,
                    extraction_input_path=str(entry.get("extraction_path", "")) or None,
                    fields=fields,
                    dest=dest,
                    sheet=sheet,
                    spreadsheet_id=spreadsheet_id,
                    profile=profile,
                    mode=mode,
                    output_format=output_format,
                    column_map=column_map,
                    include_metadata=include_metadata,
                    include_page_context=include_page_context,
                    dry_run=dry_run,
                    source_file_override=source_file if include_page_context else None,
                    page_number=page_number if include_page_context else None,
                    source_display_name=str(filename),
                )
                item, success, item_status = _build_batch_result(filename, payload)
                result_json_path = _write_job_result(job_id, item_index, filename, payload)
                db_update_job_item(
                    job_id=job_id,
                    item_index=item_index,
                    document_id=item.get("document_id", ""),
                    status=item_status,
                    needs_review=item.get("needs_review"),
                    result_json_path=result_json_path,
                )
            except Exception as exc:
                failed_item = _build_failed_batch_result(filename, exc)
                db_update_job_item(
                    job_id=job_id,
                    item_index=item_index,
                    document_id="",
                    status="failed",
                    needs_review=failed_item.get("needs_review", True),
                    result_json_path="",
                )
                success = False

            completed += 1
            if not success:
                failed += 1
            db_update_job_counts(job_id, completed=completed, failed=failed)

            if db_is_job_cancel_requested(job_id):
                cancelled = True
                break

        if cancelled:
            db_cancel_pending_job_items(job_id)
            db_update_job_status(
                job_id,
                status="cancelled",
                finished_at=_utc_now_iso(),
                message="Cancelled by user",
            )
        else:
            db_update_job_status(job_id, status="completed", finished_at=_utc_now_iso())
    except Exception:
        crashed = True
        db_update_job_counts(job_id, completed=completed, failed=failed)
        db_update_job_status(job_id, status="failed", finished_at=_utc_now_iso())
    finally:
        temp_dir = _job_tmp_dir(job_id)
        should_cleanup = (failed == 0 and not crashed) or cancelled
        if not should_cleanup and cleanup_temp_on_failure:
            should_cleanup = True
        if should_cleanup:
            _cleanup_job_temp_dir(job_id)
        elif temp_dir.exists():
            logger.info("Temp preprocessing artifacts kept at %s", str(temp_dir))


def _start_batch_job_worker(
    job_id: str,
    file_entries: list[dict[str, Any]],
    fields: str,
    dest: str,
    sheet: str,
    spreadsheet_id: str,
    profile: Optional[str],
    mode: str,
    output_format: str,
    column_map: dict[str, str],
    include_metadata: bool,
    include_page_context: bool,
    dry_run: str | bool | None,
    cleanup_temp_on_failure: bool,
) -> None:
    worker = threading.Thread(
        target=_run_batch_job,
        args=(
            job_id,
            file_entries,
            fields,
            dest,
            sheet,
            spreadsheet_id,
            profile,
            mode,
            output_format,
            column_map,
            include_metadata,
            include_page_context,
            dry_run,
            cleanup_temp_on_failure,
        ),
        daemon=True,
    )
    worker.start()


@app.get("/auth/google")
def auth_google(request: Request) -> RedirectResponse:
    try:
        flow = _build_google_oauth_flow()
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        prompt="consent",
        include_granted_scopes="true",
    )
    next_url = (request.query_params.get("next") or "").strip()
    request.session["google_oauth_state"] = state
    if next_url:
        request.session["google_oauth_next"] = next_url
    return RedirectResponse(url=authorization_url)


@app.get("/auth/google/callback")
def auth_google_callback(request: Request) -> RedirectResponse:
    session_state = request.session.get("google_oauth_state")
    callback_state = request.query_params.get("state")
    if not session_state or not callback_state or session_state != callback_state:
        raise HTTPException(status_code=400, detail="invalid oauth state")

    if request.query_params.get("error"):
        raise HTTPException(status_code=400, detail="google oauth error")

    try:
        flow = _build_google_oauth_flow(state=callback_state)
        flow.fetch_token(authorization_response=str(request.url))
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail="oauth token exchange failed") from exc

    creds = flow.credentials
    email = _fetch_google_user_email(creds.token or "")
    expiry = creds.expiry.isoformat() if creds.expiry else None
    scopes = list(creds.scopes) if creds.scopes else list(_GOOGLE_OAUTH_SCOPES)
    save_tokens(
        "local-dev",
        {
            "access_token": creds.token,
            "refresh_token": creds.refresh_token,
            "token_uri": creds.token_uri,
            "client_id": creds.client_id,
            "client_secret": creds.client_secret,
            "scopes": scopes,
            "expiry": expiry,
            "email": email,
        },
    )
    request.session.pop("google_oauth_state", None)
    next_url = request.session.pop("google_oauth_next", None) or _frontend_default_redirect()
    return RedirectResponse(url=str(next_url))


@app.get("/auth/status")
def auth_status() -> dict[str, Any]:
    data = load_tokens("local-dev")
    email = data.get("email") if isinstance(data, dict) else None
    if not isinstance(email, str) or not email.strip():
        email = None
    return {"connected": data is not None, "email": email}


@app.post("/auth/disconnect")
def auth_disconnect() -> dict[str, bool]:
    delete_tokens("local-dev")
    return {"ok": True}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/google_sheets/tabs")
def google_sheets_tabs(spreadsheet: str) -> dict[str, Any]:
    try:
        spreadsheet_id = _extract_spreadsheet_id(spreadsheet)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"message": str(exc)},
        ) from exc

    try:
        tabs = _fetch_google_sheet_tabs(spreadsheet_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Connect Google and make sure you have edit access to the spreadsheet.",
                "error": exc.__class__.__name__,
            },
        ) from exc

    return {
        "spreadsheet_id": spreadsheet_id,
        "tabs": tabs,
    }


@app.post("/jobs")
async def create_job(
    files: list[UploadFile] = File(...),
    fields: str = Form(...),
    dest: str = Form("google_sheets"),
    sheet: str = Form(...),
    spreadsheet_id: str = Form(""),
    spreadsheet: str = Form(""),
    profile: Optional[str] = Form(None),
    mode: str = Form("kv"),
    output_format: str = Form("wide"),
    column_map: str = Form(""),
    include_metadata: str | bool | None = Form(False),
    include_page_context: str | bool | None = Form(False),
    split_pdf_pages: str | bool | None = Form(False),
    auto_rotate_pages: str | bool | None = Form(False),
    dry_run: str | bool | None = Form(False),
    cleanup_temp_on_failure: str | bool | None = Form(False),
) -> JSONResponse:
    if dest != "google_sheets":
        return JSONResponse({"error": "only google_sheets is supported"}, status_code=400)
    if not files:
        return JSONResponse({"error": "no files provided"}, status_code=400)
    try:
        resolved_spreadsheet_id = _resolve_spreadsheet_id(spreadsheet_id, spreadsheet)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    try:
        parsed_output_format = _parse_output_format(output_format)
        parsed_column_map = _parse_column_map(column_map)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    job_id = str(uuid4())
    parsed_include_metadata = _parse_bool(include_metadata)
    parsed_include_page_context = _parse_bool(include_page_context)
    parsed_split_pdf_pages = _parse_bool(split_pdf_pages)
    parsed_auto_rotate_pages = _parse_bool(auto_rotate_pages)
    parsed_dry_run = _parse_bool(dry_run)
    parsed_cleanup_temp_on_failure = _parse_bool(cleanup_temp_on_failure)

    base_entries: list[dict[str, Any]] = []
    for index, upload in enumerate(files):
        base_entries.append(await _persist_upload_file_for_job(upload, job_id, index))

    try:
        file_entries = _preprocess_job_file_entries(
            job_id=job_id,
            file_entries=base_entries,
            split_pdf_pages=parsed_split_pdf_pages,
            auto_rotate_pages=parsed_auto_rotate_pages,
        )
    except Exception as exc:
        _cleanup_job_temp_dir(job_id)
        return JSONResponse({"error": f"failed to preprocess files: {exc}"}, status_code=400)

    if not file_entries:
        _cleanup_job_temp_dir(job_id)
        return JSONResponse({"error": "no processable files provided"}, status_code=400)

    created_at = _utc_now_iso()
    params_payload: dict[str, Any] = {
        "file_entries": file_entries,
        "fields": fields,
        "dest": dest,
        "sheet": sheet,
        "spreadsheet_id": resolved_spreadsheet_id,
        "profile": profile,
        "mode": mode,
        "output_format": parsed_output_format,
        "column_map": parsed_column_map,
        "include_metadata": parsed_include_metadata,
        "include_page_context": parsed_include_page_context,
        "split_pdf_pages": parsed_split_pdf_pages,
        "auto_rotate_pages": parsed_auto_rotate_pages,
        "dry_run": parsed_dry_run,
        "cleanup_temp_on_failure": parsed_cleanup_temp_on_failure,
        "temp_dir": str(_job_tmp_dir(job_id)),
    }
    db_create_job(
        job_id=job_id,
        created_at=created_at,
        total=len(file_entries),
        params=params_payload,
        file_entries=file_entries,
    )

    _start_batch_job_worker(
        job_id,
        file_entries,
        fields,
        dest,
        sheet,
        resolved_spreadsheet_id,
        profile,
        mode,
        parsed_output_format,
        parsed_column_map,
        parsed_include_metadata,
        parsed_include_page_context,
        parsed_dry_run,
        parsed_cleanup_temp_on_failure,
    )
    created = db_fetch_job(job_id)
    if not created:
        raise HTTPException(status_code=500, detail="failed to create job")
    return JSONResponse(
        _public_job_view_from_db(created["job"], created["items"], include_results=False),
        status_code=202,
    )


@app.get("/jobs")
def list_jobs() -> dict[str, Any]:
    recent = db_fetch_recent_jobs(limit=50)
    jobs = [_public_job_view_from_db(job, [], include_results=False) for job in recent]
    return {"jobs": jobs}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    fetched = db_fetch_job(job_id)
    if not fetched:
        raise HTTPException(status_code=404, detail="job not found")
    return _public_job_view_from_db(fetched["job"], fetched["items"], include_results=True)


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str) -> dict[str, Any]:
    outcome = db_request_job_cancel(job_id)
    if outcome == "not_found":
        raise HTTPException(status_code=404, detail="job not found")

    fetched = db_fetch_job(job_id)
    if not fetched:
        raise HTTPException(status_code=404, detail="job not found")

    return {
        "ok": outcome == "cancel_requested",
        "outcome": outcome,
        "job": _public_job_view_from_db(fetched["job"], fetched["items"], include_results=True),
    }


@app.post("/jobs/{job_id}/cleanup_temp")
def cleanup_job_temp(job_id: str, request: Request) -> dict[str, Any]:
    _assert_local_request(request)
    removed = _cleanup_job_temp_dir(job_id)
    return {
        "ok": True,
        "removed": removed,
        "path": str(_job_tmp_dir(job_id)),
    }


@app.get("/runs", response_class=HTMLResponse)
def recent_runs_page() -> str:
    return """
<!doctype html>
<html>
  <head>
    <title>Recent Runs</title>
    <style>
      body { font-family: "Avenir Next", "Segoe UI", sans-serif; margin: 24px; background: #f5f5f4; }
      .wrap { max-width: 1000px; margin: 0 auto; background: #fff; border: 1px solid #e2e2de; border-radius: 10px; padding: 18px; }
      table { width: 100%; border-collapse: collapse; margin-top: 12px; }
      th, td { border-bottom: 1px solid #e5e7eb; padding: 8px 6px; text-align: left; }
      th { color: #6b7280; }
      .muted { color: #6b7280; }
      a { color: #0b6b63; text-decoration: none; }
    </style>
  </head>
  <body>
    <div class="wrap">
      <h1>Recent Runs</h1>
      <div class="muted"><a href="/">Back to app</a></div>
      <table>
        <thead>
          <tr>
            <th>Job ID</th>
            <th>Status</th>
            <th>Created</th>
            <th>Progress</th>
            <th>Failures</th>
          </tr>
        </thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
    <script>
      const rows = document.getElementById("rows");
      async function load() {
        const res = await fetch("/jobs");
        const json = await res.json();
        const jobs = Array.isArray(json.jobs) ? json.jobs : [];
        rows.innerHTML = "";
        jobs.forEach((job) => {
          const tr = document.createElement("tr");
          const progress = `${job.processed || 0}/${job.total || 0}`;
          tr.innerHTML = `
            <td><a href="#" data-job="${job.job_id}">${job.job_id}</a></td>
            <td>${job.status || ""}</td>
            <td class="muted">${job.created_at || ""}</td>
            <td>${progress}</td>
            <td>${job.failures || 0}</td>
          `;
          rows.appendChild(tr);
        });
      }
      setInterval(load, 2000);
      load();
    </script>
  </body>
</html>
"""


@app.get("/profiles")
def profiles_index(request: Request) -> dict:
    _assert_local_request(request)
    return {"profiles": list_profiles()}


@app.get("/profiles/{name}")
def profile_detail(name: str, request: Request) -> dict:
    _assert_local_request(request)
    try:
        return get_profile_mappings(name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/profiles/{name}/mappings")
def profile_upsert_mapping(name: str, payload: MappingUpsertPayload, request: Request) -> dict:
    _assert_local_request(request)
    try:
        updated = upsert_profile_mappings(
            profile_name=name,
            field_name=payload.field_name,
            aliases=payload.aliases,
            pattern=payload.pattern,
        )
        return {"ok": True, "profile": updated}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/profiles/{name}/mappings/preview")
def profile_preview_mapping(
    name: str,
    payload: MappingPreviewPayload,
    request: Request,
) -> dict:
    _assert_local_request(request)
    try:
        profile_hints = load_profile(name) or {}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    field_name = payload.field_name.strip()
    if not field_name:
        raise HTTPException(status_code=400, detail="field_name is required")

    extracted_text = ""
    try:
        extracted_text = _resolve_preview_text(payload)
    except KeyError:
        raise HTTPException(status_code=404, detail=_PREVIEW_CONTEXT_EXPIRED_MSG)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    profile_aliases = profile_hints.get("aliases", {}) if isinstance(profile_hints, dict) else {}
    profile_patterns = profile_hints.get("patterns", {}) if isinstance(profile_hints, dict) else {}

    merged_aliases: list[str] = []
    seen_aliases: set[str] = set()
    existing_aliases = profile_aliases.get(field_name, []) if isinstance(profile_aliases, dict) else []
    incoming_aliases = payload.aliases or []
    for alias in list(existing_aliases) + list(incoming_aliases):
        if isinstance(alias, str):
            cleaned = alias.strip()
            if cleaned and cleaned not in seen_aliases:
                seen_aliases.add(cleaned)
                merged_aliases.append(cleaned)

    base_pattern = ""
    if isinstance(profile_patterns, dict):
        base_pattern_value = profile_patterns.get(field_name)
        if isinstance(base_pattern_value, str):
            base_pattern = base_pattern_value
    merged_pattern = (payload.pattern or "").strip() or base_pattern

    try:
        return _preview_mapping_match(
            extracted_text=extracted_text,
            field_name=field_name,
            aliases=merged_aliases,
            pattern=merged_pattern,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/", response_class=HTMLResponse)
@app.get("/legacy", response_class=HTMLResponse)
def index(request: Request) -> str:
    if request.url.path == "/":
        frontend_html = _frontend_index_html()
        if frontend_html is not None:
            return frontend_html
    return """
<!doctype html>
<html>
  <head>
    <title>Intelligent Billing System</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="stylesheet" href="/static/styles.css">
  </head>
  <body>
    <header class="topbar">
      <div class="topbar-inner">
        <div>
          <div class="brand">Intelligent Billing System</div>
          <a class="subtle-link" href="/runs">Recent runs</a>
        </div>
        <div class="status-badge">Local / Dev</div>
      </div>
    </header>
    <main class="container">
      <div class="layout-grid">
      <div class="card">
        <div class="card-header">
          <h2>Run Configuration</h2>
          <p class="muted">Workflow: Upload -> Configure -> Destination -> Run</p>
        </div>
        <div class="notice">Profile editor is dev-only and local-only (127.0.0.1 / ::1).</div>
        <form id="run-form" enctype="multipart/form-data" class="workflow-form">
          <section class="section-block">
            <h3>1. Upload</h3>
            <div class="form-grid two">
              <label class="field-label">Run type
                <select name="run_type" id="run-type">
                  <option value="single" selected>Single</option>
                  <option value="batch">Batch</option>
                </select>
              </label>
              <label class="field-label">File(s)
                <input type="file" id="file-input" name="file" required>
              </label>
            </div>
          </section>

          <section class="section-block">
            <h3>2. Fields</h3>
            <label class="field-label">Fields (comma-separated)
              <input
                type="text"
                name="fields"
                value="date,time,inventory_account,service_order_number"
                placeholder="date,time,inventory_account,service_order_number"
                required
              >
            </label>
            <p class="helper">Use field names separated by commas. If no column mapping is set, this order becomes wide-column order.</p>
          </section>

          <section class="section-block">
            <h3>3. Destination</h3>
            <label class="field-label">Destination type
              <select name="dest" id="dest-type">
                <option value="google_sheets">google_sheets</option>
              </select>
            </label>
            <div class="field-label">
              <div id="google-connection-status" class="helper">Google: Checking connection...</div>
              <div class="button-row" style="margin-top:8px;">
                <button type="button" id="google-connect-btn" class="secondary">Connect Google</button>
                <button type="button" id="google-disconnect-btn" class="secondary" style="display:none;">Disconnect</button>
              </div>
              <div id="google-connect-warning" class="inline-error" style="display:none; margin-top:8px;">Connect Google to append to Sheets</div>
            </div>
            <div id="destination-google">
              <label class="field-label">Google Sheet link
                <input type="text" id="spreadsheet-input" name="spreadsheet" placeholder="https://docs.google.com/spreadsheets/d/...">
              </label>
              <div id="tabs-loading" class="helper" style="display:none;">Loading tabs...</div>
              <div id="tabs-error" class="inline-error" style="display:none;"></div>
              <input type="hidden" id="spreadsheet-id" name="spreadsheet_id" value="">
              <label class="field-label">Sheet/Tab
                <select id="sheet-select" name="sheet" required>
                  <option value="Thursday">Thursday</option>
                </select>
              </label>
            </div>
          </section>

          <section class="section-block">
            <h3>4. Options</h3>
            <div class="form-grid two">
              <label class="field-label">Profile (optional)
                <input type="text" name="profile" value="ups" placeholder="ups">
              </label>
              <label class="field-label">Mode
                <select name="mode">
                  <option value="kv">kv</option>
                  <option value="wide">wide</option>
                </select>
              </label>
              <label class="field-label">Output format
                <select name="output_format" id="output-format-select">
                  <option value="wide" selected>wide</option>
                  <option value="long">long (debug)</option>
                </select>
              </label>
              <label class="field-label">Include metadata
                <select name="include_metadata">
                  <option value="false" selected>false</option>
                  <option value="true">true</option>
                </select>
              </label>
            </div>
            <div id="column-map-wrap">
              <label class="field-label">Column mapping (JSON)
                <input
                  type="text"
                  id="column-map-input"
                  name="column_map"
                  placeholder='{"date":"A","time":"B","inventory_account":"C","service_order_number":"D"}'
                >
              </label>
              <p class="helper">Optional mapping of field name to target column letter.</p>
              <div id="column-map-error" class="inline-error" style="display:none;"></div>
            </div>
            <label class="field-label">Dry run
              <select name="dry_run">
                <option value="true" selected>true</option>
                <option value="false">false</option>
              </select>
            </label>
            <label class="checkbox-label">
              <input type="checkbox" id="split-pdf-pages" name="split_pdf_pages" value="true">
              Split PDF pages
            </label>
            <label class="checkbox-label">
              <input type="checkbox" id="include-page-context" name="include_page_context" value="true">
              Include page context in wide output
            </label>
            <label class="checkbox-label">
              <input type="checkbox" id="cleanup-temp-on-failure" name="cleanup_temp_on_failure" value="true">
              Cleanup temp files on failure (dev)
            </label>
          </section>

          <section class="section-block">
            <h3>5. Run</h3>
            <div class="button-row">
              <button type="submit" id="run-btn">Run</button>
              <button type="button" id="rerun-btn" class="secondary">Re-run</button>
            </div>
          </section>
        </form>
      </div>

      <div class="card">
        <div class="card-header">
          <h2>Results</h2>
          <p class="muted">Summary first, then tables and details.</p>
        </div>
        <div class="chip-row">
          <span id="needs-review" class="chip chip-neutral">Needs review: --</span>
          <span id="upload-message" class="chip chip-neutral">Upload: (none)</span>
          <span id="batch-status-chip" class="chip chip-neutral">Batch: idle</span>
          <span id="batch-counts-chip" class="chip chip-neutral">Successes/Failures: 0/0</span>
        </div>
        <table id="fields-table">
          <thead>
            <tr>
              <th>Field</th>
              <th>Value</th>
              <th>Confidence</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
        <div id="batch-progress-wrap" class="progress-wrap" style="display:none;">
          <div id="batch-progress-text" class="muted"></div>
          <div class="progress-bar">
            <div id="batch-progress-fill" class="progress-fill"></div>
          </div>
        </div>
        <div id="batch-summary" class="muted" style="display:none; margin-top:8px;"></div>
        <table id="batch-table" style="display:none;">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Status</th>
              <th>Extracted fields</th>
              <th>Upload</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>

        <div id="missing-tools" class="missing-tools" style="display:none;">
          <h3 style="margin:0 0 8px 0;">Fix missing fields</h3>
          <div id="missing-tools-note" class="muted helper"></div>
          <div id="missing-tools-list"></div>
        </div>

        <details id="single-details" class="accordion">
          <summary>Details</summary>
          <div class="accordion-body">
            <div><strong>Overall confidence:</strong> <span id="overall-confidence" class="muted">-</span></div>
            <table id="evidence-table">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody></tbody>
            </table>
          </div>
        </details>

        <details class="accordion">
          <summary>Advanced JSON</summary>
          <div class="accordion-body">
            <pre id="response">{}</pre>
          </div>
        </details>
      </div>
      </div>
    </main>
    <script>
      const form = document.getElementById("run-form");
      const output = document.getElementById("response");
      const needsReview = document.getElementById("needs-review");
      const uploadMessage = document.getElementById("upload-message");
      const batchStatusChip = document.getElementById("batch-status-chip");
      const batchCountsChip = document.getElementById("batch-counts-chip");
      const runType = document.getElementById("run-type");
      const destType = document.getElementById("dest-type");
      const destinationGoogle = document.getElementById("destination-google");
      const googleConnectionStatus = document.getElementById("google-connection-status");
      const googleConnectBtn = document.getElementById("google-connect-btn");
      const googleDisconnectBtn = document.getElementById("google-disconnect-btn");
      const googleConnectWarning = document.getElementById("google-connect-warning");
      const fileInput = document.getElementById("file-input");
      const spreadsheetInput = document.getElementById("spreadsheet-input");
      const spreadsheetIdInput = document.getElementById("spreadsheet-id");
      const sheetSelect = document.getElementById("sheet-select");
      const tabsLoading = document.getElementById("tabs-loading");
      const tabsError = document.getElementById("tabs-error");
      const outputFormatSelect = document.getElementById("output-format-select");
      const columnMapWrap = document.getElementById("column-map-wrap");
      const columnMapInput = document.getElementById("column-map-input");
      const columnMapError = document.getElementById("column-map-error");
      const fieldsTable = document.getElementById("fields-table");
      const fieldsTableBody = document.querySelector("#fields-table tbody");
      const evidenceTableBody = document.querySelector("#evidence-table tbody");
      const batchProgressWrap = document.getElementById("batch-progress-wrap");
      const batchProgressText = document.getElementById("batch-progress-text");
      const batchProgressFill = document.getElementById("batch-progress-fill");
      const batchSummary = document.getElementById("batch-summary");
      const batchTable = document.getElementById("batch-table");
      const batchTableBody = document.querySelector("#batch-table tbody");
      const overallConfidence = document.getElementById("overall-confidence");
      const singleDetails = document.getElementById("single-details");
      const missingTools = document.getElementById("missing-tools");
      const missingToolsNote = document.getElementById("missing-tools-note");
      const missingToolsList = document.getElementById("missing-tools-list");
      const runBtn = document.getElementById("run-btn");
      const rerunBtn = document.getElementById("rerun-btn");
      let lastRunId = "";
      let lastRunPayload = null;
      let googleConnected = false;

      function clearTables() {
        fieldsTableBody.innerHTML = "";
        evidenceTableBody.innerHTML = "";
        batchTableBody.innerHTML = "";
        missingToolsList.innerHTML = "";
      }

      function sleep(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
      }

      function textCell(value, className) {
        const td = document.createElement("td");
        td.textContent = value;
        if (className) {
          td.className = className;
        }
        return td;
      }

      function isBatchMode() {
        return runType.value === "batch";
      }

      function setChip(element, text, level) {
        element.textContent = text;
        element.className = `chip chip-${level}`;
      }

      function validateColumnMap() {
        const outputFormat = outputFormatSelect.value;
        const raw = (columnMapInput.value || "").trim();
        if (outputFormat !== "wide" || !raw) {
          columnMapError.style.display = "none";
          columnMapError.textContent = "";
          return true;
        }
        try {
          const payload = JSON.parse(raw);
          if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
            throw new Error("Column mapping must be a JSON object.");
          }
          const letterPattern = /^[A-Za-z]+$/;
          for (const [fieldName, column] of Object.entries(payload)) {
            if (!fieldName || !fieldName.trim()) {
              throw new Error("Column mapping keys must be field names.");
            }
            if (typeof column !== "string" || !letterPattern.test(column.trim())) {
              throw new Error(`Invalid column for "${fieldName}". Use letters like A or AA.`);
            }
          }
          columnMapError.style.display = "none";
          columnMapError.textContent = "";
          return true;
        } catch (error) {
          columnMapError.style.display = "block";
          columnMapError.textContent = error.message || "Invalid JSON mapping.";
          return false;
        }
      }

      function syncSubmitState() {
        const isValid = validateColumnMap();
        const loading = runBtn.dataset.loading === "1";
        const requiresGoogle = destType.value === "google_sheets";
        const blockedByGoogle = requiresGoogle && !googleConnected;
        googleConnectWarning.style.display = blockedByGoogle ? "block" : "none";
        runBtn.disabled = loading || !isValid || blockedByGoogle;
        rerunBtn.disabled = loading || !isValid || blockedByGoogle;
      }

      function syncRunTypeUI() {
        const batch = isBatchMode();
        fileInput.multiple = batch;
        runBtn.textContent = batch ? "Start batch" : "Run";
      }

      function syncDestinationUI() {
        const isGoogleSheets = destType.value === "google_sheets";
        destinationGoogle.style.display = isGoogleSheets ? "" : "none";
        googleConnectionStatus.style.display = isGoogleSheets ? "" : "none";
        googleConnectBtn.style.display = isGoogleSheets && !googleConnected ? "" : "none";
        googleDisconnectBtn.style.display = isGoogleSheets && googleConnected ? "" : "none";
      }

      function syncOutputFormatUI() {
        const isWide = outputFormatSelect.value === "wide";
        columnMapWrap.style.display = isWide ? "" : "none";
        if (!isWide) {
          columnMapError.style.display = "none";
          columnMapError.textContent = "";
        }
      }

      function setRunningState(isRunning) {
        runBtn.dataset.loading = isRunning ? "1" : "0";
        runBtn.classList.toggle("is-loading", isRunning);
        rerunBtn.classList.toggle("is-loading", isRunning);
        if (isRunning) {
          runBtn.textContent = isBatchMode() ? "Starting..." : "Running...";
          rerunBtn.textContent = "Working...";
        } else {
          rerunBtn.textContent = "Re-run";
          syncRunTypeUI();
        }
        syncSubmitState();
      }

      function renderGoogleConnectionState() {
        if (googleConnected) {
          googleConnectionStatus.textContent = "Google: Connected";
          googleConnectionStatus.textContent = googleConnectionStatus.textContent + (googleConnectionStatus.dataset.email ? ` as ${googleConnectionStatus.dataset.email}` : "");
          googleConnectBtn.style.display = "none";
          googleDisconnectBtn.style.display = "";
        } else {
          googleConnectionStatus.textContent = "Google: Not connected";
          googleConnectBtn.style.display = "";
          googleDisconnectBtn.style.display = "none";
        }
        syncDestinationUI();
        syncSubmitState();
      }

      async function refreshGoogleConnectionStatus() {
        try {
          const response = await fetch("/auth/status");
          const payload = await response.json();
          if (!response.ok) {
            throw new Error("status error");
          }
          googleConnected = !!payload.connected;
          const email = typeof payload.email === "string" ? payload.email.trim() : "";
          googleConnectionStatus.dataset.email = email;
        } catch (error) {
          googleConnected = false;
          googleConnectionStatus.dataset.email = "";
        }
        renderGoogleConnectionState();
      }

      function setSheetTabs(tabs) {
        const previous = sheetSelect.value;
        sheetSelect.innerHTML = "";
        const values = Array.isArray(tabs) ? tabs : [];
        if (values.length === 0) {
          const option = document.createElement("option");
          option.value = "";
          option.textContent = "(no tabs found)";
          sheetSelect.appendChild(option);
          return;
        }
        values.forEach((tab) => {
          const option = document.createElement("option");
          option.value = tab;
          option.textContent = tab;
          sheetSelect.appendChild(option);
        });
        if (previous && values.includes(previous)) {
          sheetSelect.value = previous;
        } else {
          sheetSelect.value = values[0];
        }
      }

      function showTabsError(detail) {
        let message = "Unable to fetch tabs.";
        if (typeof detail === "string" && detail) {
          message = detail;
        } else if (detail && typeof detail.message === "string") {
          message = detail.message;
        }
        const serviceEmail = detail && typeof detail.service_account_email === "string"
          ? detail.service_account_email
          : "";
        if (serviceEmail) {
          message += ` Share the sheet with service account: ${serviceEmail}`;
        }
        tabsError.textContent = message;
        tabsError.style.display = "block";
      }

      async function fetchTabsForSpreadsheet() {
        const spreadsheetRaw = (spreadsheetInput.value || "").trim();
        tabsError.style.display = "none";
        tabsError.textContent = "";
        spreadsheetIdInput.value = "";
        if (!spreadsheetRaw) {
          return;
        }

        tabsLoading.style.display = "block";
        try {
          const url = `/google_sheets/tabs?spreadsheet=${encodeURIComponent(spreadsheetRaw)}`;
          const res = await fetch(url);
          const json = await res.json();
          if (!res.ok) {
            throw json.detail || json.error || "unable to fetch tabs";
          }
          spreadsheetIdInput.value = json.spreadsheet_id || "";
          setSheetTabs(Array.isArray(json.tabs) ? json.tabs : []);
        } catch (error) {
          if (typeof error === "string") {
            showTabsError(error);
          } else {
            showTabsError(error || {});
          }
        } finally {
          tabsLoading.style.display = "none";
        }
      }

      function renderMissingEditor(fields) {
        const missing = fields.filter((field) => !field.value);
        if (missing.length === 0) {
          missingTools.style.display = "none";
          return;
        }

        missingTools.style.display = "block";
        missingToolsList.innerHTML = "";
        const profileName = (form.elements["profile"].value || "").trim();
        if (!profileName) {
          missingToolsNote.textContent = "Set a profile name before saving mappings.";
        } else {
          missingToolsNote.textContent = `Saving writes aliases/patterns to profiles/${profileName}.yaml only.`;
        }

        missing.forEach((field) => {
          const row = document.createElement("div");
          row.className = "mapping-row";

          const heading = document.createElement("div");
          heading.innerHTML = `<strong>${field.field_name}</strong>`;
          row.appendChild(heading);

          const aliasLabel = document.createElement("label");
          aliasLabel.textContent = "Alias (or comma-separated aliases)";
          const aliasInput = document.createElement("input");
          aliasInput.type = "text";
          aliasInput.placeholder = "e.g. Customer Name";
          aliasLabel.appendChild(aliasInput);
          row.appendChild(aliasLabel);

          const patternLabel = document.createElement("label");
          patternLabel.textContent = "Pattern (regex)";
          const patternInput = document.createElement("input");
          patternInput.type = "text";
          patternInput.placeholder = "e.g. (?i)Customer\\s*Name\\s*:\\s*(.+)";
          patternLabel.appendChild(patternInput);
          row.appendChild(patternLabel);

          const saveBtn = document.createElement("button");
          saveBtn.type = "button";
          saveBtn.textContent = "Save mapping";
          saveBtn.disabled = true;

          const previewBtn = document.createElement("button");
          previewBtn.type = "button";
          previewBtn.textContent = "Preview";
          previewBtn.className = "secondary";

          const status = document.createElement("div");
          status.className = "status muted";

          const previewStatus = document.createElement("div");
          previewStatus.className = "status muted";

          function lockUntilPreview() {
            saveBtn.disabled = true;
            previewStatus.textContent = "";
          }

          aliasInput.addEventListener("input", lockUntilPreview);
          patternInput.addEventListener("input", lockUntilPreview);

          previewBtn.addEventListener("click", async () => {
            const activeProfile = (form.elements["profile"].value || "").trim();
            if (!activeProfile) {
              previewStatus.className = "status error";
              previewStatus.textContent = "Profile is required to preview mappings.";
              return;
            }

            const aliases = aliasInput.value
              .split(",")
              .map((item) => item.trim())
              .filter((item) => item.length > 0);
            const pattern = patternInput.value.trim();

            const payload = { field_name: field.field_name };
            if (aliases.length) {
              payload.aliases = aliases;
            }
            if (pattern) {
              payload.pattern = pattern;
            }
            if (lastRunPayload && lastRunPayload.extracted_text && lastRunPayload.extracted_text.text) {
              payload.extracted_text = lastRunPayload.extracted_text.text;
            } else if (lastRunId) {
              payload.run_id = lastRunId;
            } else {
              previewStatus.className = "status error";
              previewStatus.textContent = "No run context found. Run extraction first.";
              return;
            }

            previewBtn.disabled = true;
            previewStatus.className = "status muted";
            previewStatus.textContent = "Previewing...";

            try {
              const res = await fetch(`/profiles/${encodeURIComponent(activeProfile)}/mappings/preview`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
              });
              const json = await res.json();
              if (!res.ok) {
                throw new Error(json.detail || "preview failed");
              }
              if (!json.value) {
                saveBtn.disabled = true;
                previewStatus.className = "status error";
                previewStatus.textContent = "No match found. Refine alias/pattern and preview again.";
              } else {
                saveBtn.disabled = false;
                previewStatus.className = "status ok";
                previewStatus.textContent = `Matched by ${json.matched_by}: ${json.value} | evidence: ${json.evidence}`;
              }
            } catch (error) {
              saveBtn.disabled = true;
              previewStatus.className = "status error";
              previewStatus.textContent = `Error: ${error.message}`;
            } finally {
              previewBtn.disabled = false;
            }
          });

          saveBtn.addEventListener("click", async () => {
            const activeProfile = (form.elements["profile"].value || "").trim();
            if (!activeProfile) {
              status.className = "status error";
              status.textContent = "Profile is required to save mappings.";
              return;
            }

            const aliases = aliasInput.value
              .split(",")
              .map((item) => item.trim())
              .filter((item) => item.length > 0);
            const pattern = patternInput.value.trim();

            if (!aliases.length && !pattern) {
              status.className = "status error";
              status.textContent = "Provide alias and/or pattern.";
              return;
            }

            saveBtn.disabled = true;
            status.className = "status muted";
            status.textContent = "Saving...";

            const payload = { field_name: field.field_name };
            if (aliases.length) {
              payload.aliases = aliases;
            }
            if (pattern) {
              payload.pattern = pattern;
            }

            try {
              const res = await fetch(`/profiles/${encodeURIComponent(activeProfile)}/mappings`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
              });
              const json = await res.json();
              if (!res.ok) {
                throw new Error(json.detail || "failed to save mapping");
              }
              status.className = "status ok";
              status.textContent = "Saved. Click Re-run to apply.";
            } catch (error) {
              status.className = "status error";
              status.textContent = `Error: ${error.message}`;
            } finally {
              saveBtn.disabled = false;
            }
          });

          const buttonRow = document.createElement("div");
          buttonRow.className = "button-row";
          buttonRow.appendChild(previewBtn);
          buttonRow.appendChild(saveBtn);
          row.appendChild(buttonRow);
          row.appendChild(previewStatus);
          row.appendChild(status);
          missingToolsList.appendChild(row);
        });
      }

      function renderSingleResults(data) {
        clearTables();
        fieldsTable.style.display = "";
        singleDetails.style.display = "";
        batchProgressWrap.style.display = "none";
        batchSummary.style.display = "none";
        batchTable.style.display = "none";
        setChip(
          needsReview,
          `Needs review: ${data.needs_review ? "Yes" : "No"}`,
          data.needs_review ? "warn" : "success",
        );
        const uploadText = data.upload_result && data.upload_result.message
          ? `Upload: ${data.upload_result.message}`
          : "Upload: (none)";
        setChip(uploadMessage, uploadText, uploadText.includes("failed") ? "warn" : "success");
        setChip(batchStatusChip, "Batch: idle", "neutral");
        setChip(batchCountsChip, "Successes/Failures: 0/0", "neutral");

        const fields = data.extraction_result && data.extraction_result.fields
          ? data.extraction_result.fields
          : [];

        fields.forEach((field) => {
          const row = document.createElement("tr");
          const value = field.value && field.value.length > 0 ? field.value : "(missing)";
          const valueClass = field.value && field.value.length > 0 ? "" : "missing";
          row.appendChild(textCell(field.field_name || "", ""));
          row.appendChild(textCell(value, valueClass));
          row.appendChild(textCell((field.confidence ?? "").toString(), "muted"));
          fieldsTableBody.appendChild(row);

          const evRow = document.createElement("tr");
          evRow.appendChild(textCell(field.field_name || "", ""));
          evRow.appendChild(textCell(field.evidence || "", "muted"));
          evidenceTableBody.appendChild(evRow);
        });

        const overall = data.extraction_result ? data.extraction_result.overall_confidence : null;
        overallConfidence.textContent = overall === null || overall === undefined ? "-" : overall.toString();

        renderMissingEditor(fields);
      }

      function renderBatchResults(data) {
        clearTables();
        missingTools.style.display = "none";
        fieldsTable.style.display = "none";
        singleDetails.style.display = "none";
        batchProgressWrap.style.display = "";
        batchSummary.style.display = "";
        batchTable.style.display = "";

        const results = Array.isArray(data.results) ? data.results : [];
        const total = typeof data.total === "number" ? data.total : results.length;
        const processed = typeof data.processed === "number" ? data.processed : results.length;
        const successes = typeof data.successes === "number" ? data.successes : 0;
        const failures = typeof data.failures === "number" ? data.failures : 0;
        const anyNeedsReview = results.some((item) => !!item.needs_review);
        const status = data.status || "completed";
        const percent = total > 0 ? Math.round((processed / total) * 100) : 0;

        setChip(
          needsReview,
          `Needs review: ${anyNeedsReview ? "Yes" : "No"}`,
          anyNeedsReview ? "warn" : "success",
        );
        setChip(
          uploadMessage,
          status === "completed"
            ? `Upload: batch complete (${successes}/${total})`
            : `Upload: ${status}`,
          status === "failed" ? "warn" : "neutral",
        );
        setChip(batchStatusChip, `Batch: ${status}`, status === "completed" ? "success" : "neutral");
        setChip(
          batchCountsChip,
          `Successes/Failures: ${successes}/${failures}`,
          failures > 0 ? "warn" : "success",
        );
        batchProgressText.textContent = `Job ${data.job_id || ""} | ${processed}/${total} (${percent}%)`;
        batchProgressFill.style.width = `${percent}%`;
        batchSummary.textContent = `Status=${status} | processed=${processed}/${total}`;
        overallConfidence.textContent = "-";

        results.forEach((item) => {
          const row = document.createElement("tr");
          const extracted = Array.isArray(item.extracted_fields) ? item.extracted_fields : [];
          const statusText = item.needs_review ? "Needs review" : "OK";
          row.appendChild(textCell(item.filename || "", ""));
          row.appendChild(textCell(statusText, item.needs_review ? "missing" : "ok"));
          row.appendChild(textCell(String(extracted.length), "muted"));
          row.appendChild(textCell(item.upload_message || "", "muted"));
          batchTableBody.appendChild(row);
        });
      }

      async function pollJobUntilDone(jobId) {
        while (true) {
          const res = await fetch(`/jobs/${encodeURIComponent(jobId)}`);
          const json = await res.json();
          if (!res.ok) {
            throw new Error(json.error || json.detail || "job polling failed");
          }
          output.textContent = JSON.stringify(json, null, 2);
          renderBatchResults(json);
          if (json.status === "completed" || json.status === "failed") {
            return;
          }
          await sleep(1000);
        }
      }

      async function executeRun() {
        if (!validateColumnMap()) {
          syncSubmitState();
          return;
        }

        output.textContent = "Running...";
        setChip(needsReview, "Needs review: Running...", "neutral");
        setChip(uploadMessage, "Upload: pending", "neutral");
        setChip(batchStatusChip, "Batch: pending", "neutral");
        clearTables();
        missingTools.style.display = "none";
        setRunningState(true);

        try {
          const batch = isBatchMode();
          if (!fileInput.files || fileInput.files.length === 0) {
            throw new Error("Choose at least one file.");
          }

          const data = new FormData();
          data.append("fields", form.elements["fields"].value);
          data.append("dest", destType.value);
          data.append("sheet", sheetSelect.value);
          data.append("spreadsheet", spreadsheetInput.value || "");
          data.append("spreadsheet_id", spreadsheetIdInput.value || "");
          data.append("profile", form.elements["profile"].value);
          data.append("mode", form.elements["mode"].value);
          data.append("output_format", form.elements["output_format"].value);
          data.append("column_map", form.elements["column_map"].value || "");
          data.append("include_metadata", form.elements["include_metadata"].value);
          data.append("dry_run", form.elements["dry_run"].value);
          data.append("split_pdf_pages", form.elements["split_pdf_pages"].checked ? "true" : "false");
          data.append("include_page_context", form.elements["include_page_context"].checked ? "true" : "false");
          data.append("cleanup_temp_on_failure", form.elements["cleanup_temp_on_failure"].checked ? "true" : "false");

          if (batch) {
            Array.from(fileInput.files).forEach((file) => {
              data.append("files", file);
            });
          } else {
            data.append("file", fileInput.files[0]);
          }

          const endpoint = batch ? "/jobs" : "/run";
          const res = await fetch(endpoint, { method: "POST", body: data });
          const json = await res.json();
          if (!res.ok) {
            throw new Error(json.error || json.detail || "request failed");
          }

          const isJobResponse = !!json.job_id && typeof json.total === "number";
          if (batch || isJobResponse) {
            lastRunId = "";
            lastRunPayload = null;
            output.textContent = JSON.stringify(json, null, 2);
            renderBatchResults(json);
            if (!json.job_id) {
              throw new Error("job_id missing from response");
            }
            await pollJobUntilDone(json.job_id);
          } else {
            lastRunPayload = json;
            const notes = typeof json.notes === "string" ? json.notes : "";
            const runIdMatch = notes.match(/run_id=([A-Za-z0-9-]+)/);
            lastRunId = runIdMatch ? runIdMatch[1] : "";
            output.textContent = JSON.stringify(json, null, 2);
            renderSingleResults(json);
          }
        } catch (error) {
          lastRunId = "";
          lastRunPayload = null;
          output.textContent = JSON.stringify({ error: error.message }, null, 2);
          setChip(needsReview, "Needs review: Yes", "warn");
          setChip(uploadMessage, "Upload: failed", "warn");
          setChip(batchStatusChip, "Batch: failed", "warn");
        } finally {
          setRunningState(false);
        }
      }

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        await executeRun();
      });

      rerunBtn.addEventListener("click", async () => {
        await executeRun();
      });

      googleConnectBtn.addEventListener("click", () => {
        window.location.href = "/auth/google";
      });

      googleDisconnectBtn.addEventListener("click", async () => {
        googleDisconnectBtn.disabled = true;
        try {
          await fetch("/auth/disconnect", { method: "POST" });
        } finally {
          googleDisconnectBtn.disabled = false;
        }
        await refreshGoogleConnectionStatus();
      });

      runType.addEventListener("change", () => {
        syncRunTypeUI();
        syncSubmitState();
      });
      destType.addEventListener("change", syncDestinationUI);
      outputFormatSelect.addEventListener("change", () => {
        syncOutputFormatUI();
        syncSubmitState();
      });
      columnMapInput.addEventListener("input", syncSubmitState);
      spreadsheetInput.addEventListener("change", fetchTabsForSpreadsheet);
      spreadsheetInput.addEventListener("blur", fetchTabsForSpreadsheet);
      syncRunTypeUI();
      syncDestinationUI();
      syncOutputFormatUI();
      syncSubmitState();
      refreshGoogleConnectionStatus();
    </script>
  </body>
</html>
"""


@app.post("/run")
async def run(
    file: UploadFile = File(...),
    fields: str = Form(...),
    dest: str = Form("google_sheets"),
    sheet: str = Form(...),
    spreadsheet_id: str = Form(""),
    spreadsheet: str = Form(""),
    profile: Optional[str] = Form(None),
    mode: str = Form("kv"),
    output_format: str = Form("wide"),
    column_map: str = Form(""),
    include_metadata: str | bool | None = Form(False),
    include_page_context: str | bool | None = Form(False),
    split_pdf_pages: str | bool | None = Form(False),
    auto_rotate_pages: str | bool | None = Form(False),
    dry_run: str | bool | None = Form(False),
    cleanup_temp_on_failure: str | bool | None = Form(False),
) -> JSONResponse:
    if dest != "google_sheets":
        return JSONResponse({"error": "only google_sheets is supported"}, status_code=400)
    if load_tokens("local-dev") is None and not _allow_service_account_fallback():
        return JSONResponse(
            {"error": "Google Sheets not connected. Click 'Connect Google' first."},
            status_code=400,
        )
    try:
        resolved_spreadsheet_id = _resolve_spreadsheet_id(spreadsheet_id, spreadsheet)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    try:
        parsed_output_format = _parse_output_format(output_format)
        parsed_column_map = _parse_column_map(column_map)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    parsed_include_metadata = _parse_bool(include_metadata)
    parsed_include_page_context = _parse_bool(include_page_context)
    parsed_split_pdf_pages = _parse_bool(split_pdf_pages)
    parsed_auto_rotate_pages = _parse_bool(auto_rotate_pages)
    parsed_dry_run = _parse_bool(dry_run)
    parsed_cleanup_temp_on_failure = _parse_bool(cleanup_temp_on_failure)

    source_filename = file.filename or "uploaded_file"
    if parsed_split_pdf_pages or parsed_auto_rotate_pages:
        job_id = str(uuid4())
        base_entry = await _persist_upload_file_for_job(file, job_id, 0)
        tmp_path = str(base_entry.get("path", ""))
        source_filename = str(base_entry.get("filename", source_filename))
        try:
            file_entries = _preprocess_job_file_entries(
                job_id=job_id,
                file_entries=[base_entry],
                split_pdf_pages=parsed_split_pdf_pages,
                auto_rotate_pages=parsed_auto_rotate_pages,
            )
            if len(file_entries) > 1:
                created_at = _utc_now_iso()
                params_payload: dict[str, Any] = {
                    "file_entries": file_entries,
                    "fields": fields,
                    "dest": dest,
                    "sheet": sheet,
                    "spreadsheet_id": resolved_spreadsheet_id,
                    "profile": profile,
                    "mode": mode,
                    "output_format": parsed_output_format,
                    "column_map": parsed_column_map,
                    "include_metadata": parsed_include_metadata,
                    "include_page_context": parsed_include_page_context,
                    "split_pdf_pages": parsed_split_pdf_pages,
                    "auto_rotate_pages": parsed_auto_rotate_pages,
                    "dry_run": parsed_dry_run,
                    "cleanup_temp_on_failure": parsed_cleanup_temp_on_failure,
                    "temp_dir": str(_job_tmp_dir(job_id)),
                }
                db_create_job(
                    job_id=job_id,
                    created_at=created_at,
                    total=len(file_entries),
                    params=params_payload,
                    file_entries=file_entries,
                )
                _start_batch_job_worker(
                    job_id,
                    file_entries,
                    fields,
                    dest,
                    sheet,
                    resolved_spreadsheet_id,
                    profile,
                    mode,
                    parsed_output_format,
                    parsed_column_map,
                    parsed_include_metadata,
                    parsed_include_page_context,
                    parsed_dry_run,
                    parsed_cleanup_temp_on_failure,
                )
                created = db_fetch_job(job_id)
                if not created:
                    raise HTTPException(status_code=500, detail="failed to create job")
                return JSONResponse(
                    _public_job_view_from_db(created["job"], created["items"], include_results=False),
                    status_code=202,
                )
        except Exception as exc:
            _cleanup_job_temp_dir(job_id)
            return JSONResponse({"error": f"failed to preprocess file: {exc}"}, status_code=400)

        try:
            selected_entry = file_entries[0] if file_entries else {
                "path": tmp_path,
                "source_file": source_filename,
                "filename": source_filename,
                "page_number": None,
            }
            payload = _run_pipeline_for_path(
                input_path=str(selected_entry.get("path", tmp_path)),
                extraction_input_path=str(selected_entry.get("extraction_path", "")) or None,
                fields=fields,
                dest=dest,
                sheet=sheet,
                spreadsheet_id=resolved_spreadsheet_id,
                profile=profile,
                mode=mode,
                output_format=parsed_output_format,
                column_map=parsed_column_map,
                include_metadata=parsed_include_metadata,
                include_page_context=parsed_include_page_context,
                dry_run=parsed_dry_run,
                source_file_override=str(selected_entry.get("source_file", source_filename))
                if parsed_include_page_context
                else None,
                page_number=selected_entry.get("page_number"),
                source_display_name=str(selected_entry.get("filename", source_filename)),
            )
            return JSONResponse(payload)
        finally:
            _cleanup_job_temp_dir(job_id)

    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    payload = _run_pipeline_for_path(
        input_path=tmp_path,
        extraction_input_path=None,
        fields=fields,
        dest=dest,
        sheet=sheet,
        spreadsheet_id=resolved_spreadsheet_id,
        profile=profile,
        mode=mode,
        output_format=parsed_output_format,
        column_map=parsed_column_map,
        include_metadata=parsed_include_metadata,
        include_page_context=parsed_include_page_context,
        dry_run=parsed_dry_run,
        source_file_override=source_filename if parsed_include_page_context else None,
        source_display_name=source_filename,
    )
    return JSONResponse(payload)


@app.post("/run/batch")
async def run_batch(
    files: list[UploadFile] = File(...),
    fields: str = Form(...),
    dest: str = Form("google_sheets"),
    sheet: str = Form(...),
    spreadsheet_id: str = Form(""),
    spreadsheet: str = Form(""),
    profile: Optional[str] = Form(None),
    mode: str = Form("kv"),
    output_format: str = Form("wide"),
    column_map: str = Form(""),
    include_metadata: str | bool | None = Form(False),
    include_page_context: str | bool | None = Form(False),
    split_pdf_pages: str | bool | None = Form(False),
    auto_rotate_pages: str | bool | None = Form(False),
    dry_run: str | bool | None = Form(False),
    cleanup_temp_on_failure: str | bool | None = Form(False),
) -> JSONResponse:
    if dest != "google_sheets":
        return JSONResponse({"error": "only google_sheets is supported"}, status_code=400)
    if not files:
        return JSONResponse({"error": "no files provided"}, status_code=400)
    try:
        resolved_spreadsheet_id = _resolve_spreadsheet_id(spreadsheet_id, spreadsheet)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    try:
        parsed_output_format = _parse_output_format(output_format)
        parsed_column_map = _parse_column_map(column_map)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    batch_id = str(uuid4())
    parsed_include_metadata = _parse_bool(include_metadata)
    parsed_include_page_context = _parse_bool(include_page_context)
    parsed_split_pdf_pages = _parse_bool(split_pdf_pages)
    parsed_auto_rotate_pages = _parse_bool(auto_rotate_pages)
    parsed_dry_run = _parse_bool(dry_run)
    parsed_cleanup_temp_on_failure = _parse_bool(cleanup_temp_on_failure)
    results: list[dict[str, Any]] = []
    successes = 0
    failures = 0

    base_entries: list[dict[str, Any]] = []
    for index, upload in enumerate(files):
        base_entries.append(await _persist_upload_file_for_job(upload, batch_id, index))
    try:
        file_entries = _preprocess_job_file_entries(
            job_id=batch_id,
            file_entries=base_entries,
            split_pdf_pages=parsed_split_pdf_pages,
            auto_rotate_pages=parsed_auto_rotate_pages,
        )
    except Exception as exc:
        _cleanup_job_temp_dir(batch_id)
        return JSONResponse({"error": f"failed to preprocess files: {exc}"}, status_code=400)

    for entry in file_entries:
        filename = entry.get("filename", "uploaded_file")
        try:
            payload = _run_pipeline_for_path(
                input_path=str(entry.get("path", "")),
                extraction_input_path=str(entry.get("extraction_path", "")) or None,
                fields=fields,
                dest=dest,
                sheet=sheet,
                spreadsheet_id=resolved_spreadsheet_id,
                profile=profile,
                mode=mode,
                output_format=parsed_output_format,
                column_map=parsed_column_map,
                include_metadata=parsed_include_metadata,
                include_page_context=parsed_include_page_context,
                dry_run=parsed_dry_run,
                source_file_override=str(entry.get("source_file", filename))
                if parsed_include_page_context
                else None,
                page_number=entry.get("page_number"),
                source_display_name=str(filename),
            )
            upload_result = payload.get("upload_result", {}) if isinstance(payload, dict) else {}
            upload_message = (
                upload_result.get("message", "") if isinstance(upload_result, dict) else ""
            )
            success = bool(upload_result.get("success")) if isinstance(upload_result, dict) else False
            if success:
                successes += 1
            else:
                failures += 1

            results.append(
                {
                    "filename": filename,
                    "document_id": payload.get("document_id", ""),
                    "needs_review": bool(payload.get("needs_review", True)),
                    "upload_message": upload_message,
                    "extracted_fields": _compact_extracted_fields(payload),
                }
            )
        except Exception as exc:
            failures += 1
            results.append(
                {
                    "filename": filename,
                    "document_id": "",
                    "needs_review": True,
                    "upload_message": f"failed: {exc.__class__.__name__}",
                    "extracted_fields": [],
                }
            )
    should_cleanup = failures == 0 or parsed_cleanup_temp_on_failure
    if should_cleanup:
        _cleanup_job_temp_dir(batch_id)
    else:
        logging.getLogger(__name__).info("Temp preprocessing artifacts kept at %s", str(_job_tmp_dir(batch_id)))

    summary = {
        "batch_id": batch_id,
        "total": len(file_entries),
        "successes": successes,
        "failures": failures,
        "results": results,
    }
    return JSONResponse(summary)
