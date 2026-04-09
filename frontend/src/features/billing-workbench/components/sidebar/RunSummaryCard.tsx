import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { RunSummaryCardProps } from "../../types";

export function RunSummaryCard({ summary, files, parsedFields }: RunSummaryCardProps) {
  const fileLabel =
    files.length === 0 ? "No files selected" : files.length === 1 ? files[0].name : `${files[0].name} +${files.length - 1} more`;

  return (
    <WorkbenchCard title="Run summary" description="Condensed view of the current run payload and the key options that affect execution.">
      <div className="space-y-4">
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-500">Run type</span>
            <span className="text-sm font-medium text-slate-800">{summary.runType}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-500">Files</span>
            <span className="max-w-[210px] truncate text-right text-sm font-medium text-slate-800">{fileLabel}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-500">Fields</span>
            <span className="text-sm font-medium text-slate-800">{parsedFields.length}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-500">Profile</span>
            <span className="text-sm font-medium text-slate-800">{summary.profile || "None"}</span>
          </div>
          <div className="flex items-center justify-between gap-3">
            <span className="text-sm text-slate-500">Destination</span>
            <span className="text-sm font-medium text-slate-800">{summary.destinationLabel}</span>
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
      </div>
    </WorkbenchCard>
  );
}
