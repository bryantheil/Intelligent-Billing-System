import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { PreflightReviewCardProps } from "../../types";

export function PreflightReviewCard({ summary, blockers, warnings, onJumpToStep }: PreflightReviewCardProps) {
  return (
    <WorkbenchCard
      title="Review validation and run"
      description="Confirm the exact payload, inspect blockers and warnings, and navigate directly to anything that needs correction."
    >
      <div className="space-y-5">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Run type</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.runType}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Files</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.fileCount}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Fields</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.fieldCount}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Profile</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.profile || "None"}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Destination</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.destinationLabel}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Sheet</p>
            <p className="mt-2 text-sm font-medium text-slate-800">{summary.sheetLabel || "Not selected"}</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
            {summary.dryRun ? "Dry run" : "Live write"}
          </span>
          {summary.advancedSummary.map((item) => (
            <span key={item} className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600">
              {item}
            </span>
          ))}
        </div>

        <div className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-4">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-semibold text-rose-800">Blockers</p>
              <span className="rounded-full border border-rose-200 bg-white px-2.5 py-1 text-xs font-medium text-rose-700">
                {blockers.length}
              </span>
            </div>
            {blockers.length === 0 ? (
              <p className="mt-3 text-sm text-rose-700">No blockers detected.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {blockers.map((issue) => (
                  <li key={issue.id} className="rounded-xl border border-rose-200 bg-white px-3 py-3">
                    <p className="text-sm text-rose-900">{issue.message}</p>
                    <button
                      type="button"
                      onClick={() => onJumpToStep(issue.step)}
                      className="mt-2 text-xs font-medium text-rose-700 underline decoration-rose-300 underline-offset-2"
                    >
                      Jump to fix
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-4">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-semibold text-amber-800">Warnings</p>
              <span className="rounded-full border border-amber-200 bg-white px-2.5 py-1 text-xs font-medium text-amber-700">
                {warnings.length}
              </span>
            </div>
            {warnings.length === 0 ? (
              <p className="mt-3 text-sm text-amber-700">No warnings detected.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {warnings.map((issue) => (
                  <li key={issue.id} className="rounded-xl border border-amber-200 bg-white px-3 py-3">
                    <p className="text-sm text-amber-900">{issue.message}</p>
                    <button
                      type="button"
                      onClick={() => onJumpToStep(issue.step)}
                      className="mt-2 text-xs font-medium text-amber-700 underline decoration-amber-300 underline-offset-2"
                    >
                      Review step
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </WorkbenchCard>
  );
}
