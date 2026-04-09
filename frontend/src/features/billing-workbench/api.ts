import type { DraftState } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

export interface AuthStatusResponse {
  connected: boolean;
  email?: string | null;
}

export interface TabsResponse {
  spreadsheet_id: string;
  tabs: string[];
}

export interface BackendSingleRunResponse {
  document_id: string;
  source_file: string;
  requested_fields: string[];
  extraction_result: {
    fields: Array<{
      field_name: string;
      value: string;
      confidence: number;
      evidence: string;
    }>;
    overall_confidence: number;
    notes: string;
  };
  validation_result: {
    needs_review: boolean;
    issues: Array<{
      field_name: string;
      issue: string;
      severity: string;
    }>;
    notes: string;
  };
  upload_result?: {
    success: boolean;
    row_count: number;
    message: string;
  } | null;
  needs_review: boolean;
  notes: string;
  created_at: string;
}

export interface BackendJobResultItem {
  filename: string;
  document_id: string;
  status: string;
  needs_review: boolean;
  upload_message: string;
  extracted_fields: Array<{
    field_name: string;
    field_value: string;
    confidence: number;
  }>;
}

export interface BackendJobSnapshot {
  job_id: string;
  status: string;
  message?: string;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  total: number;
  processed: number;
  successes: number;
  failures: number;
  results?: BackendJobResultItem[];
}

type JsonValue = Record<string, unknown>;

function buildUrl(path: string): string {
  return `${API_BASE}${path}`;
}

async function readJson<T>(response: Response): Promise<T> {
  return (await response.json()) as T;
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") {
    return fallback;
  }

  const record = payload as Record<string, unknown>;
  const detail = record.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (detail && typeof detail === "object") {
    const message = (detail as Record<string, unknown>).message;
    if (typeof message === "string" && message.trim()) {
      return message;
    }
  }

  const error = record.error;
  if (typeof error === "string" && error.trim()) {
    return error;
  }

  return fallback;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(buildUrl(path), init);
  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new Error(extractErrorMessage(payload, `Request failed with status ${response.status}`));
  }
  return readJson<T>(response);
}

function buildJobFormData(draft: DraftState): FormData {
  const formData = new FormData();
  formData.append("fields", draft.parsedFields.join(","));
  formData.append("dest", draft.destination);
  formData.append("sheet", draft.spreadsheet.selectedSheetTab);
  formData.append("spreadsheet", draft.spreadsheet.input);
  formData.append("spreadsheet_id", draft.spreadsheet.spreadsheetId);
  formData.append("profile", draft.profile);
  formData.append("mode", draft.advanced.mode);
  formData.append("output_format", draft.advanced.outputFormat);
  formData.append("column_map", draft.advanced.columnMapText);
  formData.append("include_metadata", String(draft.advanced.includeMetadata));
  formData.append("include_page_context", String(draft.advanced.includePageContext));
  formData.append("split_pdf_pages", String(draft.advanced.splitPdfPages));
  formData.append("dry_run", String(draft.dryRun));
  formData.append("cleanup_temp_on_failure", String(draft.advanced.cleanupTempOnFailure));

  const files = draft.runType === "batch" ? draft.files : draft.files.slice(0, 1);
  files.forEach((file) => {
    if (file.sourceFile) {
      formData.append("files", file.sourceFile);
    }
  });

  return formData;
}

export function isJobSnapshot(value: unknown): value is BackendJobSnapshot {
  return Boolean(
    value &&
      typeof value === "object" &&
      "job_id" in value &&
      "status" in value &&
      "total" in value,
  );
}

export async function fetchAuthStatus(): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>("/auth/status");
}

export async function disconnectGoogle(): Promise<void> {
  await requestJson("/auth/disconnect", { method: "POST" });
}

export function redirectToGoogleAuth(): void {
  const next = typeof window !== "undefined" ? `${window.location.origin}/` : "/";
  window.location.assign(buildUrl(`/auth/google?next=${encodeURIComponent(next)}`));
}

export async function fetchSpreadsheetTabs(spreadsheet: string): Promise<TabsResponse> {
  return requestJson<TabsResponse>(`/google_sheets/tabs?spreadsheet=${encodeURIComponent(spreadsheet)}`);
}

export async function submitRun(draft: DraftState): Promise<BackendJobSnapshot> {
  return requestJson<BackendJobSnapshot>("/jobs", {
    method: "POST",
    body: buildJobFormData(draft),
  });
}

export async function fetchJob(jobId: string): Promise<BackendJobSnapshot> {
  return requestJson<BackendJobSnapshot>(`/jobs/${encodeURIComponent(jobId)}`);
}

export async function cancelJob(jobId: string): Promise<BackendJobSnapshot> {
  const response = await requestJson<{ job: BackendJobSnapshot }>(`/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
  });
  return response.job;
}

export async function fetchRecentJobs(): Promise<JsonValue> {
  return requestJson<JsonValue>("/jobs");
}
