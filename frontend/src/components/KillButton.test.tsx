import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { KillButton } from "./KillButton";

describe("KillButton", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders with armed state and triggers stop on click", async () => {
    const onKilled = vi.fn();
    global.fetch = vi.fn().mockResolvedValue({
      json: async () => ({
        success: true,
        data: { status: "stopped", token: "secret-token" },
        error: null,
      }),
    } as unknown as Response);

    render(<KillButton onKilled={onKilled} />);

    const btn = screen.getByRole("button", { name: /emergency kill switch/i });
    expect(btn).toBeInTheDocument();
    expect(btn).toHaveTextContent("Emergency Kill Switch");
    expect(btn).not.toBeDisabled();

    fireEvent.click(btn);

    await waitFor(() => {
      expect(btn).toHaveTextContent("STOPPED");
      expect(btn).toBeDisabled();
    });

    expect(onKilled).toHaveBeenCalledWith("secret-token");
  });

  it("fails safe to STOPPED even when network fails", async () => {
    global.fetch = vi.fn().mockRejectedValue(new Error("Network failed"));

    render(<KillButton />);
    const btn = screen.getByRole("button", { name: /emergency kill switch/i });
    fireEvent.click(btn);

    await waitFor(() => {
      expect(btn).toHaveTextContent("STOPPED");
      expect(btn).toBeDisabled();
    });
  });

  it("lets the person who pressed it re-arm with the returned token", async () => {
    const onRearmed = vi.fn();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ json: async () => ({ success: true, data: { token: "tok-1" } }) })
      .mockResolvedValueOnce({ json: async () => ({ success: true, data: { status: "rearmed" } }) });
    global.fetch = fetchMock as unknown as typeof fetch;

    render(<KillButton apiBaseUrl="http://api" onRearmed={onRearmed} />);
    fireEvent.click(screen.getByRole("button", { name: /emergency kill switch/i }));
    fireEvent.click(await screen.findByRole("button", { name: /re-arm with your one-time token/i }));

    await waitFor(() => expect(onRearmed).toHaveBeenCalled());
    expect(fetchMock.mock.calls[1][0]).toBe("http://api/kill/rearm");
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ token: "tok-1" });
    expect(screen.getByRole("button", { name: /emergency kill switch/i })).not.toBeDisabled();
  });
});
