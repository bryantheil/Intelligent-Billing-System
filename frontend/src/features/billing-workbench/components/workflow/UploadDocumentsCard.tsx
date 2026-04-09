import { useId } from "react";

import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { UploadDocumentsCardProps } from "../../types";

export function UploadDocumentsCard({
  runType,
  files,
  issues,
  onRunTypeChange,
  onFilesChange,
  onRemoveFile,
}: UploadDocumentsCardProps) {
  const inputId = useId();

  return (
    <WorkbenchCard
      title="Upload documents"
      description="Choose single or batch mode, add billing source files, and confirm the exact documents included in the run."
    >
      <div className="space-y-5">
        <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
          {(["single", "batch"] as const).map((value) => {
            const active = value === runType;
            return (
              <button
                key={value}
                type="button"
                onClick={() => onRunTypeChange(value)}
                className={[
                  "rounded-lg px-3 py-2 text-sm font-medium transition",
                  active ? "bg-white text-slate-950 shadow-sm" : "text-slate-600 hover:text-slate-900",
                ].join(" ")}
              >
                {value === "single" ? "Single" : "Batch"}
              </button>
            );
          })}
        </div>

        <label
          htmlFor={inputId}
          className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center transition hover:border-slate-400 hover:bg-slate-100"
        >
          <span className="text-sm font-medium text-slate-800">
            {runType === "single" ? "Select one billing document" : "Select one or more billing documents"}
          </span>
          <span className="mt-1 text-sm text-slate-500">PDF, PNG, JPG and other supported source files</span>
          <input
            id={inputId}
            type="file"
            multiple={runType === "batch"}
            className="sr-only"
            onChange={(event) => onFilesChange(Array.from(event.target.files ?? []))}
          />
        </label>

        <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium text-slate-800">Selected documents</p>
            <span className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-600">
              {files.length} file{files.length === 1 ? "" : "s"}
            </span>
          </div>

          {files.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">No documents selected yet.</p>
          ) : (
            <ul className="mt-3 space-y-2">
              {files.map((file) => (
                <li key={file.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-3 py-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-800">{file.name}</p>
                    <p className="text-xs text-slate-500">{file.type || "Unknown type"}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onRemoveFile(file.id)}
                    className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {issues.length > 0 ? (
          <div className="space-y-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3">
            {issues.map((issue) => (
              <p key={issue.id} className="text-sm text-amber-800">
                {issue.message}
              </p>
            ))}
          </div>
        ) : null}
      </div>
    </WorkbenchCard>
  );
}
