"use client";

import { useEffect, useRef } from "react";

export type TraceEvent = {
  run_id?: string;
  email_id?: string;
  node: string;
  status: string;
  tier_used: string | null;
  tool?: string | null;
  ms: number;
  verdict?: string | null;
  error?: string;
};

// Who made each call: plain code, the policy table, or a model tier.
const tierStyle: Record<string, string> = {
  code: "bg-paper text-ink border-line",
  policy: "bg-inland-wash text-inland-deep border-inland/40",
  groq: "bg-caution-wash text-caution border-caution/40",
  gemini: "bg-inland-wash text-inland-deep border-inland/40",
  local: "bg-rescue-wash text-rescue border-rescue/40",
  mock: "bg-paper text-muted border-line",
};

const statusStyle: Record<string, string> = {
  flagged: "text-stamp font-semibold",
  fail: "text-stamp",
  error: "text-stamp font-semibold",
  suspicious: "text-caution",
  pass: "text-rescue",
  offer: "text-inland-deep font-medium",
};

function senderDomain(emailId?: string): string {
  const at = emailId?.lastIndexOf("@") ?? -1;
  return at >= 0 && emailId ? emailId.slice(at + 1) : "";
}

export default function TracePanel({ events }: { events: TraceEvent[] }) {
  const listRef = useRef<HTMLOListElement>(null);
  const pinned = useRef(true);

  // Follow new steps like a terminal, unless the reader has scrolled up.
  useEffect(() => {
    const el = listRef.current;
    if (el && pinned.current) el.scrollTop = el.scrollHeight;
  }, [events.length]);

  return (
    <aside
      aria-labelledby="trace-title"
      aria-live="polite"
      className="w-full rounded-lg border border-line bg-surface p-4 text-sm text-ink"
    >
      <h2 id="trace-title" className="font-display text-base font-bold text-ink">
        Agent trace
      </h2>
      <p className="mt-0.5 text-xs text-muted">
        Engineer view: every step as it happens. The tag shows who decided: code, the policy table
        or an AI model. The demo inbox runs without AI calls, so you&apos;ll see code and policy here.
      </p>
      {events.length === 0 && <p className="mt-3 text-muted">No run yet.</p>}
      {/* Scrollable, so it must be keyboard-focusable to scroll without a mouse. */}
      <ol
        ref={listRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
        }}
        // Progress is announced by the page's status line; don't read 130 steps aloud.
        aria-live="off"
        aria-label="Trace steps"
        // WCAG 2.1.1 (axe scrollable-region-focusable): a scrolling list must take focus.
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
        tabIndex={0}
        className="mt-3 max-h-[28rem] space-y-1 overflow-y-auto pr-1 font-mono text-xs"
      >
        {events.map((ev, idx) => (
          <li
            key={`${ev.node}-${idx}`}
            className={`flex items-center gap-2 ${
              ev.node === "ingest" && idx > 0 ? "mt-2 border-t border-line pt-2" : ""
            }`}
          >
            <span className="w-14 shrink-0 truncate text-muted">{ev.node}</span>
            <span className={statusStyle[ev.status] ?? "text-ink"}>{ev.status}</span>
            {ev.tool && <span className="truncate text-inland-deep">{ev.tool}</span>}
            {ev.node === "ingest" && senderDomain(ev.email_id) && (
              <span className="truncate text-ink">{senderDomain(ev.email_id)}</span>
            )}
            {ev.tier_used && (
              <span
                className={`rounded border px-1.5 py-px text-[10px] ${
                  tierStyle[ev.tier_used] ?? "bg-paper text-ink border-line"
                }`}
              >
                {ev.tier_used}
              </span>
            )}
            {ev.ms > 0 && <span className="ml-auto shrink-0 text-muted">{ev.ms} ms</span>}
            {ev.error && <span className="sr-only">: {ev.error}</span>}
          </li>
        ))}
      </ol>
    </aside>
  );
}
