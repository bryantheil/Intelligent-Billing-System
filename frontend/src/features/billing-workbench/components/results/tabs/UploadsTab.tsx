import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import type { UploadsTabProps } from "../../../types";

export function UploadsTab({ uploads }: UploadsTabProps) {
  if (uploads.length === 0) {
    return <EmptyStatePanel title="No upload events" description="Destination write results will appear here once a run reaches the upload stage." />;
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">Filename</th>
            <th className="px-4 py-3 font-medium">Target</th>
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 font-medium">Message</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 bg-white">
          {uploads.map((upload, index) => (
            <tr key={`${upload.filename}-${index}`}>
              <td className="px-4 py-3 text-slate-800">{upload.filename}</td>
              <td className="px-4 py-3 text-slate-600">{upload.targetLabel}</td>
              <td className="px-4 py-3 text-slate-600">{upload.success ? "Success" : "Failed"}</td>
              <td className="px-4 py-3 text-slate-600">{upload.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
