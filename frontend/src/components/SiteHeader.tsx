"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { API_URL } from "@/lib/api";

const NAV = [
  { href: "/", label: "Live run" },
  { href: "/offers", label: "Offers & deadlines" },
  { href: "/audit", label: "Audit trail" },
] as const;

export function SiteHeader({ current }: { current: "/" | "/offers" | "/audit" }) {
  const [mode, setMode] = useState<string | null>(null);
  useEffect(() => {
    let ignore = false;
    fetch(`${API_URL}/health`)
      .then((r) => r.json())
      .then((d) => !ignore && setMode(d?.data?.mode ?? null))
      .catch(() => undefined);
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2 font-display text-lg font-bold text-ink">
          <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none">
            <rect x="2.5" y="5" width="19" height="14" rx="2" stroke="#2449A8" strokeWidth="2" />
            <path d="M3 6.5l9 6.5 9-6.5" stroke="#2449A8" strokeWidth="2" />
            <circle cx="18.5" cy="17.5" r="4.5" fill="#17663F" />
            <path d="M16.6 17.6l1.3 1.3 2.5-2.7" stroke="#fff" strokeWidth="1.6" />
          </svg>
          FreshStart
        </Link>
        {mode === "replay" && (
          <p className="order-last w-full rounded-md bg-caution-wash px-2.5 py-1 text-xs font-medium text-caution sm:order-none sm:w-auto">
            Demo inbox: actions are simulated, nothing touches a real mailbox
          </p>
        )}
        <nav aria-label="Main" className="flex flex-wrap gap-1 text-sm font-medium">
          {NAV.map((item) => {
            const active = item.href === current;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`rounded-md px-3 py-1.5 ${
                  active ? "bg-inland-wash text-inland-deep" : "text-muted hover:text-ink"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
