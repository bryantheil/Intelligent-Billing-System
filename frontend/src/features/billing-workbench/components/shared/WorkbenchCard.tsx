import type { ReactNode } from "react";

interface WorkbenchCardProps {
  title: string;
  description?: string;
  children: ReactNode;
  action?: ReactNode;
}

export function WorkbenchCard({ title, description, children, action }: WorkbenchCardProps) {
  return (
    <section className="rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04),0_12px_32px_rgba(15,23,42,0.06)]">
      <div className="flex items-start justify-between gap-4 border-b border-slate-200/80 px-5 py-4">
        <div className="min-w-0">
          <h3 className="text-base font-semibold tracking-tight text-slate-950">{title}</h3>
          {description ? <p className="mt-1 text-sm text-slate-600">{description}</p> : null}
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>
      <div className="px-5 py-5">{children}</div>
    </section>
  );
}
