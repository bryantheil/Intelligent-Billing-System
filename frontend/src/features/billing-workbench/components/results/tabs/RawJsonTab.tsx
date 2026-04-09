import { EmptyStatePanel } from "../../shared/EmptyStatePanel";
import type { RawJsonTabProps } from "../../../types";

export function RawJsonTab({ rawJson }: RawJsonTabProps) {
  if (!rawJson) {
    return <EmptyStatePanel title="No raw payload" description="Technical run payloads and debug output will appear here when available." />;
  }

  return (
    <pre className="overflow-x-auto rounded-2xl border border-slate-200 bg-slate-950 p-4 text-xs leading-6 text-slate-100">
      {JSON.stringify(rawJson, null, 2)}
    </pre>
  );
}
