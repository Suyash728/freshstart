"use client";

import React, { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import Link from "next/link";

interface AuditRow {
  id: number;
  ts: string;
  run_id: string;
  node: string;
  kind: "saw" | "decided" | "called" | "received" | "blocked" | "stopped";
  payload: Record<string, unknown> | string;
}

export default function AuditPage() {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [runFilter, setRunFilter] = useState<string>("");
  const [cursor, setCursor] = useState<number | null>(null);
  const [nextCursor, setNextCursor] = useState<number | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(false);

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
        // Quiet fail if API unreachable during isolated test
      } finally {
        if (!ignore) {
          setIsLoading(false);
        }
      }
    }

    loadAudit();

    return () => {
      ignore = true;
    };
  }, [runFilter, cursor]);

  const kindColors: Record<string, string> = {
    saw: "bg-zinc-800 text-zinc-200 border-zinc-700",
    decided: "bg-blue-950 text-blue-200 border-blue-800",
    called: "bg-purple-950 text-purple-200 border-purple-800",
    received: "bg-emerald-950 text-emerald-200 border-emerald-800",
    blocked: "bg-rose-950 text-rose-200 border-rose-800 font-bold",
    stopped: "bg-amber-950 text-amber-200 border-amber-800 font-bold",
  };

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col font-sans">
      <header className="border-b border-zinc-800 bg-zinc-900/60 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight text-zinc-100">Audit Trail</h1>
            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-zinc-800 text-zinc-200 border border-zinc-700">
              SQLite WAL Append-Only
            </span>
          </div>

          <nav aria-label="Main Navigation" className="flex items-center gap-4 text-sm font-medium">
            <Link href="/" className="text-zinc-300 hover:text-zinc-100 transition-colors">
              Live Run
            </Link>
            <Link
              href="/audit"
              className="text-zinc-100 underline underline-offset-4 decoration-emerald-500"
            >
              Audit Trail
            </Link>
            <Link href="/offers" className="text-zinc-300 hover:text-zinc-100 transition-colors">
              Verified Offers
            </Link>
          </nav>
        </div>
      </header>

      <main className="max-w-7xl mx-auto w-full px-6 py-6 flex-1 flex flex-col gap-6">
        <section
          aria-labelledby="audit-controls"
          className="p-4 rounded-xl border border-zinc-800 bg-zinc-900/40 flex flex-wrap items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3">
            <label htmlFor="run-filter" className="text-xs text-zinc-300 font-medium">
              Filter by Run ID:
            </label>
            <input
              id="run-filter"
              type="text"
              value={runFilter}
              onChange={(e) => {
                setRunFilter(e.target.value);
                setCursor(null);
              }}
              placeholder="e.g. run-fixture-s2"
              className="px-3 py-1.5 text-xs rounded bg-zinc-950 border border-zinc-700 text-zinc-100 placeholder:text-zinc-400 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setCursor(null);
              }}
              className="px-3 py-1.5 text-xs font-semibold rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-100 border border-zinc-700"
            >
              Refresh
            </button>
            {nextCursor && (
              <button
                type="button"
                onClick={() => setCursor(nextCursor)}
                disabled={isLoading}
                className="px-3 py-1.5 text-xs font-semibold rounded bg-emerald-700 hover:bg-emerald-800 text-white"
              >
                Next Page →
              </button>
            )}
          </div>
        </section>

        <section
          aria-labelledby="audit-table-heading"
          className="rounded-xl border border-zinc-800 overflow-hidden bg-zinc-900/50"
        >
          <div className="overflow-x-auto">
            <table
              className="w-full text-left text-xs text-zinc-200"
              aria-label="FreshStart append-only audit log"
            >
              <thead className="bg-zinc-900 text-zinc-300 uppercase text-[10px] tracking-wider border-b border-zinc-800">
                <tr>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    ID
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Timestamp
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Run ID
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Node
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Kind
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    Payload (PII Masked)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80 font-mono">
                {rows.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-zinc-300 font-sans">
                      {isLoading ? "Loading audit rows..." : "No audit records found."}
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.id} className="hover:bg-zinc-900/70 transition-colors">
                      <td className="px-4 py-2.5 text-zinc-300 font-bold">{row.id}</td>
                      <td className="px-4 py-2.5 text-zinc-300 whitespace-nowrap">{row.ts}</td>
                      <td className="px-4 py-2.5 text-zinc-200">{row.run_id}</td>
                      <td className="px-4 py-2.5 text-zinc-100 font-semibold">{row.node}</td>
                      <td className="px-4 py-2.5">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] uppercase border ${
                            kindColors[row.kind] ||
                            "bg-zinc-800 text-zinc-200 border-zinc-700"
                          }`}
                        >
                          {row.kind}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-zinc-200 max-w-md truncate">
                        {typeof row.payload === "object"
                          ? JSON.stringify(row.payload)
                          : String(row.payload)}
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
