import type {
  DraftState,
  ValidationIssue,
  ValidationState,
  WorkflowStepKey,
  WorkflowStepStatus,
} from "../types";

function makeIssue(
  id: string,
  severity: ValidationIssue["severity"],
  step: WorkflowStepKey,
  field: ValidationIssue["field"],
  message: string,
): ValidationIssue {
  return { id, severity, step, field, message };
}

function hasDuplicateFields(fields: string[]): boolean {
  return new Set(fields).size !== fields.length;
}

function isValidColumnMap(raw: string): boolean {
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return false;
    }
    return Object.entries(parsed).every(([key, value]) => {
      return Boolean(key.trim()) && typeof value === "string" && /^[A-Za-z]+$/.test(value.trim());
    });
  } catch {
    return false;
  }
}

function stepStatus(
  step: WorkflowStepKey,
  label: string,
  blockers: ValidationIssue[],
  warnings: ValidationIssue[],
  isComplete: boolean,
): WorkflowStepStatus {
  const hasBlocker = blockers.some((issue) => issue.step === step);
  const hasWarning = warnings.some((issue) => issue.step === step);

  return {
    step,
    label,
    status: hasBlocker ? "attention" : hasWarning ? "attention" : isComplete ? "complete" : "incomplete",
  };
}

export function validateDraft(draft: DraftState): ValidationState {
  const blockers: ValidationIssue[] = [];
  const warnings: ValidationIssue[] = [];

  if (draft.files.length === 0) {
    blockers.push(makeIssue("no-files", "blocker", "upload", "files", "Upload at least one billing document."));
  }

  if (draft.runType === "single" && draft.files.length > 1) {
    blockers.push(
      makeIssue("single-too-many-files", "blocker", "upload", "files", "Single run mode only supports one file."),
    );
  }

  if (draft.parsedFields.length === 0) {
    blockers.push(
      makeIssue("no-fields", "blocker", "fields", "fields", "Enter at least one extraction field."),
    );
  }

  if (hasDuplicateFields(draft.parsedFields)) {
    blockers.push(
      makeIssue("duplicate-fields", "blocker", "fields", "fields", "Remove duplicate extraction fields."),
    );
  }

  if (!draft.profile.trim()) {
    warnings.push(
      makeIssue(
        "missing-profile",
        "warning",
        "fields",
        "profile",
        "No profile selected. Extraction will run without profile-specific hints.",
      ),
    );
  }

  if (!draft.spreadsheet.isConnected) {
    blockers.push(
      makeIssue(
        "google-not-connected",
        "blocker",
        "destination",
        "googleConnection",
        "Connect Google before sending output to Sheets.",
      ),
    );
  }

  if (!draft.spreadsheet.input.trim()) {
    blockers.push(
      makeIssue(
        "missing-spreadsheet",
        "blocker",
        "destination",
        "spreadsheetInput",
        "Provide a spreadsheet URL or spreadsheet ID.",
      ),
    );
  }

  if (!draft.spreadsheet.selectedSheetTab.trim()) {
    blockers.push(
      makeIssue("missing-sheet-tab", "blocker", "destination", "selectedSheetTab", "Select a destination sheet tab."),
    );
  }

  if (draft.advanced.columnMapText.trim()) {
    if (draft.advanced.outputFormat !== "wide") {
      warnings.push(
        makeIssue(
          "column-map-non-wide",
          "warning",
          "options",
          "columnMapText",
          "Column mapping only applies when output format is wide.",
        ),
      );
    } else if (!isValidColumnMap(draft.advanced.columnMapText)) {
      blockers.push(
        makeIssue(
          "invalid-column-map",
          "blocker",
          "options",
          "columnMapText",
          "Column mapping must be valid JSON using column letters like A or AA.",
        ),
      );
    }
  }

  if (draft.advanced.splitPdfPages && !draft.files.some((file) => file.isPdf)) {
    warnings.push(
      makeIssue(
        "split-pdf-without-pdf",
        "warning",
        "options",
        "advanced",
        "Split PDF pages is enabled, but no uploaded document is a PDF.",
      ),
    );
  }

  const steps: WorkflowStepStatus[] = [
    stepStatus("upload", "Upload documents", blockers, warnings, draft.files.length > 0),
    stepStatus("fields", "Choose extraction fields/profile", blockers, warnings, draft.parsedFields.length > 0),
    stepStatus(
      "destination",
      "Configure output destination",
      blockers,
      warnings,
      Boolean(draft.spreadsheet.input.trim() && draft.spreadsheet.selectedSheetTab.trim()),
    ),
    stepStatus("options", "Set processing options", blockers, warnings, true),
    stepStatus("review", "Review validation and run", blockers, warnings, blockers.length === 0),
  ];

  return {
    blockers,
    warnings,
    steps,
    isRunnable: blockers.length === 0,
  };
}
