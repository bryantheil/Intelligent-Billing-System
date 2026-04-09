import { WorkbenchCard } from "../shared/WorkbenchCard";
import type { RunAlertsCardProps } from "../../types";

function toneClasses(tone: "warning" | "danger" | "neutral"): string {
  switch (tone) {
    case "danger":
      return "border-rose-200 bg-rose-50";
    case "warning":
      return "border-amber-200 bg-amber-50";
    default:
      return "border-slate-200 bg-slate-50";
  }
}

export function RunAlertsCard({ alerts }: RunAlertsCardProps) {
  return (
    <WorkbenchCard title="Run alerts" description="Operational alerts that need attention after execution or validation changes.">
      <div className="space-y-3">
        {alerts.map((alert) => (
          <div key={alert.id} className={["rounded-2xl border px-4 py-3", toneClasses(alert.tone)].join(" ")}>
            <p className="text-sm font-semibold text-slate-900">{alert.title}</p>
            <p className="mt-1 text-sm text-slate-700">{alert.description}</p>
          </div>
        ))}
      </div>
    </WorkbenchCard>
  );
}
