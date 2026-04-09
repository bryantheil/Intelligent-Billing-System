import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { ExtractionSetupCardProps } from "../../types";

export function ExtractionSetupCard({
  fieldsInput,
  parsedFields,
  profile,
  issues,
  onFieldsChange,
  onProfileChange,
}: ExtractionSetupCardProps) {
  return (
    <WorkbenchCard
      title="Choose extraction fields/profile"
      description="Set the billing fields you want extracted and optionally apply a profile to improve matching and normalization."
    >
      <div className="space-y-5">
        <div>
          <label className="mb-2 block text-sm font-medium text-slate-800">Extraction fields</label>
          <input
            type="text"
            value={fieldsInput}
            onChange={(event) => onFieldsChange(event.target.value)}
            placeholder="date,time,inventory_account,service_order_number"
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
          />
          <p className="mt-2 text-xs text-slate-500">
            Field order becomes the wide-column order when no explicit column mapping is set.
          </p>
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-slate-800">Profile</label>
          <input
            type="text"
            value={profile}
            onChange={(event) => onProfileChange(event.target.value)}
            placeholder="ups"
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
          />
        </div>

        <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3">
          <p className="text-sm font-medium text-slate-800">Parsed fields</p>
          {parsedFields.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No fields parsed yet.</p>
          ) : (
            <div className="mt-3 flex flex-wrap gap-2">
              {parsedFields.map((field) => (
                <span key={field} className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700">
                  {field}
                </span>
              ))}
            </div>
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
