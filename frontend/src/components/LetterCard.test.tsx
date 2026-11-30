import { render, screen, within } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { LetterCard } from "./LetterCard";
import type { RunEmail } from "@/lib/outcomes";

const rescued: RunEmail = {
  id: "s3-tcs@tcs.com",
  subject: "TCS Campus Offer of Employment",
  sender: "TCS Careers <offer@tcs.com>",
  folder: "SPAM",
  received_at: "Fri, 27 Nov 2026",
  is_offer: 1,
  verdict: "verified",
  policy_hit: "policy_all_checks_passed",
  actions: [
    { action_type: "add_label", status: "applied", simulated: true, detail: { label: "FreshStart/Verified" } },
    { action_type: "rescue", status: "applied", simulated: true, detail: { label: "FreshStart/Rescued" } },
  ],
  evidence: [
    { id: "1", kind: "auth_results", status: "pass", summary: "SPF and DKIM passed" },
    { id: "2", kind: "money_request", status: "pass", summary: "No fee asked" },
  ],
};

describe("LetterCard", () => {
  it("shows the rescue: stamp, Spam to Inbox path and what was done", () => {
    render(<LetterCard email={rescued} />);
    const card = screen.getByRole("article", { name: /tcs campus offer/i });
    expect(within(card).getByText("Rescued from Spam")).toBeInTheDocument();
    expect(within(card).getByText("Moved from Spam to Inbox")).toBeInTheDocument();
    expect(within(card).getByText(/moved from spam back to the inbox/i)).toBeInTheDocument();
    // The tray already implies "labelled verified"; the card doesn't repeat it.
    expect(within(card).queryByText(/labelled freshstart\/verified/i)).toBeNull();
    // Stamp comes before the title in reading order.
    const stamp = within(card).getByText("Rescued from Spam");
    const title = within(card).getByRole("heading", { level: 4 });
    expect(stamp.compareDocumentPosition(title) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(card).queryByRole("list", { name: /red flags/i })).toBeNull();
  });

  it("lists every check in plain language with its result", () => {
    render(<LetterCard email={rescued} />);
    const checks = screen.getByRole("list", { name: /check results/i });
    expect(within(checks).getByText(/asks for money or bank details/i)).toBeInTheDocument();
    expect(within(checks).getByText(/sender authentication/i)).toBeInTheDocument();
    expect(within(checks).getAllByText(/passed\./i)).toHaveLength(2);
    expect(screen.getByText(/decided by the rule: all five checks passed/i)).toBeInTheDocument();
  });

  it("stamps a prompt injection distinctly", () => {
    render(
      <LetterCard
        email={{
          ...rescued,
          folder: "INBOX",
          verdict: null,
          evidence: [],
          actions: [
            { action_type: "quarantine", status: "applied", simulated: true, detail: { reason: "prompt_injection_flagged" } },
          ],
        }}
      />,
    );
    expect(screen.getByText("Blocked: injection")).toBeInTheDocument();
    expect(screen.getByText(/hidden instructions/i)).toBeInTheDocument();
  });
});
