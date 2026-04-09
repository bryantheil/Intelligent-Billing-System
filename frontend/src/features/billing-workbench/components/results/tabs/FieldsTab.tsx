import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import type { FieldsTabProps } from "../../../types";

export function FieldsTab({ fields }: FieldsTabProps) {
  if (fields.length === 0) {
    return <EmptyStatePanel title="No extracted fields" description="Field-level extraction results will appear here after a completed run." />;
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">Field</th>
            <th className="px-4 py-3 font-medium">Value</th>
            <th className="px-4 py-3 font-medium">Confidence</th>
            <th className="px-4 py-3 font-medium">Evidence</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white">
          {fields.map((field, index) => (
            <tr key={`${field.fieldName}-${index}`}>
              <td className="px-4 py-3 text-slate-800">{field.fieldName}</td>
              <td className="px-4 py-3 text-slate-600">{field.value || "(missing)"}</td>
              <td className="px-4 py-3 text-slate-600">{field.confidence ?? "-"}</td>
              <td className="px-4 py-3 text-slate-600">{field.evidence || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
