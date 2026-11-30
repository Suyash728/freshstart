"use client";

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
}> = [
  {
    key: "rescued",
    title: "Rescued from Spam",
    blurb: "Real offers your spam filter hid, moved back to your inbox.",
    empty: "Genuine offers found in Spam land here.",
    bar: "border-l-rescue",
  },
  {
    key: "quarantined",
    title: "Quarantined",
    blurb: "Fake offers and manipulation attempts, kept out of your inbox.",
    empty: "Fee demands, lookalike domains and hidden instructions land here.",
    bar: "border-l-stamp",
  },
  {
    key: "verified",
    title: "Verified offers",
    blurb: "Real offers, labelled, with deadlines on your calendar.",
    empty: "Offers that pass all five checks land here.",
    bar: "border-l-inland",
  },
  {
    key: "review",
    title: "Needs a look",
    blurb: "No red flags, but the employer couldn't be confirmed. Never auto-approved.",
    empty: "Offers FreshStart can't confirm either way land here.",
    bar: "border-l-caution",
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
  const fetchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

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
      es.addEventListener("done", () => {
        setIsRunning(false);
        fetchRunData();
        es?.close();
      });
      es.onerror = () => {
        es?.close();
        setIsRunning(false);
        fetchRunData();
      };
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
      if (data.success && data.data?.run_id) {
        setRunId(data.data.run_id);
      } else {
        setErrorMsg(
          res.status === 423
            ? "The kill switch is on, so new runs are refused. An operator has to re-arm it first."
            : (data.error ?? "The run didn't start. Try again."),
        );
        setIsRunning(false);
      }
    } catch {
      setErrorMsg(
        `Can't reach the FreshStart API at ${API_URL}. Check that it's running, then try again.`,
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

  return (
    <div className="min-h-screen">
      <SiteHeader current="/" />

      <main className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-x-10 gap-y-8 px-4 py-8 sm:px-6 lg:grid-cols-[minmax(0,1fr)_21rem]">
        {/* Hero */}
        <section aria-labelledby="page-title" className="lg:col-start-1">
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
            {isRunning && `Checking emails: ${checked} done so far.`}
            {!isRunning && emails.length > 0 &&
              `Checked ${plural(emails.length, "email")}: ${plural(offers, "job offer")} and ${plural(byTray.ignored.length, "other email")}.`}
          </p>
          {errorMsg && (
            <p role="alert" className="mt-2 rounded-md border border-stamp bg-stamp-wash px-3 py-2 text-sm text-stamp">
              {errorMsg}
            </p>
          )}
        </section>

        {/* Safety rail: right after the hero on phones, top right on desktop */}
        <div className="lg:col-start-2 lg:row-start-1">
          <section aria-labelledby="control-title" className="rounded-lg border border-line bg-surface p-4">
            <h2 id="control-title" className="font-display text-base font-bold">
              You stay in control
            </h2>
            <div className="mt-3">
              <KillButton
                apiBaseUrl={API_URL}
                onKilled={() => {
                  setIsRunning(false);
                  setStopped(true);
                }}
              />
            </div>
            <div className="mt-4 grid grid-cols-2 gap-3 text-[13px]">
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
              {runId && (
                <>
                  {" "}
                  Active run: <span className="font-mono text-ink">{runId}</span>
                </>
              )}
            </p>
          </section>
        </div>


        {/* Outcome trays */}
        <section aria-labelledby="results-title" className="min-w-0 lg:col-start-1 lg:row-start-2">
          <h2 id="results-title" className="font-display text-2xl font-bold">
            What FreshStart did
          </h2>
          {emails.some((em) => em.actions.some((a) => a.simulated)) && (
            <p className="mt-1 text-sm text-muted">
              Demo inbox: every action below is recorded in the audit trail but not applied to a
              real Gmail account. Connect Gmail and the same actions happen for real.
            </p>
          )}
          <div className="mt-5 flex flex-col gap-8">
            {TRAYS.map((t) => {
              const items = byTray[t.key];
              return (
                <section
                  key={t.key}
                  aria-labelledby={`tray-${t.key}`}
                  className={`border-l-4 pl-4 ${t.bar}`}
                >
                  <h3 id={`tray-${t.key}`} className="flex items-baseline gap-2 font-display text-lg font-bold">
                    {t.title}
                    <span className="font-sans text-sm font-medium text-muted">{items.length}</span>
                  </h3>
                  <p className="text-sm text-muted">{t.blurb}</p>
                  <div className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-3 md:grid-cols-2">
                    {items.length === 0 ? (
                      <p className="rounded-md border border-dashed border-line px-3 py-4 text-sm text-muted">
                        {t.empty}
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

        {/* Live trace: after the results on phones, beside them (sticky) on desktop */}
        <div className="min-w-0 lg:sticky lg:top-6 lg:col-start-2 lg:row-start-2 lg:self-start">
          <TracePanel events={events} />
        </div>
      </main>
    </div>
  );
}
