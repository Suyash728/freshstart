import { render, screen, waitFor, fireEvent, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import AuditPage from "./page";

describe("AuditPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders audit page title and loads audit entries", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      json: async () => ({
        success: true,
        data: {
          rows: [
            {
              id: 1,
              ts: "2026-11-27T10:00:00Z",
              run_id: "run-fixture",
              node: "verify",
              kind: "saw",
              payload: { email_id: "s1@example.com" },
            },
          ],
          next_cursor: null,
        },
      }),
    } as unknown as Response);

    render(<AuditPage />);

    expect(screen.getByRole("heading", { name: /audit/i })).toBeInTheDocument();
    await waitFor(() => {
      const table = screen.getByRole("table", { name: /audit log/i });
      expect(within(table).getByText("run-fixture")).toBeInTheDocument();
      expect(within(table).getByText("verify")).toBeInTheDocument();
      expect(within(table).getByText("saw")).toBeInTheDocument();
    });
  });

  it("filters audit rows by run id", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      json: async () => ({
        success: true,
        data: {
          audit: [],
          has_more: false,
        },
      }),
    } as unknown as Response);

    render(<AuditPage />);

    const input = screen.getByLabelText(/filter by run id/i);
    expect(input).toBeInTheDocument();
    fireEvent.change(input, { target: { value: "run-01" } });
    expect(input).toHaveValue("run-01");
  });
});
