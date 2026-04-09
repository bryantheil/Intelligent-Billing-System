import { WorkbenchCard } from "../shared/WorkbenchCard";
import { StatusPill } from "../shared/StatusPill";
import type { DestinationConfigCardProps } from "../../types";

export function DestinationConfigCard({
  spreadsheet,
  issues,
  onConnect,
  onDisconnect,
  onSpreadsheetChange,
  onFetchTabs,
  onSheetTabChange,
}: DestinationConfigCardProps) {
  return (
    <WorkbenchCard
      title="Configure output destination"
      description="Send extracted billing data to Google Sheets after confirming connection, spreadsheet target, and sheet tab."
      action={<StatusPill label="Google Sheets" tone="neutral" />}
    >
      <div className="space-y-5">
        <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-medium text-slate-800">Google connection</p>
            <p className="mt-1 text-sm text-slate-500">
              {spreadsheet.isConnected
                ? `Connected${spreadsheet.connectedEmail ? ` as ${spreadsheet.connectedEmail}` : ""}`
                : "Not connected"}
            </p>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onConnect}
              className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-100"
            >
              Connect
            </button>
            <button
              type="button"
              onClick={onDisconnect}
              className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-100"
            >
              Disconnect
            </button>
          </div>
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between gap-3">
            <label className="block text-sm font-medium text-slate-800">Spreadsheet URL or ID</label>
            <button
              type="button"
              onClick={onFetchTabs}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            >
              Load tabs
            </button>
          </div>
          <input
            type="text"
            value={spreadsheet.input}
            onChange={(event) => onSpreadsheetChange(event.target.value)}
            placeholder="https://docs.google.com/spreadsheets/d/..."
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
          />
          {spreadsheet.spreadsheetId ? (
            <p className="mt-2 text-xs text-slate-500">Resolved spreadsheet ID: {spreadsheet.spreadsheetId}</p>
          ) : null}
        </div>

        <div>
          <label className="mb-2 block text-sm font-medium text-slate-800">Sheet tab</label>
          {spreadsheet.availableSheetTabs.length > 0 ? (
            <select
              value={spreadsheet.selectedSheetTab}
              onChange={(event) => onSheetTabChange(event.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
            >
              <option value="">Select a tab</option>
              {spreadsheet.availableSheetTabs.map((tab) => (
                <option key={tab} value={tab}>
                  {tab}
                </option>
              ))}
            </select>
          ) : (
            <input
              type="text"
              value={spreadsheet.selectedSheetTab}
              onChange={(event) => onSheetTabChange(event.target.value)}
              placeholder="Thursday"
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
            />
          )}
          {spreadsheet.tabsStatus === "loading" ? <p className="mt-2 text-xs text-slate-500">Loading tabs…</p> : null}
          {spreadsheet.tabsError ? <p className="mt-2 text-xs text-rose-600">{spreadsheet.tabsError}</p> : null}
          {spreadsheet.availableSheetTabs.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">Enter a tab name now. Replace this with fetched tabs once spreadsheet lookup is wired.</p>
          ) : null}
        </div>

        {issues.length > 0 ? (
          <div className="space-y-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3">
            {issues.map((issue) => (
              <p key={issue.id} className="text-sm text-amber-800">
                {issue.message}
              </p>
            ))}
          </div>
        ) : null}
      </div>
    </WorkbenchCard>
  );
}
