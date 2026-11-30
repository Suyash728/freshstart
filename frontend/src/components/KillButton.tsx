"use client";

import React, { useState } from "react";
import { API_URL } from "@/lib/api";

interface KillButtonProps {
  apiBaseUrl?: string;
  onKilled?: (token?: string) => void;
}

export function KillButton({
  apiBaseUrl = API_URL,
  onKilled,
}: KillButtonProps) {
  const [status, setStatus] = useState<"armed" | "stopping" | "stopped">("armed");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleKill() {
    if (status !== "armed") return;
    setStatus("stopping");
    setErrorMsg(null);

    try {
      const res = await fetch(`${apiBaseUrl}/kill`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const data = await res.json();
      if (data.success) {
        setStatus("stopped");
        onKilled?.(data.data?.token);
      } else {
        setStatus("stopped");
      }
    } catch {
      setStatus("stopped");
    }
  }

  return (
    <div className="flex flex-col items-start gap-1">
      <button
        type="button"
        onClick={handleKill}
        disabled={status === "stopped"}
        aria-live="assertive"
        className={`px-4 py-2 font-semibold text-sm rounded transition-colors focus:outline-none focus:ring-2 focus:ring-offset-2 ${
          status === "stopped"
            ? "bg-zinc-800 text-zinc-300 cursor-not-allowed border border-zinc-700"
            : status === "stopping"
              ? "bg-red-700 text-white animate-pulse"
              : "bg-red-600 hover:bg-red-700 active:bg-red-800 text-white shadow focus:ring-red-400"
        }`}
      >
        {status === "stopped"
          ? "STOPPED"
          : status === "stopping"
            ? "STOPPING..."
            : "Emergency Kill Switch"}
      </button>
      {errorMsg && (
        <span className="text-xs text-rose-300 font-medium" role="alert">
          {errorMsg}
        </span>
      )}
    </div>
  );
}
