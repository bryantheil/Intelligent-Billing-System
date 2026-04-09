import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import { StatusPill, toneFromRunStatus } from "../../shared/StatusPill";
import type { OverviewTabProps } from "../../../types";

export function OverviewTab({ status, counts, overview, documentsCount }: OverviewTabProps) {
  const hasResults = documentsCount > 0 || counts.total > 0;

  if (!hasResults) {
    return <EmptyStatePanel title="No results yet" description="Run the billing workflow to populate overview metrics and execution status." />;
  }

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-slate-900">{overview.headline}</h3>
          <StatusPill label={status} tone={toneFromRunStatus(status)} />
        </div>
        <div className="mt-3 space-y-2">
          {overview.summaryLines.map((line) => (
            <p key={line} className="text-sm text-slate-600">
              {line}
            </p>
          ))}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white px-4 py-4">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Documents</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.total}</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white px-4 py-4">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Uploaded</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.uploaded}</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white px-4 py-4">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Failed</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.failed}</p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white px-4 py-4">
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Needs review</p>
          <p className="mt-2 text-2xl font-semibold text-slate-900">{counts.needsReview}</p>
        </div>
      </div>
    </div>
  );
}
