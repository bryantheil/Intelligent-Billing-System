import { useMemo } from "react";

import { BillingHeader } from "./components/layout/BillingHeader";
import { BillingWorkspace } from "./components/layout/BillingWorkspace";
import { RunContextBar } from "./components/layout/RunContextBar";
import { ResultsDashboard } from "./components/results/ResultsDashboard";
import { RunActionsCard } from "./components/sidebar/RunActionsCard";
import { RunAlertsCard } from "./components/sidebar/RunAlertsCard";
import { RunReadinessCard } from "./components/sidebar/RunReadinessCard";
import { RunSummaryCard } from "./components/sidebar/RunSummaryCard";
import { StickySidebarShell } from "./components/sidebar/StickySidebarShell";
import { DestinationConfigCard } from "./components/workflow/DestinationConfigCard";
import { ExtractionSetupCard } from "./components/workflow/ExtractionSetupCard";
import { PreflightReviewCard } from "./components/workflow/PreflightReviewCard";
import { ProcessingOptionsCard } from "./components/workflow/ProcessingOptionsCard";
import { UploadDocumentsCard } from "./components/workflow/UploadDocumentsCard";
import { useBillingRunController } from "./hooks/useBillingRunController";
import type { AlertItem, PreflightSummary } from "./types";

export function BillingRunPage() {
  const { state, actions } = useBillingRunController();

  const preflightSummary = useMemo<PreflightSummary>(
    () => ({
      runType: state.draft.runType,
      fileCount: state.draft.files.length,
      fieldCount: state.draft.parsedFields.length,
      profile: state.draft.profile,
      destinationLabel: "Google Sheets",
      sheetLabel: state.draft.spreadsheet.selectedSheetTab,
      dryRun: state.draft.dryRun,
      advancedSummary: [
        state.draft.advanced.mode,
        state.draft.advanced.outputFormat,
        ...(state.draft.advanced.includeMetadata ? ["metadata"] : []),
        ...(state.draft.advanced.splitPdfPages ? ["split pages"] : []),
      ],
    }),
    [state.draft],
  );

  const alertItems = useMemo<AlertItem[]>(() => {
    const alerts: AlertItem[] = [];
    if (state.runState.status === "failed" && state.runState.lastError) {
      alerts.push({
        id: "run-failed",
        tone: "danger" as const,
        title: "Run failed",
        description: state.runState.lastError,
      });
    }
    if (state.runState.status === "partial-success") {
      alerts.push({
        id: "partial-success",
        tone: "warning" as const,
        title: "Run completed with issues",
        description: "Some documents or uploads did not complete cleanly.",
      });
    }
    if (state.runState.status === "needs-review") {
      alerts.push({
        id: "needs-review",
        tone: "warning" as const,
        title: "Manual review required",
        description: "One or more extracted fields need operator review before downstream trust is appropriate.",
      });
    }
    if (state.runState.status === "cancelled") {
      alerts.push({
        id: "run-cancelled",
        tone: "warning" as const,
        title: "Run stopped",
        description: state.runState.lastUploadMessage || "The active run was stopped before full completion.",
      });
    }
    return alerts;
  }, [state.runState.lastError, state.runState.lastUploadMessage, state.runState.status]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <BillingHeader
        appName="Intelligent Billing System"
        pageLabel="Run Workbench"
        environmentLabel="Local / Dev"
        googleConnected={state.draft.spreadsheet.isConnected}
        googleAccountEmail={state.draft.spreadsheet.connectedEmail}
        recentRunsHref="/runs"
        activeJobLabel={
          state.runState.status === "running" || state.runState.status === "cancelling"
            ? state.runState.phaseLabel
            : undefined
        }
      />

      <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6 lg:px-8">
        <RunContextBar
          context={{
            title: "Billing run operations",
            description:
              "Configure document extraction, route results to the correct sheet, validate the run plan, and monitor outcomes from a single workbench.",
            lastRunSummary: state.runState.currentRunId
              ? `Last run ${state.runState.currentRunId} finished with status ${state.runState.status}.`
              : state.runState.currentJobId
                ? `Job ${state.runState.currentJobId} is ${state.runState.status}.`
              : undefined,
            alert:
              state.validation.blockers.length > 0
                ? {
                    tone: "warning",
                    title: "Run blocked",
                    description: `${state.validation.blockers.length} validation issue(s) must be resolved before execution.`,
                  }
                : undefined,
          }}
        />

        <div className="mt-6">
          <BillingWorkspace
            leftColumn={
              <>
                <UploadDocumentsCard
                  runType={state.draft.runType}
                  files={state.draft.files}
                  issues={state.validation.blockers.filter((issue) => issue.step === "upload")}
                  onRunTypeChange={actions.changeRunType}
                  onFilesChange={actions.addFiles}
                  onRemoveFile={actions.removeFile}
                />
                <ExtractionSetupCard
                  fieldsInput={state.draft.fieldsInput}
                  parsedFields={state.draft.parsedFields}
                  profile={state.draft.profile}
                  issues={state.validation.blockers
                    .concat(state.validation.warnings)
                    .filter((issue) => issue.step === "fields")}
                  onFieldsChange={actions.changeFields}
                  onProfileChange={actions.changeProfile}
                />
                <DestinationConfigCard
                  spreadsheet={state.draft.spreadsheet}
                  issues={state.validation.blockers
                    .concat(state.validation.warnings)
                    .filter((issue) => issue.step === "destination")}
                  onConnect={() => {
                    void actions.connectGoogle();
                  }}
                  onDisconnect={() => {
                    void actions.disconnectGoogle();
                  }}
                  onSpreadsheetChange={actions.changeSpreadsheetInput}
                  onFetchTabs={() => {
                    void actions.fetchTabs();
                  }}
                  onSheetTabChange={actions.changeSheetTab}
                />
                <ProcessingOptionsCard
                  dryRun={state.draft.dryRun}
                  advancedOpen={state.draft.advancedOpen}
                  advanced={state.draft.advanced}
                  issues={state.validation.blockers
                    .concat(state.validation.warnings)
                    .filter((issue) => issue.step === "options")}
                  onDryRunChange={actions.changeDryRun}
                  onToggleAdvanced={actions.toggleAdvanced}
                  onAdvancedOptionChange={actions.changeAdvancedOption}
                />
                <PreflightReviewCard
                  summary={preflightSummary}
                  blockers={state.validation.blockers}
                  warnings={state.validation.warnings}
                  onJumpToStep={() => {
                    return;
                  }}
                />
              </>
            }
            sidebar={
              <StickySidebarShell>
                <RunReadinessCard
                  steps={state.validation.steps}
                  blockers={state.validation.blockers}
                  warnings={state.validation.warnings}
                />
                <RunSummaryCard
                  summary={preflightSummary}
                  files={state.draft.files}
                  parsedFields={state.draft.parsedFields}
                />
                <RunActionsCard
                  status={state.runState.status}
                  phaseLabel={state.runState.phaseLabel}
                  progressPercent={state.runState.progressPercent}
                  counts={state.runState.counts}
                  isRunnable={state.validation.isRunnable}
                  canRerun={state.runState.canRerun}
                  canStop={state.runState.canStop}
                  onRun={() => {
                    void actions.run();
                  }}
                  onRerun={() => {
                    void actions.rerun();
                  }}
                  onStop={() => {
                    void actions.stopRun();
                  }}
                />
                {alertItems.length > 0 ? <RunAlertsCard alerts={alertItems} /> : null}
              </StickySidebarShell>
            }
          />
        </div>

        <div className="mt-8">
          <ResultsDashboard
            status={state.runState.status}
            activeTab={state.results.activeTab}
            runId={state.runState.currentRunId}
            jobId={state.runState.currentJobId}
            counts={state.runState.counts}
            results={state.results}
            onTabChange={actions.changeResultsTab}
          />
        </div>
      </main>
    </div>
  );
}
