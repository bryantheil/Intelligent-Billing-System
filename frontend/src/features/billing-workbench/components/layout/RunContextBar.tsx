import type { RunContextBarProps } from "../../types";

function alertClasses(tone: "neutral" | "warning" | "danger"): string {
  switch (tone) {
    case "warning":
      return "border-amber-200 bg-amber-50 text-amber-800";
    case "danger":
      return "border-rose-200 bg-rose-50 text-rose-800";
    default:
      return "border-slate-200 bg-slate-50 text-slate-700";
  }
}

export function RunContextBar({ context }: RunContextBarProps) {
  return (
    <section className="rounded-2xl border border-slate-200/80 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04),0_12px_32px_rgba(15,23,42,0.06)]">
      <div className="flex flex-col gap-5 px-5 py-5 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold tracking-tight text-slate-950">{context.title}</h2>
          <p className="mt-1 max-w-3xl text-sm leading-6 text-slate-600">{context.description}</p>
        </div>

        {context.lastRunSummary ? (
          <div className="rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700 lg:max-w-sm">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Last run</p>
            <p className="mt-2">{context.lastRunSummary}</p>
          </div>
        ) : null}
      </div>

      {context.alert ? (
        <div className="border-t border-slate-200/80 px-5 py-4">
          <div className={["rounded-2xl border px-4 py-3", alertClasses(context.alert.tone)].join(" ")}>
            <p className="text-sm font-semibold">{context.alert.title}</p>
            <p className="mt-1 text-sm">{context.alert.description}</p>
          </div>
        </div>
      ) : null}
    </section>
  );
}
