import { useEffect, useRef, useReducer } from "react";

import {
  cancelJob,
  disconnectGoogle,
  fetchAuthStatus,
  fetchJob,
  fetchSpreadsheetTabs,
  redirectToGoogleAuth,
  submitRun,
} from "../api";
import { billingRunReducer, initialBillingRunPageState } from "../state/reducer";
import { buildRunCountsFromJob, buildRunStatusFromJob, mapJobResults } from "../state/mappers";
import { validateDraft } from "../state/validators";
import type { AdvancedOptionsDraft, ResultsTabKey, WorkbenchFile } from "../types";

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function fileToWorkbenchFile(file: File): WorkbenchFile {
  return {
    id: `${file.name}-${file.size}-${file.lastModified}`,
    name: file.name,
    size: file.size,
    type: file.type,
    isPdf: file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf"),
    sourceFile: file,
  };
}

export function useBillingRunController() {
  const [state, dispatch] = useReducer(billingRunReducer, initialBillingRunPageState);
  const latestDraftRef = useRef(state.draft);

  useEffect(() => {
    latestDraftRef.current = state.draft;
    dispatch({ type: "VALIDATION_RECOMPUTED", payload: validateDraft(state.draft) });
  }, [state.draft]);

  useEffect(() => {
    void refreshGoogleConnection();
  }, []);

  async function refreshGoogleConnection(): Promise<void> {
    try {
      const status = await fetchAuthStatus();
      dispatch({
        type: "GOOGLE_CONNECTION_UPDATED",
        payload: {
          isConnected: Boolean(status.connected),
          connectedEmail: status.email ?? undefined,
        },
      });
    } catch {
      dispatch({
        type: "GOOGLE_CONNECTION_UPDATED",
        payload: {
          isConnected: false,
          connectedEmail: undefined,
        },
      });
    }
  }

  async function loadTabs(): Promise<void> {
    const spreadsheetInput = latestDraftRef.current.spreadsheet.input.trim();
    if (!spreadsheetInput) {
      return;
    }

    dispatch({ type: "SPREADSHEET_TABS_REQUESTED" });
    try {
      const payload = await fetchSpreadsheetTabs(spreadsheetInput);
      dispatch({ type: "DRAFT_SPREADSHEET_RESOLVED", payload: { spreadsheetId: payload.spreadsheet_id } });
      dispatch({ type: "SPREADSHEET_TABS_RECEIVED", payload: { tabs: payload.tabs } });
    } catch (error) {
      dispatch({
        type: "SPREADSHEET_TABS_FAILED",
        payload: {
          error: error instanceof Error ? error.message : "Unable to load spreadsheet tabs.",
        },
      });
    }
  }

  async function pollJobUntilComplete(jobId: string): Promise<void> {
    while (true) {
      const snapshot = await fetchJob(jobId);
      const counts = buildRunCountsFromJob(snapshot);
      dispatch({
        type: "RUN_PROGRESS_UPDATED",
        payload: {
          phaseLabel:
            snapshot.status === "completed"
              ? "Batch complete"
              : snapshot.status === "cancelled"
                ? "Run stopped"
                : snapshot.status === "cancelling"
                  ? "Stopping run"
                  : `Batch ${snapshot.status}`,
          total: counts.total,
          processed: counts.processed,
          uploaded: counts.uploaded,
          failed: counts.failed,
          needsReview: counts.needsReview,
        },
      });

      if (snapshot.status === "completed") {
        const results = mapJobResults(snapshot, latestDraftRef.current);
        const status = buildRunStatusFromJob(snapshot);
        const finishedAt = snapshot.finished_at || new Date().toISOString();
        if (status === "needs-review") {
          dispatch({ type: "RUN_NEEDS_REVIEW", payload: { finishedAt, results, uploadMessage: "Batch completed with review flags." } });
        } else if (status === "partial-success") {
          dispatch({ type: "RUN_PARTIALLY_SUCCEEDED", payload: { finishedAt, results, uploadMessage: "Batch completed with issues." } });
        } else {
          dispatch({ type: "RUN_SUCCEEDED", payload: { finishedAt, results, uploadMessage: "Batch completed successfully." } });
        }
        return;
      }

      if (snapshot.status === "cancelled") {
        dispatch({
          type: "RUN_CANCELLED",
          payload: {
            finishedAt: snapshot.finished_at || new Date().toISOString(),
            results: mapJobResults(snapshot, latestDraftRef.current),
            uploadMessage: snapshot.message || "Run stopped by user.",
          },
        });
        return;
      }

      if (snapshot.status === "failed") {
        dispatch({
          type: "RUN_FAILED",
          payload: {
            finishedAt: snapshot.finished_at || new Date().toISOString(),
            error: "Batch job failed before completion.",
            rawJson: snapshot,
          },
        });
        return;
      }

      await sleep(1000);
    }
  }

  async function run(): Promise<void> {
    const draft = latestDraftRef.current;
    const validation = validateDraft(draft);
    dispatch({ type: "VALIDATION_RECOMPUTED", payload: validation });
    if (!validation.isRunnable) {
      return;
    }

    dispatch({
      type: "RUN_STARTED",
      payload: {
        startedAt: new Date().toISOString(),
        total: draft.runType === "batch" ? draft.files.length : Math.max(1, draft.files.length),
      },
    });

    try {
      const response = await submitRun(draft);
      dispatch({
        type: "RUN_STARTED",
        payload: {
          currentJobId: response.job_id,
          startedAt: response.started_at || new Date().toISOString(),
          total: response.total,
        },
      });
      await pollJobUntilComplete(response.job_id);
    } catch (error) {
      dispatch({
        type: "RUN_FAILED",
        payload: {
          finishedAt: new Date().toISOString(),
          error: error instanceof Error ? error.message : "Run failed.",
        },
      });
    }
  }

  async function stopRun(): Promise<void> {
    const jobId = state.runState.currentJobId;
    if (!jobId || (state.runState.status !== "running" && state.runState.status !== "cancelling")) {
      return;
    }

    dispatch({ type: "RUN_CANCEL_REQUESTED", payload: { phaseLabel: "Stopping run" } });
    try {
      await cancelJob(jobId);
    } catch (error) {
      dispatch({
        type: "RUN_FAILED",
        payload: {
          finishedAt: new Date().toISOString(),
          error: error instanceof Error ? error.message : "Unable to stop run.",
        },
      });
    }
  }

  return {
    state,
    actions: {
      addFiles(files: File[]) {
        dispatch({ type: "DRAFT_FILES_ADDED", payload: { files: files.map(fileToWorkbenchFile) } });
      },
      removeFile(fileId: string) {
        dispatch({ type: "DRAFT_FILE_REMOVED", payload: { fileId } });
      },
      changeRunType(runType: "single" | "batch") {
        dispatch({ type: "DRAFT_RUN_TYPE_CHANGED", payload: { runType } });
      },
      changeFields(value: string) {
        dispatch({ type: "DRAFT_FIELDS_INPUT_CHANGED", payload: { value } });
      },
      changeProfile(profile: string) {
        dispatch({ type: "DRAFT_PROFILE_CHANGED", payload: { profile } });
      },
      changeSpreadsheetInput(input: string) {
        dispatch({ type: "DRAFT_SPREADSHEET_INPUT_CHANGED", payload: { input } });
      },
      changeSheetTab(selectedSheetTab: string) {
        dispatch({ type: "DRAFT_SHEET_TAB_CHANGED", payload: { selectedSheetTab } });
      },
      changeDryRun(dryRun: boolean) {
        dispatch({ type: "DRAFT_DRY_RUN_CHANGED", payload: { dryRun } });
      },
      toggleAdvanced() {
        dispatch({ type: "DRAFT_ADVANCED_TOGGLED" });
      },
      changeAdvancedOption<K extends keyof AdvancedOptionsDraft>(key: K, value: AdvancedOptionsDraft[K]) {
        dispatch({ type: "DRAFT_ADVANCED_OPTION_CHANGED", payload: { key, value } });
      },
      async connectGoogle() {
        redirectToGoogleAuth();
      },
      async disconnectGoogle() {
        await disconnectGoogle();
        await refreshGoogleConnection();
      },
      async refreshGoogleConnection() {
        await refreshGoogleConnection();
      },
      async fetchTabs() {
        await loadTabs();
      },
      async run() {
        await run();
      },
      async rerun() {
        await run();
      },
      async stopRun() {
        await stopRun();
      },
      changeResultsTab(tab: ResultsTabKey) {
        dispatch({ type: "RESULTS_TAB_CHANGED", payload: { tab } });
      },
    },
  };
}
