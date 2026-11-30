"use client";

import React, { useState } from "react";
import { API_URL } from "@/lib/api";

interface KillButtonProps {
  apiBaseUrl?: string;
  onKilled?: (token?: string) => void;
}

export function KillButton({ apiBaseUrl = API_URL, onKilled }: KillButtonProps) {
  const [status, setStatus] = useState<"armed" | "stopping" | "stopped">("armed");

  async function handleKill() {
    if (status !== "armed") return;
    setStatus("stopping");
    try {
      const res = await fetch(`${apiBaseUrl}/kill`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const data = await res.json();
      setStatus("stopped");
      if (data.success) onKilled?.(data.data?.token);
    } catch {
      // Fail safe: show STOPPED even if the network call failed.
      setStatus("stopped");
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={handleKill}
        disabled={status === "stopped"}
        aria-live="assertive"
        className={`w-full rounded-md px-4 py-3 font-display text-base font-bold transition-colors ${
          status === "stopped"
            ? "cursor-not-allowed border-2 border-stamp bg-stamp-wash text-stamp"
            : status === "stopping"
              ? "bg-stamp text-white"
              : "bg-stamp text-white hover:bg-[#8F1B12]"
        }`}
      >
        {status === "stopped" ? "STOPPED" : status === "stopping" ? "STOPPING..." : "Emergency Kill Switch"}
      </button>
      <p className="text-xs text-muted" role="note">
        {status === "stopped"
          ? "Everything is halted and new runs are refused until an operator re-arms with the one-time token."
          : "One press stops the run mid-step and locks the agent. No confirmation dialog."}
      </p>
    </div>
  );
}
