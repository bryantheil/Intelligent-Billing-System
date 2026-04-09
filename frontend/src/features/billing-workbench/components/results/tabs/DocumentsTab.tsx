import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import type { DocumentsTabProps } from "../../../types";

export function DocumentsTab({ documents }: DocumentsTabProps) {
  if (documents.length === 0) {
    return <EmptyStatePanel title="No document results" description="Document-level outcomes will appear here after a run." />;
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">Filename</th>
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 font-medium">Fields</th>
            <th className="px-4 py-3 font-medium">Upload</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white">
          {documents.map((document) => (
            <tr key={document.id}>
              <td className="px-4 py-3 text-slate-800">{document.filename}</td>
              <td className="px-4 py-3 text-slate-600">{document.status}</td>
              <td className="px-4 py-3 text-slate-600">{document.extractedFieldCount}</td>
              <td className="px-4 py-3 text-slate-600">{document.uploadMessage || "Pending"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
