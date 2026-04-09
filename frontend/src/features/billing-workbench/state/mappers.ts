import type { BackendJobSnapshot, BackendSingleRunResponse } from "../api";
import type { DraftState, ResultsState, RunCounts, RunStatus } from "../types";

function buildSingleRunStatus(payload: BackendSingleRunResponse): RunStatus {
  const uploadSucceeded = payload.upload_result?.success ?? false;
  if (!uploadSucceeded) {
    return "partial-success";
  }
  if (payload.needs_review) {
    return "needs-review";
  }
  return "success";
}

export function buildRunCountsFromSingle(payload: BackendSingleRunResponse): RunCounts {
  const uploadSucceeded = payload.upload_result?.success ?? false;
  return {
    total: 1,
    processed: 1,
    uploaded: uploadSucceeded ? 1 : 0,
    failed: uploadSucceeded ? 0 : 1,
    needsReview: payload.needs_review ? 1 : 0,
  };
}

export function mapSingleRunResults(payload: BackendSingleRunResponse, draft: DraftState): ResultsState {
  const uploadMessage = payload.upload_result?.message ?? "No upload result";
  const reviewItems =
    payload.validation_result.issues.length > 0
      ? payload.validation_result.issues.map((issue, index) => ({
          id: `${payload.document_id}-review-${index}`,
          documentId: payload.document_id,
          filename: payload.source_file,
          fieldName: issue.field_name,
          reason: issue.issue,
          currentValue:
            payload.extraction_result.fields.find((field) => field.field_name === issue.field_name)?.value ?? "",
          evidence:
            payload.extraction_result.fields.find((field) => field.field_name === issue.field_name)?.evidence ?? "",
        }))
      : payload.extraction_result.fields
          .filter((field) => !field.value || field.confidence < 0.6)
          .map((field) => ({
            id: `${payload.document_id}-${field.field_name}`,
            documentId: payload.document_id,
            filename: payload.source_file,
            fieldName: field.field_name,
            reason: !field.value ? "Value missing from extraction." : "Field confidence is below the review threshold.",
            currentValue: field.value,
            evidence: field.evidence,
          }));

  const status = buildSingleRunStatus(payload);
  return {
    activeTab: status === "needs-review" ? "needs-review" : "overview",
    overview: {
      headline:
        status === "needs-review" ? "Run completed with review flags" : status === "partial-success" ? "Run completed with upload issues" : "Run completed",
      summaryLines: [
        `Processed ${payload.source_file}.`,
        `Destination: Google Sheets / ${draft.spreadsheet.selectedSheetTab || "No tab selected"}.`,
        `Upload result: ${uploadMessage}.`,
      ],
      tone: status === "success" ? "success" : status === "partial-success" ? "warning" : "warning",
    },
    documents: [
      {
        id: payload.document_id,
        filename: payload.source_file,
        status: status === "partial-success" ? "failed" : payload.needs_review ? "needs-review" : "success",
        extractedFieldCount: payload.extraction_result.fields.length,
        uploadMessage,
        needsReview: payload.needs_review,
      },
    ],
    fields: payload.extraction_result.fields.map((field) => ({
      documentId: payload.document_id,
      fieldName: field.field_name,
      value: field.value,
      confidence: field.confidence,
      evidence: field.evidence,
      needsReview: payload.needs_review && (!field.value || field.confidence < 0.6),
    })),
    uploads: [
      {
        documentId: payload.document_id,
        filename: payload.source_file,
        success: payload.upload_result?.success ?? false,
        destination: "google_sheets",
        targetLabel: draft.spreadsheet.selectedSheetTab || "Unknown tab",
        message: uploadMessage,
      },
    ],
    needsReview: reviewItems,
    rawJson: payload,
    hasLoaded: true,
  };
}

export function buildRunCountsFromJob(snapshot: BackendJobSnapshot): RunCounts {
  const reviewCount = Array.isArray(snapshot.results)
    ? snapshot.results.filter((item) => item.needs_review).length
    : 0;

  return {
    total: snapshot.total,
    processed: snapshot.processed,
    uploaded: snapshot.successes,
    failed: snapshot.failures,
    needsReview: reviewCount,
  };
}

export function buildRunStatusFromJob(snapshot: BackendJobSnapshot): RunStatus {
  if (snapshot.status === "cancelled") {
    return "cancelled";
  }
  if (snapshot.status === "cancelling") {
    return "cancelling";
  }
  if (snapshot.status !== "completed") {
    return snapshot.status === "failed" ? "failed" : "running";
  }

  const hasNeedsReview = Array.isArray(snapshot.results) && snapshot.results.some((item) => item.needs_review);
  if (snapshot.failures > 0) {
    return "partial-success";
  }
  if (hasNeedsReview) {
    return "needs-review";
  }
  return "success";
}

export function mapJobResults(snapshot: BackendJobSnapshot, draft: DraftState): ResultsState {
  const status = buildRunStatusFromJob(snapshot);
  const items = Array.isArray(snapshot.results) ? snapshot.results : [];

  return {
    activeTab: status === "needs-review" ? "needs-review" : "overview",
    overview: {
      headline:
        status === "cancelled"
          ? "Batch stopped"
          : status === "partial-success"
            ? "Batch completed with issues"
            : status === "needs-review"
              ? "Batch completed with review flags"
              : "Batch run status",
      summaryLines: [
        `Processed ${snapshot.processed} of ${snapshot.total} documents.`,
        `Successes: ${snapshot.successes}. Failures: ${snapshot.failures}.`,
        ...(snapshot.message ? [snapshot.message] : []),
        `Destination: Google Sheets / ${draft.spreadsheet.selectedSheetTab || "Unknown tab"}.`,
      ],
      tone: status === "success" ? "success" : status === "failed" ? "danger" : "warning",
    },
    documents: items.map((item) => ({
      id: item.document_id || item.filename,
      filename: item.filename,
      status:
        item.status === "cancelled"
          ? "failed"
          : item.status === "failed" || item.upload_message.startsWith("failed")
            ? "failed"
            : item.needs_review
              ? "needs-review"
              : "success",
      extractedFieldCount: item.extracted_fields.length,
      uploadMessage: item.upload_message,
      needsReview: item.needs_review,
    })),
    fields: items.flatMap((item) =>
      item.extracted_fields.map((field) => ({
        documentId: item.document_id,
        fieldName: field.field_name,
        value: field.field_value,
        confidence: field.confidence,
        evidence: "",
        needsReview: item.needs_review && (!field.field_value || field.confidence < 0.6),
      })),
    ),
    uploads: items.map((item) => ({
      documentId: item.document_id,
      filename: item.filename,
      success: item.status === "completed" && !item.upload_message.startsWith("failed"),
      destination: "google_sheets",
      targetLabel: draft.spreadsheet.selectedSheetTab || "Unknown tab",
      message:
        item.upload_message ||
        (item.status === "cancelled" ? "Cancelled by user" : item.status === "queued" ? "Pending" : item.status),
    })),
    needsReview: items
      .filter((item) => item.needs_review)
      .flatMap((item) =>
        item.extracted_fields.length > 0
          ? item.extracted_fields
              .filter((field) => !field.field_value || field.confidence < 0.6)
              .map((field) => ({
                id: `${item.document_id || item.filename}-${field.field_name}`,
                documentId: item.document_id,
                filename: item.filename,
                fieldName: field.field_name,
                reason: !field.field_value ? "Value missing from extraction." : "Field confidence is below the review threshold.",
                currentValue: field.field_value,
                evidence: "",
              }))
          : [
              {
                id: `${item.document_id || item.filename}-review`,
                documentId: item.document_id,
                filename: item.filename,
                fieldName: "document",
                reason: "Document was flagged for review.",
                currentValue: "",
                evidence: "",
              },
            ],
      ),
    rawJson: snapshot,
    hasLoaded: true,
  };
}
