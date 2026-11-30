import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import RunPage from "./page";

describe("RunPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("says what FreshStart is for and offers one clear action", () => {
    render(<RunPage />);
    expect(screen.getByRole("heading", { level: 1, name: "FreshStart" })).toBeInTheDocument();
    expect(screen.getByText(/no fake offer gets in/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /run on the demo inbox/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /emergency kill switch/i })).toBeInTheDocument();
    // Empty trays explain what will land in them.
    expect(screen.getByRole("heading", { name: /rescued from spam/i })).toBeInTheDocument();
    expect(screen.getByText(/genuine offers found in spam land here/i)).toBeInTheDocument();
  });

  it("starts a run and shows its id", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ success: true, data: { run_id: "run-test-123", status: "running" } }),
    } as unknown as Response);

    render(<RunPage />);
    fireEvent.click(screen.getByRole("button", { name: /run on the demo inbox/i }));

    await waitFor(() => {
      expect(screen.getByText(/active run/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /see every step in the audit trail/i })).toHaveAttribute("href", "/audit?run=run-test-123");
      expect(screen.getByText("run-test-123")).toBeInTheDocument();
    });
  });

  it("explains a locked kill switch instead of a raw 423", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 423,
      json: async () => ({ success: false, data: null, error: "kill switch lock active" }),
    } as unknown as Response);

    render(<RunPage />);
    fireEvent.click(screen.getByRole("button", { name: /run on the demo inbox/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/kill switch is on/i);
    // A visitor who didn't press Kill sees the locked state, not an armed button.
    expect(screen.getByRole("button", { name: "STOPPED" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: /re-arm/i })).toBeNull();
  });
});
