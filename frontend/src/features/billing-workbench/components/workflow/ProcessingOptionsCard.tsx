import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { ProcessingOptionsCardProps } from "../../types";

function optionLabel(label: string, checked: boolean, onChange: (checked: boolean) => void) {
  return (
    <label className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-3.5 py-3">
      <span className="text-sm text-slate-700">{label}</span>
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-300"
      />
    </label>
  );
}

export function ProcessingOptionsCard({
  dryRun,
  advancedOpen,
  advanced,
  issues,
  onDryRunChange,
  onToggleAdvanced,
  onAdvancedOptionChange,
}: ProcessingOptionsCardProps) {
  return (
    <WorkbenchCard
      title="Set processing options"
      description="Keep only the run-critical controls visible by default and collapse technical options until needed."
    >
      <div className="space-y-5">
        <label className="flex items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <div>
            <p className="text-sm font-medium text-slate-800">Dry run</p>
            <p className="mt-1 text-sm text-slate-500">Validate extraction and row building without writing to Google Sheets.</p>
          </div>
          <input
            type="checkbox"
            checked={dryRun}
            onChange={(event) => onDryRunChange(event.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-300"
          />
        </label>

        <div className="rounded-2xl border border-slate-200">
          <button
            type="button"
            onClick={onToggleAdvanced}
            className="flex w-full items-center justify-between px-4 py-3 text-left"
          >
            <div>
              <p className="text-sm font-medium text-slate-800">Advanced processing</p>
              <p className="mt-1 text-sm text-slate-500">Mode, output formatting, metadata, page splitting, and cleanup behavior.</p>
            </div>
            <span className="text-sm font-medium text-slate-500">{advancedOpen ? "Hide" : "Show"}</span>
          </button>

          {advancedOpen ? (
            <div className="space-y-4 border-t border-slate-200 px-4 py-4">
              <div className="grid gap-4 md:grid-cols-2">
                <label className="block">
                  <span className="mb-2 block text-sm font-medium text-slate-800">Mode</span>
                  <select
                    value={advanced.mode}
                    onChange={(event) => onAdvancedOptionChange("mode", event.target.value as "kv" | "wide")}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                  >
                    <option value="kv">kv</option>
                    <option value="wide">wide</option>
                  </select>
                </label>

                <label className="block">
                  <span className="mb-2 block text-sm font-medium text-slate-800">Output format</span>
                  <select
                    value={advanced.outputFormat}
                    onChange={(event) => onAdvancedOptionChange("outputFormat", event.target.value as "wide" | "long")}
                    className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                  >
                    <option value="wide">wide</option>
                    <option value="long">long</option>
                  </select>
                </label>
              </div>

              {advanced.outputFormat === "wide" ? (
                <label className="block">
                  <span className="mb-2 block text-sm font-medium text-slate-800">Column mapping</span>
                  <input
                    type="text"
                    value={advanced.columnMapText}
                    onChange={(event) => onAdvancedOptionChange("columnMapText", event.target.value)}
                    placeholder='{"date":"A","time":"B"}'
                    className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                  />
                </label>
              ) : null}

              <div className="grid gap-3 md:grid-cols-2">
                {optionLabel("Include metadata", advanced.includeMetadata, (value) =>
                  onAdvancedOptionChange("includeMetadata", value),
                )}
                {optionLabel("Split PDF pages", advanced.splitPdfPages, (value) =>
                  onAdvancedOptionChange("splitPdfPages", value),
                )}
                {optionLabel("Include page context", advanced.includePageContext, (value) =>
                  onAdvancedOptionChange("includePageContext", value),
                )}
                {optionLabel("Cleanup temp on failure", advanced.cleanupTempOnFailure, (value) =>
                  onAdvancedOptionChange("cleanupTempOnFailure", value),
                )}
              </div>
            </div>
          ) : null}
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
