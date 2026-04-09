import type { ResultsDashboardProps, ResultsTabKey } from "../../types";
import { OverviewTab } from "./tabs/OverviewTab";
import { DocumentsTab } from "./tabs/DocumentsTab";
import { FieldsTab } from "./tabs/FieldsTab";
import { UploadsTab } from "./tabs/UploadsTab";
import { NeedsReviewTab } from "./tabs/NeedsReviewTab";
import { RawJsonTab } from "./tabs/RawJsonTab";

const RESULTS_TABS: Array<{ key: ResultsTabKey; label: string }> = [
  { key: "overview", label: "Overview" },
  { key: "documents", label: "Documents" },
  { key: "fields", label: "Fields" },
  { key: "uploads", label: "Uploads" },
  { key: "needs-review", label: "Needs Review" },
  { key: "raw-json", label: "Raw JSON" },
];

function toneClasses(status: ResultsDashboardProps["status"]): string {
  switch (status) {
    case "success":
      return "border-emerald-200 bg-emerald-50 text-emerald-700";
    case "partial-success":
    case "needs-review":
      return "border-amber-200 bg-amber-50 text-amber-700";
    case "failed":
      return "border-rose-200 bg-rose-50 text-rose-700";
    case "running":
      return "border-sky-200 bg-sky-50 text-sky-700";
    case "ready":
      return "border-slate-200 bg-slate-100 text-slate-700";
    default:
      return "border-slate-200 bg-slate-50 text-slate-600";
  }
}

function labelForStatus(status: ResultsDashboardProps["status"]): string {
  switch (status) {
    case "ready":
      return "Ready";
    case "running":
      return "Running";
    case "success":
      return "Success";
    case "partial-success":
      return "Partial success";
    case "failed":
      return "Failed";
    case "needs-review":
      return "Needs review";
    default:
      return "Idle";
  }
}

export function ResultsDashboard({ status, activeTab, runId, jobId, counts, results, onTabChange }: ResultsDashboardProps) {
  const renderActiveTab = () => {
    switch (activeTab) {
      case "documents":
        return <DocumentsTab documents={results.documents} />;
      case "fields":
        return <FieldsTab fields={results.fields} />;
      case "uploads":
        return <UploadsTab uploads={results.uploads} />;
      case "needs-review":
        return <NeedsReviewTab items={results.needsReview} />;
      case "raw-json":
        return <RawJsonTab rawJson={results.rawJson} />;
      default:
        return (
          <OverviewTab
            status={status}
            counts={counts}
            overview={results.overview}
            documentsCount={results.documents.length}
          />
        );
    }
  };

  return (
    <section className="rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04),0_12px_32px_rgba(15,23,42,0.06)]">
      <div className="border-b border-slate-200/80 px-5 py-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold tracking-tight text-slate-950">Results dashboard</h2>
              <span className={["rounded-full border px-2.5 py-1 text-xs font-medium", toneClasses(status)].join(" ")}>
                {labelForStatus(status)}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Full-width run output area for overview, file-level outcomes, review items, and technical payloads.
            </p>
          </div>

          <div className="flex flex-wrap gap-2 text-xs text-slate-500">
            {runId ? <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">Run ID: {runId}</span> : null}
            {jobId ? <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1">Job ID: {jobId}</span> : null}
          </div>
        </div>
      </div>

      <div className="border-b border-slate-200/80 px-5">
        <nav className="flex flex-wrap gap-2 py-3" aria-label="Results tabs">
          {RESULTS_TABS.map((tab) => {
            const active = tab.key === activeTab;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => onTabChange(tab.key)}
                className={[
                  "rounded-xl px-3 py-2 text-sm font-medium transition",
                  active
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                ].join(" ")}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="px-5 py-6">
        <div className="grid gap-4 md:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Documents</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.total}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Uploaded</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.uploaded}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Needs review</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.needsReview}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Failed</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.failed}</p>
          </div>
        </div>

        <div className="mt-6">{renderActiveTab()}</div>
      </div>
    </section>
  );
}
