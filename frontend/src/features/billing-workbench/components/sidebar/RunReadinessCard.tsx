import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { RunReadinessCardProps } from "../../types";

function statusDot(status: "incomplete" | "complete" | "attention") {
  return status === "complete"
    ? "bg-emerald-500"
    : status === "attention"
      ? "bg-amber-500"
      : "bg-slate-300";
}

export function RunReadinessCard({ steps, blockers, warnings }: RunReadinessCardProps) {
  return (
    <WorkbenchCard title="Run readiness" description="Track the five-step setup checklist and surface blocking issues before execution.">
      <div className="space-y-4">
        <ul className="space-y-3">
          {steps.map((step) => (
            <li key={step.step} className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-3">
              <span className={["h-2.5 w-2.5 rounded-full", statusDot(step.status)].join(" ")} />
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-800">{step.label}</p>
                <p className="text-xs text-slate-500">{step.status}</p>
              </div>
            </li>
          ))}
        </ul>

        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-rose-600">Blockers</p>
            <p className="mt-2 text-lg font-semibold text-rose-800">{blockers.length}</p>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-amber-600">Warnings</p>
            <p className="mt-2 text-lg font-semibold text-amber-800">{warnings.length}</p>
          </div>
        </div>
      </div>
    </WorkbenchCard>
  );
}
