import {
  CHECK_LABELS,
  type CheckStatus,
  type RunEmail,
  type Tray,
  describeAction,
  headlineReason,
  isInjection,
  redFlags,
  sortedEvidence,
  trayOf,
} from "@/lib/outcomes";

const STAMP: Record<Exclude<Tray, "ignored">, { text: string; cls: string }> = {
  quarantined: { text: "Quarantined", cls: "text-stamp border-stamp bg-stamp-wash" },
  rescued: { text: "Rescued from Spam", cls: "text-rescue border-rescue bg-rescue-wash" },
  verified: { text: "Verified offer", cls: "text-inland-deep border-inland bg-inland-wash" },
  review: { text: "Needs a look", cls: "text-caution border-caution bg-caution-wash" },
};

const CHECK_MARK: Record<CheckStatus, { glyph: string; label: string; cls: string }> = {
  pass: { glyph: "✓", label: "Passed", cls: "text-rescue" },
  fail: { glyph: "✕", label: "Failed", cls: "text-stamp" },
  suspicious: { glyph: "!", label: "Warning", cls: "text-caution" },
  unknown: { glyph: "?", label: "Unknown", cls: "text-muted" },
};

function senderParts(sender: string): { name: string; address: string } {
  const m = sender.match(/^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/);
  return m ? { name: m[1] || m[2], address: m[2] } : { name: sender, address: "" };
}

const POLICY_LABELS: Record<string, string> = {
  policy_all_checks_passed: "all five checks passed",
  policy_fee_and_untrusted_domain: "asks for money from a domain that isn't the employer's",
  policy_auth_fail_and_lookalike: "failed sender checks and imitates a real domain",
  policy_injection_flagged: "tried to give the agent instructions",
  policy_unknown_employer_downgrade: "employer couldn't be confirmed, so never auto-approved",
  policy_suspicious_evidence: "some checks raised doubts",
  policy_check_failed: "a check failed",
  policy_model_failsafe_suspicious: "the AI was unavailable, so it played safe",
  policy_budget_cap_suspicious: "the run's AI budget ran out, so it played safe",
};

function policyLabel(hit: string): string {
  return POLICY_LABELS[hit] ?? hit.replace(/^policy_/, "").replace(/_/g, " ");
}

function SpamToInbox() {
  return (
    <p className="flex items-center gap-2 text-xs font-semibold text-rescue">
      <span className="rounded border border-line bg-paper px-1.5 py-0.5 text-muted line-through decoration-stamp/60">
        Spam
      </span>
      <svg aria-hidden="true" width="34" height="10" viewBox="0 0 34 10">
        <path d="M1 5h29m0 0l-4-4m4 4l-4 4" stroke="currentColor" strokeWidth="1.8" fill="none" />
      </svg>
      <span className="rounded border border-rescue bg-rescue-wash px-1.5 py-0.5">Inbox</span>
      <span className="sr-only">Moved from Spam to Inbox</span>
    </p>
  );
}

export function LetterCard({ email }: { email: RunEmail }) {
  const tray = trayOf(email);
  const { name, address } = senderParts(email.sender);
  const stamp = tray === "ignored" ? null : STAMP[tray];
  const stampText = tray === "quarantined" && isInjection(email) ? "Blocked: injection" : stamp?.text;
  const titleId = `letter-${email.id.replace(/[^a-zA-Z0-9-]/g, "-")}`;
  const evidence = sortedEvidence(email.evidence);
  const flags = tray === "quarantined" || tray === "review" ? redFlags(email) : [];
  // The tray already says "quarantined" / "labelled"; list only what adds information.
  const notable = email.actions.filter(
    (a) => !(a.action_type === "quarantine" || (a.action_type === "add_label" && tray !== "review")),
  );

  return (
    <article
      aria-labelledby={titleId}
      className="rounded-lg border border-line bg-surface p-4 shadow-[0_1px_0_#D9E0EC]"
    >
      {/* Verdict first: the stamp is what a stressed reader needs in under a second. */}
      {stamp && (
        <span className={`stamp motion-safe-thunk animate-thunk mb-2 ${stamp.cls}`}>{stampText}</span>
      )}
      <h4 id={titleId} className="text-[15px] font-semibold leading-snug text-ink">
        {email.subject}
      </h4>
      <p className="mt-0.5 truncate text-[13px] text-muted">{name}</p>
      {address && (
        <p className="truncate font-mono text-[12px] text-muted">
          {address.split("@")[0]}@
          <span className={tray === "quarantined" ? "font-semibold text-stamp" : "text-ink"}>
            {address.split("@")[1]}
          </span>
        </p>
      )}

      {tray === "rescued" && (
        <div className="mt-3">
          <SpamToInbox />
        </div>
      )}

      <p className="mt-3 text-sm leading-relaxed text-ink">{headlineReason(email)}</p>
      {flags.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Red flags">
          {flags.map((f) => (
            <li
              key={f}
              className={`rounded px-2 py-0.5 text-xs font-medium ${
                tray === "review" ? "bg-caution-wash text-caution" : "bg-stamp-wash text-stamp"
              }`}
            >
              {f}
            </li>
          ))}
        </ul>
      )}

      {notable.length > 0 && (
        <div className="mt-3">
          <p className="text-xs font-semibold text-muted">Actions taken</p>
          <ul className="mt-1 space-y-1 text-[13px] text-ink">
            {notable.map((a, i) => (
              <li key={`${a.action_type}-${i}`} className="flex gap-2">
                <span aria-hidden="true" className="text-inland">
                  •
                </span>
                <span>{describeAction(a)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {evidence.length > 0 && (
        <details className="group mt-3 border-t border-line pt-2">
          <summary className="cursor-pointer select-none text-[13px] font-medium text-inland-deep">
            See all {evidence.length} checks
          </summary>
          <ul className="mt-2 space-y-1.5" aria-label="Check results">
            {evidence.map((ev) => {
              const mark = CHECK_MARK[ev.status] ?? CHECK_MARK.unknown;
              return (
                <li key={ev.id} className="grid grid-cols-[1.25rem_1fr] gap-x-2 text-[13px]">
                  <span aria-hidden="true" className={`font-bold ${mark.cls}`}>
                    {mark.glyph}
                  </span>
                  <span>
                    <span className="font-medium text-ink">{CHECK_LABELS[ev.kind] ?? ev.kind}</span>
                    <span className="sr-only">: {mark.label}.</span>
                    <span className="block text-muted">{ev.summary}</span>
                  </span>
                </li>
              );
            })}
          </ul>
          {email.policy_hit && (
            <p className="mt-2 text-xs text-muted">
              Decided by the rule: {policyLabel(email.policy_hit)}
            </p>
          )}
        </details>
      )}
    </article>
  );
}
