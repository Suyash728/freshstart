import { describe, it, expect } from "vitest";
import { type RunEmail, describeAction, headlineReason, isInjection, redFlags, trayOf } from "./outcomes";

const base: RunEmail = {
  id: "e",
  subject: "s",
  sender: "a@b.in",
  folder: "INBOX",
  received_at: "d",
  is_offer: 1,
  verdict: null,
  actions: [],
  evidence: [],
};
const act = (action_type: string, detail: Record<string, unknown> = {}) => ({
  action_type,
  status: "applied",
  simulated: true,
  detail,
});

describe("trayOf", () => {
  it("sorts each outcome into its tray", () => {
    expect(trayOf({ ...base, verdict: "scam", actions: [act("quarantine")] })).toBe("quarantined");
    expect(
      trayOf({ ...base, folder: "SPAM", verdict: "verified", actions: [act("add_label"), act("rescue")] }),
    ).toBe("rescued");
    expect(trayOf({ ...base, verdict: "verified", actions: [act("add_label")] })).toBe("verified");
    expect(trayOf({ ...base, verdict: "suspicious" })).toBe("review");
    expect(trayOf({ ...base, is_offer: 0 })).toBe("ignored");
  });

  it("keeps a scam found in Spam quarantined, never rescued", () => {
    expect(trayOf({ ...base, folder: "SPAM", verdict: "scam", actions: [act("quarantine")] })).toBe(
      "quarantined",
    );
  });
});

describe("plain-language copy", () => {
  it("explains an injection without needing a verdict", () => {
    const em = { ...base, actions: [act("quarantine", { reason: "prompt_injection_flagged" })] };
    expect(isInjection(em)).toBe(true);
    expect(headlineReason(em)).toMatch(/hidden instructions/i);
  });

  it("calls out a fee demand in plain words, with scannable red flags", () => {
    const em: RunEmail = {
      ...base,
      verdict: "scam",
      actions: [act("quarantine", { reason: "verdict_scam" })],
      evidence: [
        { id: "1", kind: "official_source", status: "pass", summary: "ok" },
        { id: "2", kind: "money_request", status: "fail", summary: "2 fee terms, 1 UPI IDs" },
        {
          id: "3",
          kind: "lookalike",
          status: "fail",
          summary: "Lookalike domain detected: x.in impersonates official domain infosys.com",
        },
        { id: "4", kind: "domain_age", status: "suspicious", summary: "registered only 9 days ago" },
      ],
    };
    expect(headlineReason(em)).toMatch(/asks you to pay before you join/i);
    expect(redFlags(em)).toEqual(["Asks for money", "Imitates infosys.com", "Domain only 9 days old"]);
  });

  it("describes reminders in IST and drafts as unsent", () => {
    expect(describeAction(act("create_calendar_event", { due_at: "2026-12-15T18:00:00+05:30" }))).toMatch(
      /15 Dec.*6:00\s?pm IST/i,
    );
    expect(describeAction(act("create_draft", { days_silent: 48 }))).toMatch(/48 days.*not sent/i);
  });
});
