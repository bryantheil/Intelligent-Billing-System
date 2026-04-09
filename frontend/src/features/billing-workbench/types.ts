import type { ReactNode } from "react";

export type RunStatus =
  | "idle"
  | "ready"
  | "running"
  | "cancelling"
  | "cancelled"
  | "success"
  | "partial-success"
  | "failed"
  | "needs-review";

export type ResultsTabKey =
  | "overview"
  | "documents"
  | "fields"
  | "uploads"
  | "needs-review"
  | "raw-json";

export type WorkflowStepKey =
  | "upload"
  | "fields"
  | "destination"
  | "options"
  | "review";

export type ValidationSeverity = "blocker" | "warning";

export interface WorkbenchFile {
  id: string;
  name: string;
  size: number;
  type: string;
  isPdf: boolean;
  sourceFile?: File;
}

export interface SpreadsheetDraft {
  input: string;
  spreadsheetId: string;
  selectedSheetTab: string;
  availableSheetTabs: string[];
  tabsStatus: "idle" | "loading" | "success" | "failed";
  tabsError?: string;
  isConnected: boolean;
  connectedEmail?: string;
}

export interface AdvancedOptionsDraft {
  mode: "kv" | "wide";
  outputFormat: "wide" | "long";
  columnMapText: string;
  includeMetadata: boolean;
  splitPdfPages: boolean;
  includePageContext: boolean;
  cleanupTempOnFailure: boolean;
}

export interface DraftState {
  runType: "single" | "batch";
  files: WorkbenchFile[];
  fieldsInput: string;
  parsedFields: string[];
  profile: string;
  destination: "google_sheets";
  spreadsheet: SpreadsheetDraft;
  dryRun: boolean;
  advancedOpen: boolean;
  advanced: AdvancedOptionsDraft;
}

export interface ValidationIssue {
  id: string;
  severity: ValidationSeverity;
  step: WorkflowStepKey;
  field:
    | "files"
    | "fields"
    | "profile"
    | "spreadsheetInput"
    | "selectedSheetTab"
    | "columnMapText"
    | "googleConnection"
    | "advanced";
  message: string;
}

export interface WorkflowStepStatus {
  step: WorkflowStepKey;
  label: string;
  status: "incomplete" | "complete" | "attention";
}

export interface ValidationState {
  blockers: ValidationIssue[];
  warnings: ValidationIssue[];
  steps: WorkflowStepStatus[];
  isRunnable: boolean;
}

export interface RunCounts {
  total: number;
  processed: number;
  uploaded: number;
  failed: number;
  needsReview: number;
}

export interface RunState {
  status: RunStatus;
  currentJobId?: string;
  currentRunId?: string;
  phaseLabel: string;
  startedAt?: string;
  finishedAt?: string;
  progressPercent: number;
  counts: RunCounts;
  lastError?: string;
  lastUploadMessage?: string;
  canRerun: boolean;
  canStop: boolean;
}

export interface OverviewResult {
  headline: string;
  summaryLines: string[];
  tone: "neutral" | "success" | "warning" | "danger";
}

export interface DocumentResult {
  id: string;
  filename: string;
  status: "queued" | "running" | "success" | "failed" | "needs-review";
  extractedFieldCount: number;
  uploadMessage?: string;
  needsReview: boolean;
}

export interface FieldResult {
  documentId?: string;
  fieldName: string;
  value: string;
  confidence?: number;
  evidence?: string;
  needsReview: boolean;
}

export interface UploadResult {
  documentId?: string;
  filename: string;
  success: boolean;
  destination: "google_sheets";
  targetLabel: string;
  message: string;
}

export interface ReviewItem {
  id: string;
  documentId?: string;
  filename?: string;
  fieldName: string;
  reason: string;
  currentValue?: string;
  evidence?: string;
}

export interface ResultsState {
  activeTab: ResultsTabKey;
  overview: OverviewResult;
  documents: DocumentResult[];
  fields: FieldResult[];
  uploads: UploadResult[];
  needsReview: ReviewItem[];
  rawJson: unknown | null;
  hasLoaded: boolean;
}

export interface BillingRunPageState {
  draft: DraftState;
  validation: ValidationState;
  runState: RunState;
  results: ResultsState;
}

export interface HeaderBadge {
  label: string;
  tone: "neutral" | "success" | "warning";
}

export interface RunContextAlert {
  tone: "neutral" | "warning" | "danger";
  title: string;
  description: string;
}

export interface RunContextBarData {
  title: string;
  description: string;
  lastRunSummary?: string;
  alert?: RunContextAlert;
}

export interface BillingHeaderProps {
  appName: string;
  pageLabel: string;
  environmentLabel: string;
  googleConnected: boolean;
  googleAccountEmail?: string;
  recentRunsHref: string;
  activeJobLabel?: string;
}

export interface RunContextBarProps {
  context: RunContextBarData;
}

export interface BillingWorkspaceProps {
  leftColumn: ReactNode;
  sidebar: ReactNode;
}

export interface StickySidebarShellProps {
  children: ReactNode;
}

export interface AlertItem {
  id: string;
  tone: "warning" | "danger" | "neutral";
  title: string;
  description: string;
}

export interface PreflightSummary {
  runType: "single" | "batch";
  fileCount: number;
  fieldCount: number;
  profile: string;
  destinationLabel: string;
  sheetLabel: string;
  dryRun: boolean;
  advancedSummary: string[];
}

export interface UploadDocumentsCardProps {
  runType: DraftState["runType"];
  files: WorkbenchFile[];
  issues: ValidationIssue[];
  onRunTypeChange: (runType: DraftState["runType"]) => void;
  onFilesChange: (files: File[]) => void;
  onRemoveFile: (fileId: string) => void;
}

export interface ExtractionSetupCardProps {
  fieldsInput: string;
  parsedFields: string[];
  profile: string;
  issues: ValidationIssue[];
  onFieldsChange: (value: string) => void;
  onProfileChange: (value: string) => void;
}

export interface DestinationConfigCardProps {
  spreadsheet: SpreadsheetDraft;
  issues: ValidationIssue[];
  onConnect: () => void;
  onDisconnect: () => void;
  onSpreadsheetChange: (value: string) => void;
  onFetchTabs: () => void;
  onSheetTabChange: (value: string) => void;
}

export interface ProcessingOptionsCardProps {
  dryRun: boolean;
  advancedOpen: boolean;
  advanced: AdvancedOptionsDraft;
  issues: ValidationIssue[];
  onDryRunChange: (value: boolean) => void;
  onToggleAdvanced: () => void;
  onAdvancedOptionChange: <K extends keyof AdvancedOptionsDraft>(
    key: K,
    value: AdvancedOptionsDraft[K],
  ) => void;
}

export interface PreflightReviewCardProps {
  summary: PreflightSummary;
  blockers: ValidationIssue[];
  warnings: ValidationIssue[];
  onJumpToStep: (step: WorkflowStepKey) => void;
}

export interface RunReadinessCardProps {
  steps: WorkflowStepStatus[];
  blockers: ValidationIssue[];
  warnings: ValidationIssue[];
}

export interface RunSummaryCardProps {
  summary: PreflightSummary;
  files: WorkbenchFile[];
  parsedFields: string[];
}

export interface RunActionsCardProps {
  status: RunStatus;
  phaseLabel: string;
  progressPercent: number;
  counts: RunCounts;
  isRunnable: boolean;
  canRerun: boolean;
  canStop: boolean;
  onRun: () => void;
  onRerun: () => void;
  onStop: () => void;
}

export interface RunAlertsCardProps {
  alerts: AlertItem[];
}

export interface ResultsDashboardProps {
  status: RunStatus;
  activeTab: ResultsTabKey;
  runId?: string;
  jobId?: string;
  counts: RunCounts;
  results: ResultsState;
  onTabChange: (tab: ResultsTabKey) => void;
}

export interface BillingRunPageProps {
  state: BillingRunPageState;
  onResultsTabChange: (tab: ResultsTabKey) => void;
}

export interface OverviewTabProps {
  status: RunStatus;
  counts: RunCounts;
  overview: OverviewResult;
  documentsCount: number;
}

export interface DocumentsTabProps {
  documents: DocumentResult[];
}

export interface FieldsTabProps {
  fields: FieldResult[];
}

export interface UploadsTabProps {
  uploads: UploadResult[];
}

export interface NeedsReviewTabProps {
  items: ReviewItem[];
}

export interface RawJsonTabProps {
  rawJson: unknown | null;
}
