# FreshStart — Agent Specification (`AGENT.md`)

FreshStart is an unattended offer-inbox agent for Indian freshers ("No fake offer gets in, no real one gets missed"). It ingests incoming candidate emails, identifies employment offers, extracts structured offer metadata, runs five parallel deterministic verification checks in code, applies safety policies before deciding `verified`, `suspicious`, or `scam`, and performs only allowlisted actions while streaming live telemetry and recording an append-only audit trail.

---

## 1. What It Does

In India, fresh engineering and college graduates face a critical two-sided inbox dilemma during placement season:
1. **The Scam Risk:** Scammers send convincing appointment letters impersonating IT giants (TCS, Infosys, Wipro), demanding ₹2,000–₹5,000 for "mandatory training badges", "laptop security deposits", or "document verification fees".
2. **The Spam Risk:** Legitimate offer letters from major recruiters frequently trigger strict spam heuristics and land in Spam folders, causing graduates to miss strict 48-hour acceptance deadlines.

FreshStart automates this defense loop without human intervention:
- **Quarantines Scams:** Fake offers asking for fees or originating from new/lookalike domains are labelled `FreshStart/Quarantine` with evidence cited.
- **Rescues Real Offers:** Legitimate offers in the Spam folder are moved to Inbox and tagged `FreshStart/Rescued`.
- **Tracks Deadlines:** Real offer acceptance deadlines are converted into Google Calendar reminders (`Asia/Kolkata`).
- **Detects Silence:** Offers silent for >= 30 days trigger an automated follow-up draft in Gmail Drafts (never sent).

---

## 2. Models & Tiered Router

Every LLM call routes strictly through `backend/app/services/llm.py` with a 3-second timeout per tier. Models are provided untrusted email text wrapped in `<email_data>` tags and have **zero tools or function calling bindings**.

| Tier | Pinned Model ID | Role in System | Timeout | Fallback Condition |
| --- | --- | --- | --- | --- |
| **Tier 1 (Fast)** | Groq `openai/gpt-oss-20b` | Initial email triage & fast injection screening | 3.0 s | Rate limit / 429 / 5xx / timeout |
| **Tier 1 (Reasoning)** | Groq `openai/gpt-oss-120b` | Structured fact extraction, verdict synthesis, deadline parsing | 3.0 s | Rate limit / 429 / 5xx / timeout |
| **Tier 2 (Fallback)** | Google `gemini-3.5-flash-lite` | Universal cloud fallback tier | 3.0 s | Rate limit / quota / error |
| **Tier 3 (Local / Privacy)** | `nvidia/Qwen3-14B-NVFP4` (vLLM `:8001`) | Privacy Mode (`PRIVACY_MODE=1`) & offline execution | 3.0 s | Fallback verdict `suspicious` |

---

## 3. Integrations & Scopes

| Tool / Integration | Provider | Scopes / Permissions | Permitted Actions |
| --- | --- | --- | --- |
| **Gmail API** | Google Workspace | `gmail.modify`, `gmail.compose` | Read mail, apply labels (`FreshStart/Verified`, `FreshStart/Quarantine`, `FreshStart/Rescued`), create follow-up drafts. |
| **Google Calendar API** | Google Workspace | `calendar.events` | Create deadline reminder events in `Asia/Kolkata` for verified offers. |
| **Keenable Search API** | Keenable | API key (`X-API-Key`) | `POST /v1/search` for employers outside the curated registry. A domain counts as official only if at least 2 of the top 5 results agree and it contains the employer's name. Skipped in replay mode. |
| **RDAP Protocol** | Public ICANN Registry | Read-only HTTP | Query domain creation date and registration age. |
| **Telegram Bot API** | Telegram | Bot token + owner chat ID | `notify_self` (through the allowlist): a PII-masked run digest to the owner chat. `/stop` from the owner chat triggers the kill switch; other chats are ignored. |

---

## 4. Stack

- **Backend:** Python 3.12, FastAPI, LangGraph `1.2.x`, SQLite (WAL mode with triggers), Pydantic v2, RapidFuzz.
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS, Bricolage Grotesque + IBM Plex (next/font).
- **Testing & CI:** uv, Ruff, pytest (`pytest-cov` >= 75%), Vitest (coverage >= 50%), Playwright + `@axe-core/playwright` (0 serious/critical), GitHub Actions.
- **Containers:** Docker Compose (`api:8787`, `web:3000`), Makefile automation.

---

## 5. Permissions & Strict Allowlist

Side effects are enforced solely by `backend/app/actions/allowlist.py`. The LLM has zero agency over tools.

- **Permitted Actions:**
  - `add_label`: Attach safe organizational labels (`FreshStart/Verified`, `FreshStart/Suspicious`).
  - `quarantine`: Attach `FreshStart/Quarantine` label to scams and injections.
  - `rescue`: Remove `SPAM` label, add `INBOX` and `FreshStart/Rescued` labels.
  - `create_draft`: Prepare polite follow-up draft in Gmail Drafts folder.
  - `create_calendar_event`: Record acceptance deadline in Google Calendar.
  - `notify_self`: Send notification message to owner's private chat.
- **Strictly Prohibited & Impossible in Code:**
  - `send_email`: **Impossible.** FreshStart never sends emails. Any attempt raises `ActionNotAllowed` and logs a `blocked` audit record.
  - `delete_email`: **Impossible.** Emails are quarantined, never deleted.
  - `fetch_email_links`: **Impossible.** URLs inside emails are never visited or scraped.
  - `fill_form`: **Impossible.** The agent never interacts with recruitment forms or websites.

---

## 6. Performance & Costs

Measured 2026-11-30 on the 19-email demo mailbox.

| Metric | Measured value |
| --- | --- |
| **Latency per email, live Groq tier** (57 emails: 3 passes, cache off) | p50 **0.85 s**, p95 **3.29 s**, max 4.59 s |
| **Model calls per 19-email run** | about 25 (67 Groq + 9 Gemini fallback over 3 runs); the rest is code and the policy table |
| **Kill switch** | `POST /kill` acknowledged in 30–34 ms; UI button to STOPPED in 90–204 ms (3 trials each) |
| **Cost per run, Groq + Gemini free tiers** | $0.00 within free-tier limits (limits not stress-tested) |
| **Cost in replay mode (`MODE=replay`)** | $0.00. Replay never calls a model, even when API keys are set |
| **Keenable lookups** | only for employers outside the curated registry; about 480 ms each; free key covers 100,000 requests/month |

## 7. Honest Limits

1. **Simulated Auth in Live Demos:** Gmail API does not calculate SPF/DKIM/DMARC headers for messages inserted via `users.messages.insert`. Live testing uses `SANDBOX_SIM_AUTH=1` to simulate headers, explicitly marking evidence cards with `(simulated)`.
2. **Unregistered / Mid-Tier Employers:** When Keenable cannot definitively identify an employer's official domain (`confidence < threshold`), it returns `unknown`. Policy dictates the verdict can be at most `suspicious`, never `verified`.
3. **Language Scope:** Triage heuristics and injection filters are optimized for English correspondence common in Indian campus placements.
4. **Live Gmail not exercised:** OAuth credentials were not configured, so Gmail-mode side effects are covered by unit tests only. Gmail's `modify` call expects label IDs; mapping label names such as `FreshStart/Quarantine` to IDs (create on first use) is still to be done before live Gmail use.
5. **Synthetic Fixtures:** All fixture emails represent synthetic test scenarios; real corporate names (TCS, Infosys, Wipro) appear strictly as impersonation targets and verification baselines.
