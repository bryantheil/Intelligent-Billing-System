import { ProgressBar } from "../shared/ProgressBar";
import { StatusPill, toneFromRunStatus } from "../shared/StatusPill";
import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { RunActionsCardProps } from "../../types";

function ctaLabel(status: RunActionsCardProps["status"]): string {
  return status === "running" ? "Running…" : "Run extraction";
}

export function RunActionsCard({
  status,
  phaseLabel,
  progressPercent,
  counts,
  isRunnable,
  canRerun,
  canStop,
  onRun,
  onRerun,
  onStop,
}: RunActionsCardProps) {
  const isRunning = status === "running" || status === "cancelling";
  const stopLabel = status === "cancelling" ? "Stopping…" : "Stop run";

  return (
    <WorkbenchCard
      title="Run actions"
      description="Primary execution controls, current phase, and a compact progress readout for the active run."
      action={<StatusPill label={status} tone={toneFromRunStatus(status)} />}
    >
      <div className="space-y-5">
        <div className="grid gap-2">
          <button
            type="button"
            onClick={onRun}
            disabled={!isRunnable || isRunning}
            className="inline-flex items-center justify-center rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            {ctaLabel(status)}
          </button>
          <button
            type="button"
            onClick={onRerun}
            disabled={!canRerun || isRunning}
            className="inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:text-slate-400"
          >
            Re-run last config
          </button>
          <button
            type="button"
            onClick={onStop}
            disabled={!canStop}
            className="inline-flex items-center justify-center rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm font-medium text-rose-700 transition hover:border-rose-300 hover:bg-rose-100 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400"
          >
            {stopLabel}
          </button>
        </div>

        <div className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-4">
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium text-slate-800">Phase</p>
            <span className="text-sm text-slate-500">{phaseLabel}</span>
          </div>
          <ProgressBar value={progressPercent} />
          <p className="text-xs text-slate-500">{progressPercent}% complete</p>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-slate-200 bg-white px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Processed</p>
            <p className="mt-2 text-lg font-semibold text-slate-800">
              {counts.processed}/{counts.total}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Uploaded</p>
            <p className="mt-2 text-lg font-semibold text-slate-800">{counts.uploaded}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Failed</p>
            <p className="mt-2 text-lg font-semibold text-slate-800">{counts.failed}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-slate-500">Needs review</p>
            <p className="mt-2 text-lg font-semibold text-slate-800">{counts.needsReview}</p>
          </div>
        </div>
      </div>
    </WorkbenchCard>
  );
}
