import type {
  AdvancedOptionsDraft,
  BillingRunPageState,
  ResultsState,
  ResultsTabKey,
  ValidationState,
  WorkbenchFile,
  WorkflowStepStatus,
} from "../types";

export type BillingRunAction =
  | { type: "DRAFT_RUN_TYPE_CHANGED"; payload: { runType: "single" | "batch" } }
  | { type: "DRAFT_FILES_ADDED"; payload: { files: WorkbenchFile[] } }
  | { type: "DRAFT_FILE_REMOVED"; payload: { fileId: string } }
  | { type: "DRAFT_FIELDS_INPUT_CHANGED"; payload: { value: string } }
  | { type: "DRAFT_PROFILE_CHANGED"; payload: { profile: string } }
  | { type: "DRAFT_SPREADSHEET_INPUT_CHANGED"; payload: { input: string } }
  | { type: "DRAFT_SPREADSHEET_RESOLVED"; payload: { spreadsheetId: string } }
  | { type: "DRAFT_SHEET_TAB_CHANGED"; payload: { selectedSheetTab: string } }
  | { type: "DRAFT_DRY_RUN_CHANGED"; payload: { dryRun: boolean } }
  | { type: "DRAFT_ADVANCED_TOGGLED" }
  | {
      type: "DRAFT_ADVANCED_OPTION_CHANGED";
      payload: {
        key: keyof AdvancedOptionsDraft;
        value: AdvancedOptionsDraft[keyof AdvancedOptionsDraft];
      };
    }
  | {
      type: "GOOGLE_CONNECTION_UPDATED";
      payload: { isConnected: boolean; connectedEmail?: string };
    }
  | { type: "SPREADSHEET_TABS_REQUESTED" }
  | { type: "SPREADSHEET_TABS_RECEIVED"; payload: { tabs: string[] } }
  | { type: "SPREADSHEET_TABS_FAILED"; payload: { error: string } }
  | { type: "VALIDATION_RECOMPUTED"; payload: ValidationState }
  | {
      type: "RUN_STARTED";
      payload: { currentJobId?: string; currentRunId?: string; startedAt: string; total: number };
    }
  | { type: "RUN_CANCEL_REQUESTED"; payload: { phaseLabel?: string } }
  | { type: "RUN_CANCELLED"; payload: { finishedAt: string; results: ResultsState; uploadMessage?: string } }
  | {
      type: "RUN_PROGRESS_UPDATED";
      payload: {
        phaseLabel: string;
        total: number;
        processed: number;
        uploaded: number;
        failed: number;
        needsReview: number;
      };
    }
  | { type: "RUN_SUCCEEDED"; payload: { finishedAt: string; results: ResultsState; uploadMessage?: string } }
  | {
      type: "RUN_PARTIALLY_SUCCEEDED";
      payload: { finishedAt: string; results: ResultsState; uploadMessage?: string };
    }
  | { type: "RUN_NEEDS_REVIEW"; payload: { finishedAt: string; results: ResultsState; uploadMessage?: string } }
  | { type: "RUN_FAILED"; payload: { finishedAt: string; error: string; rawJson?: unknown } }
  | { type: "RESULTS_TAB_CHANGED"; payload: { tab: ResultsTabKey } }
  | { type: "RESULTS_RESET" };

const defaultSteps: WorkflowStepStatus[] = [
  { step: "upload", label: "Upload documents", status: "incomplete" as const },
  { step: "fields", label: "Choose extraction fields/profile", status: "incomplete" as const },
  { step: "destination", label: "Configure output destination", status: "incomplete" as const },
  { step: "options", label: "Set processing options", status: "complete" as const },
  { step: "review", label: "Review validation and run", status: "incomplete" as const },
];

export const initialBillingRunPageState: BillingRunPageState = {
  draft: {
    runType: "single",
    files: [],
    fieldsInput: "",
    parsedFields: [],
    profile: "",
    destination: "google_sheets",
    spreadsheet: {
      input: "",
      spreadsheetId: "",
      selectedSheetTab: "",
      availableSheetTabs: [],
      tabsStatus: "idle",
      isConnected: false,
    },
    dryRun: true,
    advancedOpen: false,
    advanced: {
      mode: "kv",
      outputFormat: "wide",
      columnMapText: "",
      includeMetadata: false,
      splitPdfPages: false,
      includePageContext: false,
      cleanupTempOnFailure: false,
    },
  },
  validation: {
    blockers: [],
    warnings: [],
    steps: defaultSteps,
    isRunnable: false,
  },
  runState: {
    status: "idle",
    phaseLabel: "Not started",
    progressPercent: 0,
    counts: {
      total: 0,
      processed: 0,
      uploaded: 0,
      failed: 0,
      needsReview: 0,
    },
    canRerun: false,
    canStop: false,
  },
  results: {
    activeTab: "overview",
    overview: {
      headline: "No run yet",
      summaryLines: ["Upload documents and configure a run to see results."],
      tone: "neutral",
    },
    documents: [],
    fields: [],
    uploads: [],
    needsReview: [],
    rawJson: null,
    hasLoaded: false,
  },
};

function parseFieldsInput(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function billingRunReducer(
  state: BillingRunPageState,
  action: BillingRunAction,
): BillingRunPageState {
  switch (action.type) {
    case "DRAFT_RUN_TYPE_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          runType: action.payload.runType,
          files: action.payload.runType === "single" ? state.draft.files.slice(0, 1) : state.draft.files,
        },
      };
    case "DRAFT_FILES_ADDED":
      return {
        ...state,
        draft: {
          ...state.draft,
          files: state.draft.runType === "single" ? action.payload.files.slice(0, 1) : action.payload.files,
        },
      };
    case "DRAFT_FILE_REMOVED":
      return {
        ...state,
        draft: {
          ...state.draft,
          files: state.draft.files.filter((file) => file.id !== action.payload.fileId),
        },
      };
    case "DRAFT_FIELDS_INPUT_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          fieldsInput: action.payload.value,
          parsedFields: parseFieldsInput(action.payload.value),
        },
      };
    case "DRAFT_PROFILE_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          profile: action.payload.profile,
        },
      };
    case "DRAFT_SPREADSHEET_INPUT_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            input: action.payload.input,
            spreadsheetId: "",
            selectedSheetTab: "",
            availableSheetTabs: [],
            tabsError: undefined,
          },
        },
      };
    case "DRAFT_SPREADSHEET_RESOLVED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            spreadsheetId: action.payload.spreadsheetId,
          },
        },
      };
    case "DRAFT_SHEET_TAB_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            selectedSheetTab: action.payload.selectedSheetTab,
          },
        },
      };
    case "DRAFT_DRY_RUN_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          dryRun: action.payload.dryRun,
        },
      };
    case "DRAFT_ADVANCED_TOGGLED":
      return {
        ...state,
        draft: {
          ...state.draft,
          advancedOpen: !state.draft.advancedOpen,
        },
      };
    case "DRAFT_ADVANCED_OPTION_CHANGED":
      return {
        ...state,
        draft: {
          ...state.draft,
          advanced: {
            ...state.draft.advanced,
            [action.payload.key]: action.payload.value,
          },
        },
      };
    case "GOOGLE_CONNECTION_UPDATED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            isConnected: action.payload.isConnected,
            connectedEmail: action.payload.connectedEmail,
          },
        },
      };
    case "SPREADSHEET_TABS_REQUESTED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            tabsStatus: "loading",
            tabsError: undefined,
          },
        },
      };
    case "SPREADSHEET_TABS_RECEIVED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            tabsStatus: "success",
            availableSheetTabs: action.payload.tabs,
            selectedSheetTab: state.draft.spreadsheet.selectedSheetTab || action.payload.tabs[0] || "",
          },
        },
      };
    case "SPREADSHEET_TABS_FAILED":
      return {
        ...state,
        draft: {
          ...state.draft,
          spreadsheet: {
            ...state.draft.spreadsheet,
            tabsStatus: "failed",
            tabsError: action.payload.error,
          },
        },
      };
    case "VALIDATION_RECOMPUTED":
      return {
        ...state,
        validation: action.payload,
        runState: {
          ...state.runState,
          status:
            state.runState.status === "idle" || state.runState.status === "ready"
              ? action.payload.isRunnable
                ? "ready"
                : "idle"
              : state.runState.status,
        },
      };
    case "RUN_STARTED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "running",
          currentJobId: action.payload.currentJobId,
          currentRunId: action.payload.currentRunId,
          startedAt: action.payload.startedAt,
          finishedAt: undefined,
          phaseLabel: "Starting run",
          progressPercent: 0,
          counts: {
            total: action.payload.total,
            processed: 0,
            uploaded: 0,
            failed: 0,
            needsReview: 0,
          },
          lastError: undefined,
          canRerun: false,
          canStop: Boolean(action.payload.currentJobId),
        },
      };
    case "RUN_CANCEL_REQUESTED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "cancelling",
          phaseLabel: action.payload.phaseLabel ?? "Stopping run",
          canStop: false,
        },
      };
    case "RUN_PROGRESS_UPDATED": {
      const progressPercent =
        action.payload.total > 0 ? Math.round((action.payload.processed / action.payload.total) * 100) : 0;
      return {
        ...state,
        runState: {
          ...state.runState,
          status: state.runState.status === "cancelling" ? "cancelling" : "running",
          phaseLabel: action.payload.phaseLabel,
          progressPercent,
          counts: {
            total: action.payload.total,
            processed: action.payload.processed,
            uploaded: action.payload.uploaded,
            failed: action.payload.failed,
            needsReview: action.payload.needsReview,
          },
          canStop: state.runState.status !== "cancelling",
        },
      };
    }
    case "RUN_CANCELLED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "cancelled",
          phaseLabel: "Run stopped",
          finishedAt: action.payload.finishedAt,
          lastUploadMessage: action.payload.uploadMessage,
          canRerun: true,
          canStop: false,
        },
        results: action.payload.results,
      };
    case "RUN_SUCCEEDED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "success",
          phaseLabel: "Completed successfully",
          finishedAt: action.payload.finishedAt,
          progressPercent: 100,
          lastUploadMessage: action.payload.uploadMessage,
          canRerun: true,
          canStop: false,
        },
        results: action.payload.results,
      };
    case "RUN_PARTIALLY_SUCCEEDED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "partial-success",
          phaseLabel: "Completed with issues",
          finishedAt: action.payload.finishedAt,
          progressPercent: 100,
          lastUploadMessage: action.payload.uploadMessage,
          canRerun: true,
          canStop: false,
        },
        results: action.payload.results,
      };
    case "RUN_NEEDS_REVIEW":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "needs-review",
          phaseLabel: "Completed, review required",
          finishedAt: action.payload.finishedAt,
          progressPercent: 100,
          lastUploadMessage: action.payload.uploadMessage,
          canRerun: true,
          canStop: false,
        },
        results: {
          ...action.payload.results,
          activeTab: action.payload.results.needsReview.length > 0 ? "needs-review" : "overview",
        },
      };
    case "RUN_FAILED":
      return {
        ...state,
        runState: {
          ...state.runState,
          status: "failed",
          phaseLabel: "Run failed",
          finishedAt: action.payload.finishedAt,
          lastError: action.payload.error,
          canRerun: true,
          canStop: false,
        },
        results: {
          ...state.results,
          rawJson: action.payload.rawJson ?? state.results.rawJson,
          hasLoaded: true,
        },
      };
    case "RESULTS_TAB_CHANGED":
      return {
        ...state,
        results: {
          ...state.results,
          activeTab: action.payload.tab,
        },
      };
    case "RESULTS_RESET":
      return {
        ...state,
        results: initialBillingRunPageState.results,
      };
    default:
      return state;
  }
}
