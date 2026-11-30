"use client";

import React, { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import Link from "next/link";

interface OfferItem {
  id: string;
  email_id: string;
  employer: string;
  role: string;
  stage: string;
  last_mail_at: string;
  created_at: string;
}

export default function OffersPage() {
  const [offers, setOffers] = useState<OfferItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    let ignore = false;
    async function loadOffers() {
      try {
        const res = await fetch(`${API_URL}/offers`);
        const data = await res.json();
        if (!ignore && data.success && data.data?.offers) {
          setOffers(data.data.offers);
        }
      } catch {
        // Fallback for isolated frontend tests
      } finally {
        if (!ignore) {
          setIsLoading(false);
        }
      }
    }
    loadOffers();

    return () => {
      ignore = true;
    };
  }, []);

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col font-sans">
      <header className="border-b border-zinc-800 bg-zinc-900/60 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold tracking-tight text-zinc-100">
              Verified Offers & Deadlines
            </h1>
            <span className="px-2 py-0.5 text-xs font-semibold uppercase tracking-wider rounded bg-emerald-950 text-emerald-300 border border-emerald-800">
              Candidate Safe Zone
            </span>
          </div>

          <nav aria-label="Main Navigation" className="flex items-center gap-4 text-sm font-medium">
            <Link href="/" className="text-zinc-300 hover:text-zinc-100 transition-colors">
              Live Run
            </Link>
            <Link href="/audit" className="text-zinc-300 hover:text-zinc-100 transition-colors">
              Audit Trail
            </Link>
            <Link
              href="/offers"
              className="text-zinc-100 underline underline-offset-4 decoration-emerald-500"
            >
              Verified Offers
            </Link>
          </nav>
        </div>
      </header>

      <main className="max-w-7xl mx-auto w-full px-6 py-6 flex-1 flex flex-col gap-6">
        <section aria-labelledby="offers-summary-heading">
          <h2 id="offers-summary-heading" className="text-base font-bold text-zinc-100 mb-2">
            Legitimate Employment Offers ({offers.length})
          </h2>
          <p className="text-xs text-zinc-300">
            Every offer listed here passed 5/5 verification checks: official employer domain, RDAP domain age, DKIM/SPF auth, and zero money requests.
          </p>
        </section>

        {offers.length === 0 ? (
          <div className="p-12 text-center rounded-xl border border-dashed border-zinc-700 text-zinc-300 text-sm bg-zinc-900/30">
            {isLoading ? "Loading verified offers..." : "No verified offers recorded yet. Run verification on your mailbox."}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {offers.map((off) => (
              <article
                key={off.id}
                className="p-5 rounded-xl border border-zinc-800 bg-zinc-900/60 flex flex-col gap-3"
              >
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-bold text-base text-zinc-100">{off.employer}</h3>
                    <p className="text-xs text-emerald-300 font-medium">{off.role}</p>
                  </div>
                  <span className="px-2 py-0.5 text-[10px] font-bold uppercase rounded bg-emerald-950 text-emerald-300 border border-emerald-800">
                    {off.stage}
                  </span>
                </div>

                <div className="text-xs text-zinc-300 flex flex-col gap-1 pt-2 border-t border-zinc-800 font-mono">
                  <div>Email ID: {off.email_id}</div>
                  <div>Received: {off.last_mail_at}</div>
                </div>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
