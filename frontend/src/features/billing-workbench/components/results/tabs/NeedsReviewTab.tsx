import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import type { NeedsReviewTabProps } from "../../../types";

export function NeedsReviewTab({ items }: NeedsReviewTabProps) {
  if (items.length === 0) {
    return <EmptyStatePanel title="No review items" description="Review-required extractions and follow-up tools will appear here." />;
  }

  return (
    <div className="space-y-3">
      {items.map((item) => (
        <div key={item.id} className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-4">
          <p className="text-sm font-semibold text-amber-900">{item.fieldName}</p>
          <p className="mt-1 text-sm text-amber-800">{item.reason}</p>
          {item.filename ? <p className="mt-2 text-xs text-amber-700">Document: {item.filename}</p> : null}
        </div>
      ))}
    </div>
  );
}
