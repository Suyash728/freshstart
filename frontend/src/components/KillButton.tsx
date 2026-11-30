"use client";

import React, { useState } from "react";
import { API_URL } from "@/lib/api";

interface KillButtonProps {
  apiBaseUrl?: string;
  onKilled?: (token?: string) => void;
  onRearmed?: () => void;
  /** The server reported the lock (HTTP 423) even though this page didn't press Kill. */
  locked?: boolean;
}

export function KillButton({ apiBaseUrl = API_URL, onKilled, onRearmed, locked = false }: KillButtonProps) {
  const [status, setStatus] = useState<"armed" | "stopping" | "stopped">("armed");
  const [token, setToken] = useState<string | null>(null);
  const [rearmError, setRearmError] = useState<string | null>(null);

  async function handleKill() {
    if (status !== "armed" || locked) return;
    setStatus("stopping");
    try {
      const res = await fetch(`${apiBaseUrl}/kill`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const data = await res.json();
      setStatus("stopped");
      if (data.success) {
        setToken(data.data?.token ?? null);
        onKilled?.(data.data?.token);
      }
    } catch {
      // Fail safe: show STOPPED even if the network call failed.
      setStatus("stopped");
    }
  }

  async function handleRearm() {
    if (!token) return;
    setRearmError(null);
    try {
      const res = await fetch(`${apiBaseUrl}/kill/rearm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const data = await res.json();
      if (data.success) {
        setToken(null);
        setStatus("armed");
        onRearmed?.();
      } else {
        setRearmError("Re-arm was refused. The token may already have been used.");
      }
    } catch {
      setRearmError("Couldn't reach the API to re-arm. Try again.");
    }
  }

  // The server's lock (seen as HTTP 423) wins over this page's own state.
  const stopped = status === "stopped" || (locked && !token);
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={handleKill}
        disabled={stopped}
        className={`w-full rounded-md px-4 py-3 font-display text-base font-bold transition-colors ${
          stopped
            ? "cursor-not-allowed border-2 border-stamp bg-stamp-wash text-stamp"
            : status === "stopping"
              ? "bg-stamp text-white"
              : "bg-stamp text-white hover:bg-[#8F1B12]"
        }`}
      >
        {stopped ? "STOPPED" : status === "stopping" ? "STOPPING..." : "Emergency Kill Switch"}
      </button>
      <p className="text-xs text-muted" aria-live="assertive">
        {stopped
          ? token
            ? "Everything is halted and new runs are refused. You pressed it, so you hold the one-time token to re-arm."
            : "Everything is halted and new runs are refused until someone with the one-time token re-arms it."
          : "One press stops the run mid-step and locks the agent. No confirmation dialog."}
      </p>
      {stopped && token && (
        <button
          type="button"
          onClick={handleRearm}
          className="w-full rounded-md border border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-paper"
        >
          Re-arm with your one-time token
        </button>
      )}
      {rearmError && (
        <p role="alert" className="text-xs text-stamp">
          {rearmError}
        </p>
      )}
    </div>
  );
}
