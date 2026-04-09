import type { BillingWorkspaceProps } from "../../types";

export function BillingWorkspace({ leftColumn, sidebar }: BillingWorkspaceProps) {
  return (
    <section className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_380px] 2xl:grid-cols-[minmax(0,1fr)_420px]">
      <div className="min-w-0 space-y-6">{leftColumn}</div>
      {sidebar}
    </section>
  );
}
