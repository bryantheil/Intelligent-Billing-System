import type { BillingHeaderProps } from "../../types";

function connectionTone(connected: boolean): string {
  return connected
    ? "border-emerald-200 bg-emerald-50 text-emerald-700"
    : "border-amber-200 bg-amber-50 text-amber-700";
}

export function BillingHeader({
  appName,
  pageLabel,
  environmentLabel,
  googleConnected,
  googleAccountEmail,
  recentRunsHref,
  activeJobLabel,
}: BillingHeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">{pageLabel}</p>
          <div className="mt-1 flex items-center gap-3">
            <h1 className="truncate text-2xl font-semibold tracking-tight text-slate-950">{appName}</h1>
            <span className="hidden rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 sm:inline-flex">
              {environmentLabel}
            </span>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span
            className={[
              "hidden rounded-full border px-3 py-1.5 text-xs font-medium sm:inline-flex",
              connectionTone(googleConnected),
            ].join(" ")}
          >
            {googleConnected ? `Google connected${googleAccountEmail ? ` · ${googleAccountEmail}` : ""}` : "Google not connected"}
          </span>

          {activeJobLabel ? (
            <span className="hidden rounded-full border border-sky-200 bg-sky-50 px-3 py-1.5 text-xs font-medium text-sky-700 lg:inline-flex">
              {activeJobLabel}
            </span>
          ) : null}

          <a
            href={recentRunsHref}
            className="inline-flex items-center rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50"
          >
            Recent runs
          </a>
        </div>
      </div>
    </header>
  );
}
