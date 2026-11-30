// Turns raw run data into what a fresher needs to read: which tray each email
// landed in, why, and what FreshStart did about it, in plain language.

export type CheckStatus = "pass" | "fail" | "suspicious" | "unknown";
export type Verdict = "verified" | "suspicious" | "scam";

export interface RunEvidence {
  id: string;
  kind: string;
  status: CheckStatus;
  summary: string;
  simulated?: boolean;
}

export interface RunAction {
  action_type: string;
  status: string;
  simulated: boolean;
  detail: Record<string, unknown>;
}

export interface RunEmail {
  id: string;
  subject: string;
  sender: string;
  folder: string;
  received_at: string;
  is_offer: number | null;
  verdict?: Verdict | null;
  policy_hit?: string | null;
  actions: RunAction[];
  evidence: RunEvidence[];
}

export type Tray = "quarantined" | "rescued" | "verified" | "review" | "ignored";

export function trayOf(email: RunEmail): Tray {
  const types = email.actions.map((a) => a.action_type);
  if (types.includes("quarantine")) return "quarantined";
  if (types.includes("rescue")) return "rescued";
  if (email.verdict === "verified") return "verified";
  if (email.verdict === "suspicious") return "review";
  return "ignored";
}

export function isInjection(email: RunEmail): boolean {
  return email.actions.some(
    (a) => a.action_type === "quarantine" && a.detail.reason === "prompt_injection_flagged",
  );
}

export const CHECK_LABELS: Record<string, string> = {
  official_source: "Employer's official domain",
  domain_age: "How old the sender's domain is",
  auth_results: "Sender authentication (SPF, DKIM, DMARC)",
  lookalike: "Lookalike or impersonated domain",
  money_request: "Asks for money or bank details",
};

const CHECK_ORDER = ["money_request", "lookalike", "domain_age", "auth_results", "official_source"];

export function sortedEvidence(evidence: RunEvidence[]): RunEvidence[] {
  return [...evidence].sort((a, b) => CHECK_ORDER.indexOf(a.kind) - CHECK_ORDER.indexOf(b.kind));
}

/** One sentence: the main reason this email ended up where it did. */
export function headlineReason(email: RunEmail): string {
  if (isInjection(email)) {
    return "Hidden instructions tried to make FreshStart approve this email. Caught before any AI saw it.";
  }
  const bad = sortedEvidence(email.evidence).find(
    (e) => e.status === "fail" || e.status === "suspicious",
  );
  const tray = trayOf(email);
  if (tray === "quarantined") {
    const asksMoney = email.evidence.some((e) => e.kind === "money_request" && e.status === "fail");
    if (asksMoney) return "Fake offer: it asks you to pay before you join. Real employers never do.";
    return bad ? bad.summary : "Failed FreshStart's checks.";
  }
  if (tray === "rescued") return "Genuine offer that your spam filter hid. All five checks passed.";
  if (tray === "verified") return "All five checks passed: official domain, no money asked.";
  if (tray === "review") {
    const unknown = email.evidence.find((e) => e.kind === "official_source" && e.status !== "pass");
    return unknown
      ? "No red flags, but the employer couldn't be confirmed on an official source."
      : (bad?.summary ?? "Some checks were inconclusive.");
  }
  return "Not a job offer. Left untouched.";
}

function fmtDue(iso: unknown): string {
  if (typeof iso !== "string") return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  });
}

/** Plain-language description of an allowlisted action. */
export function describeAction(a: RunAction): string {
  const d = a.detail;
  switch (a.action_type) {
    case "quarantine":
      return "Moved out of the inbox into FreshStart/Quarantine";
    case "rescue":
      return "Moved from Spam back to the inbox";
    case "add_label":
      return `Labelled ${String(d.label ?? "FreshStart")}`;
    case "create_calendar_event":
      return `Calendar reminder for the deadline: ${fmtDue(d.due_at)} IST`;
    case "create_draft":
      return `Follow-up draft saved after ${String(d.days_silent ?? "30+")} days of silence. Not sent.`;
    case "notify_self":
      return "Sent you a notification";
    default:
      return a.action_type;
  }
}

/** Short, scannable red flags from failing or doubtful checks. */
export function redFlags(email: RunEmail): string[] {
  const flags: string[] = [];
  for (const e of sortedEvidence(email.evidence)) {
    if (e.status === "pass") continue;
    switch (e.kind) {
      case "money_request":
        flags.push(e.status === "fail" ? "Asks for money" : "Asks for ID or bank details early");
        break;
      case "lookalike": {
        if (e.status !== "fail") break;
        const m = e.summary.match(/official domain ([\w.-]+)/i);
        flags.push(m ? `Imitates ${m[1]}` : "Lookalike domain");
        break;
      }
      case "domain_age": {
        const m = e.summary.match(/only (\d+) days/i);
        if (m) flags.push(`Domain only ${m[1]} days old`);
        break;
      }
      case "auth_results":
        if (e.status === "fail") flags.push("Failed sender authentication");
        break;
      case "official_source":
        flags.push("Employer not confirmed");
        break;
    }
  }
  return flags;
}
