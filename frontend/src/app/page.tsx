"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useRef, useState } from "react";
import TracePanel, { TraceEvent } from "@/components/TracePanel";
import { KillButton } from "@/components/KillButton";
import { LetterCard } from "@/components/LetterCard";
import { SiteHeader } from "@/components/SiteHeader";
import { API_URL } from "@/lib/api";
import { type RunEmail, type Tray, trayOf } from "@/lib/outcomes";

const TRAYS: Array<{
  key: Exclude<Tray, "ignored">;
  title: string;
  blurb: string;
  empty: string;
  bar: string;
  chip: string;
}> = [
  {
    key: "rescued",
    title: "Rescued from Spam",
    blurb: "Real offers your spam filter hid, moved back to your inbox.",
    empty: "Genuine offers found in Spam land here.",
    bar: "border-l-rescue",
    chip: "border-rescue/40 bg-rescue-wash text-rescue",
  },
  {
    key: "quarantined",
    title: "Quarantined",
    blurb: "Fake offers and manipulation attempts, kept out of your inbox.",
    empty: "Fee demands, lookalike domains and hidden instructions land here.",
    bar: "border-l-stamp",
    chip: "border-stamp/40 bg-stamp-wash text-stamp",
  },
  {
    key: "verified",
    title: "Verified offers",
    blurb: "Real offers, labelled, with deadlines on your calendar.",
    empty: "Offers that pass all five checks land here.",
    bar: "border-l-inland",
    chip: "border-inland/40 bg-inland-wash text-inland-deep",
  },
  {
    key: "review",
    title: "Needs a look",
    blurb: "No red flags, but the employer couldn't be confirmed. Never auto-approved.",
    empty: "Offers FreshStart can't confirm either way land here.",
    bar: "border-l-caution",
    chip: "border-caution/40 bg-caution-wash text-caution",
  },
];

const ALLOWED = [
  "Label an email",
  "Quarantine a fake offer",
  "Move a real offer out of Spam",
  "Save a follow-up draft",
  "Add a deadline reminder",
];
const NEVER = ["Send email", "Delete email", "Open links in emails", "Fill in forms"];

function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

function RescueWhy({ email }: { email: RunEmail }) {
  const due = email.actions
    .filter((a) => a.action_type === "create_calendar_event" && typeof a.detail.due_at === "string")
    .map((a) => new Date(a.detail.due_at as string))
    .filter((d) => !Number.isNaN(d.getTime()))
    .sort((x, y) => x.getTime() - y.getTime())[0];
  const dueText = due?.toLocaleString("en-IN", {
    day: "numeric",
    month: "long",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });
  return (
    <div className="rounded-lg bg-rescue-wash p-4 text-sm leading-relaxed text-ink">
      <p className="font-display text-base font-bold text-rescue">Why this matters</p>
      <p className="mt-1">
        The spam filter hid a genuine offer. Most freshers never open Spam, so this one would have
        gone unseen.
      </p>
      {dueText && (
        <p className="mt-2">
          It has to be accepted by <strong>{dueText} IST</strong>. FreshStart moved it back to the
          inbox and put that deadline on the calendar.
        </p>
      )}
    </div>
  );
}

export default function RunPage() {
  const [runId, setRunId] = useState<string | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [emails, setEmails] = useState<RunEmail[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [stopped, setStopped] = useState(false);
  const [locked, setLocked] = useState(false);
  const [server, setServer] = useState<"waking" | "ready" | "down">("waking");
  const fetchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Free hosting sleeps when idle: wake the API on page load and say so.
  useEffect(() => {
    let ignore = false;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 90_000);
    fetch(`${API_URL}/health`, { signal: ctrl.signal })
      .then((r) => !ignore && setServer(r.ok ? "ready" : "down"))
      .catch(() => !ignore && setServer("down"))
      .finally(() => clearTimeout(timer));
    return () => {
      ignore = true;
      clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    if (!runId) return;
    const activeRunId: string = runId;
    let ignore = false;
    let es: EventSource | null = null;

    async function fetchRunData() {
      try {
        const res = await fetch(`${API_URL}/runs/${encodeURIComponent(activeRunId)}`);
        if (!res.ok) return;
        const data = await res.json();
        if (!ignore && data.success && Array.isArray(data.data?.emails)) {
          setEmails(data.data.emails as RunEmail[]);
        }
      } catch {
        // The API may be briefly unreachable; the next event retries.
      }
    }

    // Coalesce bursts of "email done" events into one refresh.
    function scheduleFetch() {
      if (fetchTimer.current) return;
      fetchTimer.current = setTimeout(() => {
        fetchTimer.current = null;
        fetchRunData();
      }, 250);
    }

    // Load the final data before declaring the run finished, so the status
    // line never announces a partial count.
    function finish() {
      es?.close();
      fetchRunData().finally(() => !ignore && setIsRunning(false));
    }

    try {
      es = new EventSource(`${API_URL}/runs/${encodeURIComponent(activeRunId)}/events`);
      es.onmessage = (event) => {
        try {
          const ev: TraceEvent = JSON.parse(event.data);
          setEvents((prev) => [...prev, ev]);
          if (ev.node === "log") scheduleFetch();
        } catch {
          // Ignore keepalives and malformed events.
        }
      };
      es.addEventListener("done", finish);
      es.onerror = finish;
    } catch {
      // No EventSource (tests): fall back to a single fetch.
    }
    fetchRunData();

    return () => {
      ignore = true;
      es?.close();
      if (fetchTimer.current) clearTimeout(fetchTimer.current);
      fetchTimer.current = null;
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
        body: JSON.stringify({ mailbox: "fixture", privacy_mode: false }),
      });
      const data = await res.json();
      setServer("ready");
      if (data.success && data.data?.run_id) {
        setRunId(data.data.run_id);
      } else if (res.status === 423) {
        setStopped(true);
        setLocked(true);
        setIsRunning(false);
        setErrorMsg(
          "The kill switch is on, so new runs are refused. Whoever pressed it can re-arm it with their one-time token, or it clears when the server restarts. You can also run FreshStart yourself offline with make replay.",
        );
      } else {
        setErrorMsg(data.error ?? "The run didn't start. Try again.");
        setIsRunning(false);
      }
    } catch {
      setErrorMsg(
        `Can't reach the FreshStart API at ${API_URL}. It may still be waking up; wait a few seconds and try again.`,
      );
      setIsRunning(false);
    }
  }

  const byTray = useMemo(() => {
    const groups: Record<Tray, RunEmail[]> = {
      quarantined: [],
      rescued: [],
      verified: [],
      review: [],
      ignored: [],
    };
    for (const em of emails) groups[trayOf(em)].push(em);
    return groups;
  }, [emails]);

  const checked = events.filter((e) => e.node === "log").length;
  const offers = emails.length - byTray.ignored.length;
  const hasResults = emails.length > 0;
  const killedMidRun = stopped && !locked && hasResults;

  let statusText = "";
  if (isRunning) statusText = `Checking emails: ${checked} done so far.`;
  else if (killedMidRun)
    statusText = `Stopped by the kill switch after ${plural(emails.length, "email")}. Nothing else was touched.`;
  else if (hasResults)
    statusText = `Checked ${plural(emails.length, "email")}: ${plural(offers, "job offer")} and ${plural(byTray.ignored.length, "other email")}.`;
  else if (server === "waking")
    statusText = "Waking the demo server (free hosting, can take up to a minute)...";
  else if (server === "down") statusText = "The demo server isn't answering yet. Try Run in a few seconds.";

  return (
    <div className="min-h-screen">
      <SiteHeader current="/" />

      <main className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-x-10 gap-y-8 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-[auto_auto_1fr]">
        {/* Hero */}
        <section aria-labelledby="page-title" className="lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <h1
            id="page-title"
            className="font-display text-5xl font-extrabold tracking-tight text-ink sm:text-6xl"
          >
            FreshStart
          </h1>
          <p className="mt-3 max-w-[38ch] font-display text-2xl font-semibold leading-snug text-ink">
            No fake offer gets in. No real one gets missed.
          </p>
          <p className="mt-3 max-w-[62ch] leading-relaxed text-muted">
            An inbox guard for freshers in placement season. It reads every new email on its own,
            quarantines fake job offers that ask for money, moves real offers out of Spam, and puts
            acceptance deadlines on your calendar. Each decision comes with the evidence behind it.
          </p>

          <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
            <button
              type="button"
              onClick={handleStartRun}
              disabled={isRunning || stopped}
              className="rounded-md bg-inland px-5 py-3 font-display text-base font-bold text-white hover:bg-inland-deep disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isRunning ? "Checking the inbox..." : "Run on the demo inbox"}
            </button>
            <p className="max-w-[34ch] text-sm text-muted">
              19 sample emails, 11 of them job offers, from real scam patterns. No sign-in or API
              keys needed.
            </p>
          </div>

          <p role="status" className="mt-4 min-h-[1.5rem] text-sm font-medium text-ink">
            {statusText}
          </p>

          {hasResults && !isRunning && (
            <ul className="mt-2 flex flex-wrap gap-2" aria-label="Outcome counts">
              {TRAYS.map((t) => (
                <li key={t.key}>
                  <a
                    href={`#tray-${t.key}`}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-sm font-semibold ${t.chip}`}
                  >
                    <span className="font-display text-base">{byTray[t.key].length}</span> {t.title}
                  </a>
                </li>
              ))}
            </ul>
          )}

          {errorMsg && (
            <p role="alert" className="mt-3 rounded-md border border-stamp bg-stamp-wash px-3 py-2 text-sm text-stamp">
              {errorMsg}
            </p>
          )}
        </section>

        {/* Kill switch: right after the hero on phones, top right on desktop */}
        <section
          aria-labelledby="control-title"
          className="self-start rounded-lg border border-line bg-surface p-4 lg:col-start-2 lg:row-start-1"
        >
          <h2 id="control-title" className="font-display text-base font-bold">
            You stay in control
          </h2>
          <div className="mt-3">
            <KillButton
              apiBaseUrl={API_URL}
              locked={locked}
              onKilled={() => {
                setIsRunning(false);
                setStopped(true);
              }}
              onRearmed={() => {
                setStopped(false);
                setLocked(false);
                setErrorMsg(null);
              }}
            />
          </div>
          {runId && (
            <p className="mt-3 text-xs text-muted">
              Active run <span className="font-mono text-ink">{runId}</span>.{" "}
              <Link href={`/audit?run=${encodeURIComponent(runId)}`} className="font-medium text-inland-deep underline">
                See every step in the audit trail
              </Link>
            </p>
          )}
        </section>

        {/* Outcome trays */}
        <section aria-labelledby="results-title" className="min-w-0 lg:col-start-1 lg:row-start-3">
          <h2 id="results-title" className="font-display text-2xl font-bold">
            {hasResults || isRunning ? "What FreshStart did" : "Where the 19 emails will land"}
          </h2>
          {emails.some((em) => em.actions.some((a) => a.simulated)) && (
            <p className="mt-1 text-sm text-muted">
              Demo inbox: every action below is recorded in the audit trail but not applied to a
              real Gmail account. Connect Gmail and the same actions happen for real.
            </p>
          )}

          {!hasResults && !isRunning ? (
            <ul className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-2">
              {TRAYS.map((t) => (
                <li key={t.key} className={`border-l-4 bg-surface py-3 pl-4 pr-3 ${t.bar}`}>
                  <h3 className="font-display text-lg font-bold">{t.title}</h3>
                  <p className="text-sm text-muted">{t.empty}</p>
                </li>
              ))}
            </ul>
          ) : (
            <div className="mt-5 flex flex-col gap-8">
              {TRAYS.map((t) => {
                const items = byTray[t.key];
                return (
                  <section
                    key={t.key}
                    id={`tray-${t.key}`}
                    aria-labelledby={`tray-title-${t.key}`}
                    className={`scroll-mt-6 border-l-4 pl-4 ${t.bar}`}
                  >
                    <h3
                      id={`tray-title-${t.key}`}
                      className="flex items-baseline gap-2 font-display text-lg font-bold"
                    >
                      {t.title}{" "}
                      <span className="font-sans text-sm font-medium text-muted">
                        {items.length}
                        <span className="sr-only"> emails</span>
                      </span>
                    </h3>
                    <p className="text-sm text-muted">{t.blurb}</p>
                    <div className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
                      {items.length === 0 ? (
                        <p className="rounded-md border border-dashed border-line px-3 py-4 text-sm text-muted">
                          {isRunning ? "Nothing here yet." : t.empty}
                        </p>
                      ) : (
                        <>
                          {items.map((em) => (
                            <LetterCard key={em.id} email={em} />
                          ))}
                          {t.key === "rescued" && <RescueWhy email={items[0]} />}
                        </>
                      )}
                    </div>
                  </section>
                );
              })}
            </div>
          )}

          {byTray.ignored.length > 0 && (
            <details className="mt-6 rounded-lg border border-line bg-surface p-4">
              <summary className="cursor-pointer text-sm font-medium text-ink">
                {plural(byTray.ignored.length, "email")} weren&apos;t job offers and were left untouched
              </summary>
              <ul className="mt-2 space-y-1 text-sm text-muted">
                {byTray.ignored.map((em) => (
                  <li key={em.id}>
                    <span className="text-ink">{em.subject}</span>
                    {em.folder.toUpperCase() === "SPAM" && " (in Spam)"}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>

        {/* Limits + live trace: after the results on phones, beside them (sticky) on desktop */}
        <div className="flex min-w-0 flex-col gap-6 lg:sticky lg:top-6 lg:col-start-2 lg:row-span-2 lg:row-start-2 lg:self-start">
          <section aria-labelledby="limits-title" className="rounded-lg border border-line bg-surface p-4">
            <h2 id="limits-title" className="font-display text-base font-bold">
              What it can and can never do
            </h2>
            <div className="mt-3 grid grid-cols-2 gap-3 text-[13px]">
              <div>
                <h3 className="font-semibold text-rescue">It can</h3>
                <ul className="mt-1 space-y-0.5 text-ink">
                  {ALLOWED.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-stamp">It never can</h3>
                <ul className="mt-1 space-y-0.5 text-ink">
                  {NEVER.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </div>
            </div>
            <p className="mt-3 text-xs text-muted">
              Enforced in code by an action allowlist, not by asking the AI nicely.
            </p>
          </section>
          <TracePanel events={events} />
        </div>
      </main>
    </div>
  );
}
