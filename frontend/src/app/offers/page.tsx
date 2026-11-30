"use client";

import React, { useEffect, useState } from "react";
import { SiteHeader } from "@/components/SiteHeader";
import { API_URL } from "@/lib/api";

interface Deadline {
  title: string;
  due_at: string;
  simulated?: boolean;
}

interface OfferItem {
  id: string;
  email_id: string;
  employer: string;
  role: string;
  stage: string;
  last_mail_at: string;
  last_followup_at?: string | null;
  created_at: string;
  deadlines?: Deadline[];
}

function daysLeft(iso: string, now: Date): number | null {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return Math.ceil((d.getTime() - now.getTime()) / 86_400_000);
}

function fmtDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString("en-IN", {
        weekday: "short",
        day: "numeric",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
        timeZone: "Asia/Kolkata",
      });
}

export default function OffersPage() {
  const [offers, setOffers] = useState<OfferItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [now] = useState(() => new Date());

  useEffect(() => {
    let ignore = false;
    async function loadOffers() {
      try {
        const res = await fetch(`${API_URL}/offers`);
        const data = await res.json();
        if (!ignore && data.success && data.data?.offers) setOffers(data.data.offers);
      } catch {
        // API unreachable: keep the empty state.
      } finally {
        if (!ignore) setIsLoading(false);
      }
    }
    loadOffers();
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <div className="min-h-screen">
      <SiteHeader current="/offers" />
      <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6">
        <section aria-labelledby="offers-title">
          <h1 id="offers-title" className="font-display text-4xl font-extrabold tracking-tight">
            Verified Offers & Deadlines
          </h1>
          <p className="mt-2 max-w-[66ch] leading-relaxed text-muted">
            Only offers that passed every check appear here: the employer&apos;s official domain, an
            established sender domain, valid sender authentication, no lookalike, and no request
            for money. Acceptance deadlines become calendar reminders a day ahead, in IST.
          </p>
        </section>

        {offers.length > 0 && (
          <p className="text-sm font-medium text-ink">
            {offers.length} verified {offers.length === 1 ? "offer" : "offers"},{" "}
            {offers.reduce((n, o) => n + (o.deadlines?.length ?? 0), 0)} upcoming deadlines on the
            calendar, {offers.filter((o) => o.last_followup_at).length} follow-up draft saved (never
            sent).
          </p>
        )}

        {offers.length === 0 ? (
          <p className="rounded-lg border border-dashed border-line bg-surface px-4 py-10 text-center text-muted">
            {isLoading
              ? "Loading verified offers..."
              : "No verified offers recorded yet. Run FreshStart on the demo inbox from the Live run page."}
          </p>
        ) : (
          <ul className="grid gap-4 md:grid-cols-2">
            {offers.map((off) => (
              <li key={off.id}>
                <article
                  aria-labelledby={`offer-${off.id}`}
                  className="h-full rounded-lg border border-line border-l-4 border-l-inland bg-surface p-5"
                >
                  <h2 id={`offer-${off.id}`} className="font-display text-xl font-bold text-ink">
                    {off.employer}
                  </h2>
                  <p className="text-sm font-medium text-inland-deep">{off.role}</p>

                  <h3 className="mt-4 text-xs font-semibold text-muted">Accept by (reminder set for the day before)</h3>
                  {off.deadlines && off.deadlines.length > 0 ? (
                    <ol className="mt-1 space-y-2">
                      {off.deadlines.map((d) => {
                        const left = daysLeft(d.due_at, now);
                        const urgent = left !== null && left <= 3;
                        return (
                          <li key={d.due_at} className="flex items-baseline justify-between gap-3 text-sm">
                            <span className="text-ink">{fmtDate(d.due_at)}</span>
                            {left !== null && (
                              <span className={urgent ? "font-semibold text-stamp" : "text-muted"}>
                                {left <= 0 ? "today" : `${left} ${left === 1 ? "day" : "days"} left`}
                              </span>
                            )}
                          </li>
                        );
                      })}
                    </ol>
                  ) : (
                    <p className="mt-1 text-sm text-muted">
                      No upcoming deadline. Past deadlines don&apos;t get reminders.
                    </p>
                  )}

                  {off.last_followup_at && (
                    <p className="mt-4 rounded-md bg-caution-wash px-3 py-2 text-sm text-caution">
                      This employer went quiet, so a polite follow-up draft is waiting in Drafts. It
                      was not sent.
                    </p>
                  )}
                </article>
              </li>
            ))}
          </ul>
        )}
      </main>
    </div>
  );
}
