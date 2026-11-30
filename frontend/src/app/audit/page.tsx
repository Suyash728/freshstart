"use client";

import React, { useEffect, useState } from "react";
import { SiteHeader } from "@/components/SiteHeader";
import { API_URL } from "@/lib/api";

interface AuditRow {
  id: number;
  ts: string;
  run_id: string;
  node: string;
  kind: "saw" | "decided" | "called" | "received" | "blocked" | "stopped";
  payload: Record<string, unknown> | string;
}

const KIND_STYLE: Record<string, string> = {
  saw: "bg-paper text-ink border-line",
  decided: "bg-inland-wash text-inland-deep border-inland/40",
  called: "bg-caution-wash text-caution border-caution/40",
  received: "bg-rescue-wash text-rescue border-rescue/40",
  blocked: "bg-stamp-wash text-stamp border-stamp font-semibold",
  stopped: "bg-stamp-wash text-stamp border-stamp font-semibold",
};

const KIND_HELP: Array<[string, string]> = [
  ["saw", "read an email"],
  ["decided", "made a decision"],
  ["called", "asked to take an action"],
  ["received", "action finished"],
  ["blocked", "action refused by the allowlist"],
  ["stopped", "kill switch pressed"],
];

function fmtTs(ts: string): string {
  const d = new Date(ts);
  return Number.isNaN(d.getTime())
    ? ts
    : d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });
}

export default function AuditPage() {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [runFilter, setRunFilter] = useState<string>("");
  const [cursor, setCursor] = useState<number | null>(null);
  const [nextCursor, setNextCursor] = useState<number | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [refresh, setRefresh] = useState(0);

  // Deep link from the Run page: /audit?run=<id> opens filtered to that run.
  useEffect(() => {
    const run = new URLSearchParams(window.location.search).get("run");
    if (run) setRunFilter(run); // eslint-disable-line react-hooks/set-state-in-effect
  }, []);

  useEffect(() => {
    let ignore = false;
    async function loadAudit() {
      setIsLoading(true);
      try {
        let url = `${API_URL}/audit?limit=25`;
        if (runFilter) url += `&run_id=${encodeURIComponent(runFilter)}`;
        if (cursor) url += `&cursor=${cursor}`;
        const res = await fetch(url);
        const data = await res.json();
        if (!ignore && data.success && data.data?.rows) {
          setRows(data.data.rows);
          setNextCursor(data.data.next_cursor || null);
        }
      } catch {
        // API unreachable: keep the empty state.
      } finally {
        if (!ignore) setIsLoading(false);
      }
    }
    loadAudit();
    return () => {
      ignore = true;
    };
  }, [runFilter, cursor, refresh]);

  return (
    <div className="min-h-screen">
      <SiteHeader current="/audit" />
      <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6">
        <section aria-labelledby="audit-title">
          <h1 id="audit-title" className="font-display text-4xl font-extrabold tracking-tight">
            Audit Trail
          </h1>
          <p className="mt-2 max-w-[66ch] leading-relaxed text-muted">
            Every step FreshStart takes is written here as it happens. The log is append-only: the
            database itself refuses to edit or delete a row. Personal details such as Aadhaar, PAN,
            phone and UPI IDs are masked before anything is stored.
          </p>
          <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted" aria-label="Row kinds">
            {KIND_HELP.map(([k, help]) => (
              <li key={k}>
                <span className={`mr-1 rounded border px-1.5 py-px font-mono ${KIND_STYLE[k]}`}>{k}</span>
                {help}
              </li>
            ))}
          </ul>
        </section>

        <section
          aria-label="Audit filters"
          className="flex flex-wrap items-end justify-between gap-4 rounded-lg border border-line bg-surface p-4"
        >
          <div className="flex flex-col gap-1">
            <label htmlFor="run-filter" className="text-sm font-medium text-ink">
              Filter by run ID
            </label>
            <input
              id="run-filter"
              type="text"
              value={runFilter}
              onChange={(e) => {
                setRunFilter(e.target.value);
                setCursor(null);
              }}
              placeholder="run-1a2b3c4d"
              className="w-64 rounded-md border border-line bg-paper px-3 py-2 font-mono text-sm text-ink placeholder:text-muted"
            />
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setCursor(null);
                setRefresh((n) => n + 1);
              }}
              className="rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-paper"
            >
              Refresh
            </button>
            {cursor && (
              <button
                type="button"
                onClick={() => setCursor(null)}
                className="rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-paper"
              >
                Back to start
              </button>
            )}
            {nextCursor && (
              <button
                type="button"
                onClick={() => setCursor(nextCursor)}
                disabled={isLoading}
                className="rounded-md bg-inland px-3 py-2 text-sm font-semibold text-white hover:bg-inland-deep"
              >
                Next page
              </button>
            )}
          </div>
        </section>

        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[13px]" aria-label="FreshStart append-only audit log">
              <thead className="border-b border-line bg-paper text-xs text-muted">
                <tr>
                  <th scope="col" className="px-4 py-2.5 font-semibold">#</th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">Time (IST)</th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">Run</th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">Step</th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">Kind</th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">Details (personal data masked)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line font-mono text-xs">
                {rows.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-10 text-center font-sans text-sm text-muted">
                      {isLoading
                        ? "Loading the audit log..."
                        : "Nothing logged yet. Start a run from the Live run page and every step will appear here."}
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.id} className="align-top">
                      <td className="px-4 py-2 text-muted">{row.id}</td>
                      <td className="whitespace-nowrap px-4 py-2 text-ink">{fmtTs(row.ts)}</td>
                      <td className="px-4 py-2 text-ink">{row.run_id}</td>
                      <td className="px-4 py-2 font-semibold text-ink">{row.node}</td>
                      <td className="px-4 py-2">
                        <span className={`rounded border px-1.5 py-px ${KIND_STYLE[row.kind] ?? KIND_STYLE.saw}`}>
                          {row.kind}
                        </span>
                      </td>
                      <td className="max-w-md truncate px-4 py-2 text-muted">
                        {typeof row.payload === "object" ? JSON.stringify(row.payload) : String(row.payload)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}
