"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import TracePanel, { TraceEvent } from "@/components/TracePanel";
import { KillButton } from "@/components/KillButton";
import { EvidenceCard, EvidenceItem } from "@/components/EvidenceCard";
import { API_URL } from "@/lib/api";


interface EmailView {
  id: string;
  subject: string;
  sender: string;
  date: string;
  folder: string;
  verdict?: "verified" | "suspicious" | "scam";
  policyHit?: string | null;
  actions?: Array<{ action_type: string; status: string }>;
  evidence?: EvidenceItem[];
}

interface RawEvidenceRow {
  id: string;
  kind?: string;
  check_name?: string;
  status: "pass" | "fail" | "suspicious" | "unknown";
  summary: string;
  simulated?: boolean | number;
}

interface RawEmailRow {
  id: string;
  subject: string;
  sender: string;
  received_at: string;
  folder: string;
  verdict?: "verified" | "suspicious" | "scam";
  policy_hit?: string | null;
}

export default function HomePage() {
  const [runId, setRunId] = useState<string | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [emails, setEmails] = useState<EmailView[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    const activeRunId: string = runId;

    let ignore = false;
    let es: EventSource | null = null;

    async function fetchRunData() {
      try {
        const res = await fetch(
          `${API_URL}/runs/${encodeURIComponent(activeRunId)}`
        );

        if (!res.ok) return;

        const data = await res.json();

        if (ignore || !data.success || !data.data?.emails) return;

        const emailList: EmailView[] = [];

        for (const em of data.data.emails as RawEmailRow[]) {
          let evItems: EvidenceItem[] = [];

          try {
            const evRes = await fetch(
              `${API_URL}/emails/${encodeURIComponent(em.id)}/evidence`
            );

            const evData = await evRes.json();

            if (evData.success && evData.data?.evidence) {
              evItems = (evData.data.evidence as RawEvidenceRow[]).map(
                (e) => ({
                  id: e.id,
                  check_name: e.kind || e.check_name || "check",
                  status: e.status,
                  summary: e.summary,
                  simulated: Boolean(e.simulated),
                })
              );
            }
          } catch {
            // Evidence loading is non-blocking.
          }

          emailList.push({
            id: em.id,
            subject: em.subject,
            sender: em.sender,
            date: em.received_at,
            folder: em.folder,
            verdict: em.verdict,
            policyHit: em.policy_hit,
            evidence: evItems,
          });
        }

        if (!ignore) {
          setEmails(emailList);
        }
      } catch {
        // API may be unavailable during isolated tests.
      }
    }

    try {
      es = new EventSource(
        `${API_URL}/runs/${encodeURIComponent(runId)}/events`
      );

      es.onmessage = (event) => {
        try {
          const ev: TraceEvent = JSON.parse(event.data);
          setEvents((prev) => [...prev, ev]);

          if (ev.node === "log" && ev.status === "done") {
            fetchRunData();
          }
        } catch {
          // Ignore keepalive or invalid events.
        }
      };

      es.addEventListener("done", () => {
        setIsRunning(false);
        fetchRunData();
        es?.close();
      });

      es.onerror = () => {
        es?.close();
        fetchRunData();
      };
    } catch {
      // Event stream fallback.
    }

    fetchRunData();

    return () => {
      ignore = true;
      es?.close();
    };
  }, [runId]);

  async function handleStartRun() {
    setIsRunning(true);
    setErrorMsg(null);
    setEvents([]);
    setEmails([]);

    try {
      const res = await fetch(`${API_URL}/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mailbox: "fixture",
          privacy_mode: false,
        }),
      });

      const data = await res.json();

      if (data.success && data.data?.run_id) {
        setRunId(data.data.run_id);
      } else {
        setErrorMsg(data.error || "Failed to start run");
        setIsRunning(false);
      }
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Unknown error";

      setErrorMsg(`API connection error: ${msg}`);
      setIsRunning(false);
    }
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col font-sans">
      <header className="border-b border-zinc-800 bg-zinc-900/60 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <h1 className="text-xl font-bold tracking-tight text-zinc-100">
                FreshStart
              </h1>

              <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-emerald-950 text-emerald-300 border border-emerald-800">
                Unattended Offer Guard
              </span>
            </div>

            <p className="text-xs text-zinc-300 mt-1">
              No fake offer gets in, no real one gets missed · Indian Fresher Inbox Protection
            </p>
          </div>

          <nav
            aria-label="Main Navigation"
            className="flex items-center gap-4 text-sm font-medium"
          >
            <Link
              href="/"
              className="text-zinc-100 underline underline-offset-4 decoration-emerald-500"
            >
              Live Run
            </Link>

            <Link
              href="/audit"
              className="text-zinc-300 hover:text-zinc-100 transition-colors"
            >
              Audit Trail
            </Link>

            <Link
              href="/offers"
              className="text-zinc-300 hover:text-zinc-100 transition-colors"
            >
              Verified Offers
            </Link>
          </nav>
        </div>
      </header>

      <main className="max-w-7xl mx-auto w-full px-6 py-6 flex-1 flex flex-col gap-6">
        <section
          aria-labelledby="run-controls-heading"
          className="p-4 rounded-xl border border-zinc-800 bg-zinc-900/40 flex flex-wrap items-center justify-between gap-4"
        >
          <h2 id="run-controls-heading" className="sr-only">
            Run Controls
          </h2>

          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={handleStartRun}
              disabled={isRunning}
              className="px-4 py-2 font-bold text-sm rounded bg-emerald-400 hover:bg-emerald-300 active:bg-emerald-500 text-zinc-950 disabled:opacity-50 transition-colors focus:outline-none focus:ring-2 focus:ring-emerald-400"
            >
              {isRunning
                ? "Verifying Mailbox..."
                : "Start Fixture Verification Run"}
            </button>

            <KillButton
              apiBaseUrl={API_URL}
              onKilled={() => {
                setIsRunning(false);
              }}
            />
          </div>

          <div className="text-xs text-zinc-300 flex items-center gap-2">
            <span>Active Run:</span>

            <span className="font-mono text-zinc-100 font-semibold bg-zinc-850 px-2 py-0.5 rounded border border-zinc-700">
              {runId || "None"}
            </span>
          </div>

          {errorMsg && (
            <div
              className="w-full text-xs text-rose-300 font-medium"
              role="alert"
            >
              {errorMsg}
            </div>
          )}
        </section>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <section
            aria-labelledby="emails-heading"
            className="lg:col-span-7 flex flex-col gap-4"
          >
            <div className="flex items-center justify-between">
              <h2
                id="emails-heading"
                className="text-base font-bold text-zinc-100"
              >
                Processed Emails & Evidence ({emails.length})
              </h2>
            </div>

            {emails.length === 0 ? (
              <div className="p-8 text-center rounded-lg border border-dashed border-zinc-700 text-zinc-300 text-sm bg-zinc-900/30">
                No emails processed in current run. Click &quot;Start Fixture
                Verification Run&quot; to begin.
              </div>
            ) : (
              <div className="flex flex-col gap-4">
                {emails.map((em) => (
                  <EvidenceCard key={em.id} {...em} />
                ))}
              </div>
            )}
          </section>

          {/* TracePanel renders its own labelled <aside>; avoid a nested duplicate landmark. */}
          <div className="lg:col-span-5 sticky top-6">
            <TracePanel events={events} />
          </div>
        </div>
      </main>
    </div>
  );
}
