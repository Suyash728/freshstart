/** Single source of truth for the API base URL (FastAPI serves on :8787). */
export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8787";

export type ApiResponse<T> = {
  success: boolean;
  data: T | null;
  error: string | null;
};

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<ApiResponse<T>> {
  try {
    const response = await fetch(`${API_URL}${endpoint}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
      cache: "no-store",
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(result.error || `HTTP ${response.status}`);
    }

    return result as ApiResponse<T>;
  } catch (error) {
    return {
      success: false,
      data: null,
      error: error instanceof Error ? error.message : "API connection failed",
    };
  }
}

export const api = {
  health: () => request<{ status: string; mailbox: string; mode: string }>("/health"),

  startRun: (mailbox = "fixture", privacy_mode = false) =>
    request<{ run_id: string; status: string; mailbox: string; mode: string }>(
      "/runs",
      {
        method: "POST",
        body: JSON.stringify({ mailbox, privacy_mode }),
      }
    ),

  getRun: (runId: string) => request(`/runs/${encodeURIComponent(runId)}`),

  getAudit: () => request<{ rows: unknown[]; next_cursor: number | null }>("/audit"),

  getOffers: () => request<{ offers: unknown[] }>("/offers"),

  kill: () => request("/kill", { method: "POST" }),

  rearm: (token: string) =>
    request("/kill/rearm", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
};
