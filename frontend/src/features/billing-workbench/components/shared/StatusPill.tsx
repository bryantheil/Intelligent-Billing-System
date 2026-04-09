import type { RunStatus } from "../../types";

interface StatusPillProps {
  label: string;
  tone: "neutral" | "success" | "warning" | "danger";
}

export function StatusPill({ label, tone }: StatusPillProps) {
  const toneClasses =
    tone === "success"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : tone === "warning"
        ? "border-amber-200 bg-amber-50 text-amber-700"
        : tone === "danger"
          ? "border-rose-200 bg-rose-50 text-rose-700"
          : "border-slate-200 bg-slate-100 text-slate-700";

  return <span className={["rounded-full border px-2.5 py-1 text-xs font-medium", toneClasses].join(" ")}>{label}</span>;
}

export function toneFromRunStatus(status: RunStatus): StatusPillProps["tone"] {
  switch (status) {
    case "success":
      return "success";
    case "cancelling":
    case "cancelled":
    case "partial-success":
    case "needs-review":
      return "warning";
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}
