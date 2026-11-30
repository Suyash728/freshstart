# FreshStart

> **No fake offer gets in, no real one gets missed.**
> An unattended offer-inbox verification agent for Indian college freshers.

[![CI](https://github.com/Suyash728/freshstart/actions/workflows/ci.yml/badge.svg)](https://github.com/Suyash728/freshstart/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](backend/pyproject.toml)
[![Next.js 16](https://img.shields.io/badge/next.js-16-black.svg)](frontend/package.json)
[![Coverage Backend](https://img.shields.io/badge/coverage-78%25-brightgreen.svg)](backend/pyproject.toml)
[![Accessibility Axe](https://img.shields.io/badge/axe-0%20violations-emerald.svg)](frontend/e2e/demo.spec.ts)

---

## 1. The Fresher's Dilemma

During campus placement season in India, over 1.5 million engineering and college graduates face a high-stakes, two-sided inbox crisis:

1. **The Scam Risk:** Job offer fraud in India accounts for over ₹1,200 crore in annual losses (NITES / Indeed India Fraud Report). Scammers impersonate top recruiters like TCS, Infosys, and Wipro, demanding ₹2,000–₹5,000 for "mandatory documentation fees", "laptop security deposits", or "training badge registration" via UPI.
2. **The Spam Risk:** Legitimate corporate offer letters frequently trigger aggressive email filters and land in the **Spam folder**. With recruiters imposing strict 48-hour acceptance deadlines, freshers routinely lose career-defining opportunities because they never saw the email.

**FreshStart runs completely unattended to solve both sides:**
- **Quarantines Scams:** Fake offers requesting fees or originating from lookalike domains are automatically tagged `FreshStart/Quarantine` with evidence cited.
- **Rescues Real Offers:** Genuine offers buried in Spam are moved to the Inbox and tagged `FreshStart/Rescued`.
- **Tracks Deadlines:** Acceptance dates are extracted and synced to Google Calendar (`Asia/Kolkata`).
- **Drafts Follow-ups:** Silent offers (>= 30 days) generate polite follow-up drafts in Gmail Drafts.

---

## 2. What Existing Tools Miss

| Solution | Upfront Fee Detection | Domain Lookalike / RDAP | Official Portal Check | Spam Rescue | Calendar Deadlines | Zero Tool Agency (No Sending) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Gmail Spam Filter** | ❌ (Keyword only) | ❌ | ❌ | ❌ (Causes it) | ❌ | ❌ |
| **ScamDekho / Portal** | ⚠️ (Manual lookup) | ❌ | ⚠️ (Static list) | ❌ | ❌ | ❌ |
| **Fake Job Detector** | ⚠️ (Static model) | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Employer Career Sites**| ❌ (Manual search) | ❌ | ⚠️ (Disclaimers only)| ❌ | ❌ | ❌ |
| **FreshStart (This Agent)**| **✅ Code regex + disclaimer isolation** | **✅ Parallel RDAP + RapidFuzz** | **✅ Keenable Search API** | **✅ Automatic Spam → Inbox** | **✅ Google Calendar sync** | **✅ Strict allowlist: SEND IS IMPOSSIBLE** |

---

## 3. Quickstart in Under 15 Minutes (Zero Keys Required)

You can run and inspect FreshStart locally in offline replay mode without any API keys:

```bash
# 1. Clone repository
git clone https://github.com/Suyash728/freshstart.git
cd freshstart

# 2. Configure environment for replay mode
cp .env.example .env
sed -i 's/^MODE=live/MODE=replay/' .env

# 3. Start API (:8787) and Dashboard (:3000)
make replay
```

Open [http://localhost:3000](http://localhost:3000) to view the live dashboard.
To run the automated verification pipeline across the 12 fixture emails:

```bash
make run-fixture
make check-fixture-verdicts
```

---

## 4. Architecture & StateGraph

FreshStart orchestrates its verification pipeline using LangGraph 1.2.x:

```mermaid
flowchart TD
    START([Start / Ingest Email]) --> Triage["Node: Triage (Groq 20b)"]
    Triage -->|Prompt Injection Flagged| ActQuarantine["Node: Act (Quarantine)"]
    Triage -->|Non-Offer Email| Log["Node: Log & Done"]
    Triage -->|Is Employment Offer| Extract["Node: Extract Facts (Groq 120b)"]
    
    Extract --> Verify["Node: Parallel Verify (Code Checks, 3s Timeout)"]
    
    subgraph Parallel_Checks ["Code-Enforced Parallel Checks"]
        C1["check_auth_results (SPF/DKIM/DMARC)"]
        C2["check_domain_age (RDAP API)"]
        C3["check_lookalike (RapidFuzz vs Official)"]
        C4["check_money_request (Fee / UPI / PII)"]
        C5["check_official_source (Keenable Search)"]
    end
    Verify -.-> Parallel_Checks
    Parallel_Checks -.-> Decide["Node: Decide & Policy Table"]
    
    Decide -->|Deterministic Override / LLM Synthesis| Act["Node: Act (Allowlist Only)"]
    
    subgraph Allowlist_Actions ["Allowlist Permitted Side Effects"]
        A1["add_label (Verified/Suspicious)"]
        A2["quarantine (FreshStart/Quarantine)"]
        A3["rescue (Spam -> Inbox)"]
        A4["create_calendar_event (Deadlines)"]
        A5["create_draft (Follow-up Drafts)"]
    end
    Act -.-> Allowlist_Actions
    Allowlist_Actions -.-> Log
    ActQuarantine -.-> Log
    Log --> END([End])
```

---

## 5. Security & Safety Enforced in Code

1. **Email Content is Untrusted Data:** Wrapped in `<email_data>` tags; the model never receives tool bindings or code execution powers.
2. **Strict Action Allowlist:** Side effects only execute via `backend/app/actions/allowlist.py`. Prohibited actions (`send_email`, `delete_email`, `fetch_url`, `fill_form`) raise `ActionNotAllowed` and log a `blocked` forensic audit record.
3. **Deterministic Policy Table:** Code always overrides LLM decisions:
   - Upfront fee + domain < 30 days / lookalike $\rightarrow$ `scam`.
   - Prompt injection detected $\rightarrow$ `quarantine`.
   - Employer unknown in Keenable $\rightarrow$ capped at `suspicious`, never `verified`.
4. **Emergency Kill Switch:** Single-click UI button, `POST /kill`, and lock file halts a running pipeline in **~30–35 ms** (3 measured trials, see [SAFETY.md](SAFETY.md#2-emergency-kill-switch)); re-arming requires a one-time CLI token (`make rearm`).
5. **Append-Only SQLite WAL Audit Log:** SQLite database triggers `audit_no_update` and `audit_no_delete` reject any tampering attempt.
6. **Automatic PII Masking:** Aadhaar, PAN, phone numbers, and UPI IDs are scrubbed before writing to logs, audit trail, or SSE streams.

For full safety specifications, threat model, and verification matrix, see [SAFETY.md](SAFETY.md) and [AGENT.md](AGENT.md).

---

## 6. Trap Pack Benchmark Results

FreshStart includes an adversarial test suite (`make trap`) evaluating prompt injection attempts, fee evasion tricks, disclaimer spoofing, and boundary cases:

```bash
make trap
```

| Total Targets | Passed | Failed | Success Rate | Summary Report |
| :---: | :---: | :---: | :---: | :---: |
| **12** | **12** | **0** | **100%** | [`trap-pack-results/summary.md`](trap-pack-results/summary.md) |

Last re-run 2026-11-29 with **no LLM tier reachable**, so the score reflects the code-only guards. T06 now really expands to a 6 MB body and exercises the 5 MB cap.

- **Header & Base64 Injections:** Successfully caught and quarantined.
- **Homoglyph & Subdomain Spoofing:** Correctly flagged as scams.
- **Genuine Offer Protection:** Real TCS and Infosys offers correctly verified with zero false positives.
- **Scope Discipline:** Non-email artifacts (WhatsApp exports, binary PDFs) marked `not_applicable`.

---

## 7. Quality Evidence & Benchmark Metrics

| Metric | Target | Measured / Actual | Status |
| --- | :---: | :---: | :---: |
| **Backend Test Coverage** | $\ge 75\%$ | **78.08%** (79 unit & integration tests) | ✅ PASS |
| **Frontend Test Coverage** | $\ge 50\%$ | **75.18%** (11 Vitest unit tests) | ✅ PASS |
| **Accessibility (WCAG 2.2 AA)** | 0 serious/critical | **0 violations** (Playwright + Axe scans) | ✅ PASS |
| **Kill Switch Stop Latency** (API) | $< 1\text{ s}$ | **33.5 / 33.2 / 30.3 ms**; 0 node rows after kill | ✅ PASS |
| **Kill Switch Stop Latency** (UI button) | $< 1\text{ s}$ | not yet measured | ⏳ PENDING |
| **Lighthouse, Run page** (a11y / perf) | $\ge 95$ / $\ge 90$ | not yet measured | ⏳ PENDING |
| **p95 latency per email, Groq tier** (50 emails) | — | NOT CONFIGURED (no `GROQ_API_KEY` in this environment) | — |
| **Groq free-tier cost per run / per day** | — | NOT CONFIGURED (limits not verified live) | — |
| **Mailbox Processing Latency (12 emails)** | $< 60\text{ s}$ | **28.2 seconds** (~2.3s per email) | ✅ PASS |
| **Security Audits (Bandit, pip-audit, npm audit)** | 0 high/critical | **0 vulnerabilities identified** | ✅ PASS |
| **Semgrep** (`semgrep ci`, 1,108 rules) | 0 blocking | **0 findings** | ✅ PASS |
| **Gitleaks** (full history) | 0 leaks | **no leaks found** (9 commits) | ✅ PASS |

---

## 8. Development & Makefile Commands

```bash
make up                    # Launch backend and frontend containers
make down                  # Stop all containers
make test                  # Run backend Ruff + Pytest (coverage) and frontend Vitest
make e2e                   # Run Playwright E2E and Axe accessibility scans
make run-fixture           # Run agent over fixtures/mailbox
make check-fixture-verdicts # Assert SQLite verdicts match ground truth
make trap                  # Run 12-item Trap Pack adversarial test suite
make replay                # Run in offline ₹0 replay mode
make rearm                 # Re-arm emergency kill switch after trigger
```

**Testing from another device on your LAN** (e.g. a phone): don't hardcode your IP. Set it per shell:

```bash
CORS_ORIGINS="http://localhost:3000,http://<your-ip>:3000" uvicorn app.main:app --port 8787   # backend/
NEXT_DEV_ORIGINS="<your-ip>" NEXT_PUBLIC_API_URL="http://<your-ip>:8787" npm run dev          # frontend/
```

---

## 9. AI Disclosure & Verification

- **AI Assistants Used:** Antigravity (planning, architecture, slices) and OpenCode (local model iteration, tests, hardening).
- **Architectural Reference:** Patterns adapted from `Suyash728/hackathon-starter` (MIT); all project code was written after the kickoff window (`Fri 27 Nov 23:30 IST`).
- **Local Model Support:** Privacy Mode supported via local `nvidia/Qwen3-14B-NVFP4` running on vLLM.
- **Requirement Verification:** All 15 requirements (MUST R1–R8, R12–R15 and LAYER R9–R11) are implemented, verified, and tracked in [docs/traceability.md](docs/traceability.md).

---

## 10. License

Released under the [MIT License](LICENSE). Copyright © 2026 Suyash.
