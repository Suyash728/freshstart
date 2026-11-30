# AI Disclosure

| Category | Name | Used for |
| --- | --- | --- |
| Coding assistants | Antigravity (agy), opencode | Planning, scaffolding, slices S0–S3 and L1–L3, first tests, debugging |
| Coding assistant | Claude Code (Anthropic, Claude Opus 5.5) | Hardening pass and fixes (allowlist side effects, deadlines, replay, RDAP, Keenable API), demo scenarios, Telegram, dashboard redesign, tests, CI, deploy config, docs. Commits co-authored in git history |
| LLM (Tier 1 fast) | Groq `openai/gpt-oss-20b` | Offer triage & injection scan |
| LLM (Tier 1 reasoning) | Groq `openai/gpt-oss-120b` | Fact extraction, verdict synthesis, timeline |
| LLM (Tier 2 fallback) | Google `gemini-3.5-flash-lite` | Fallback on rate limit / timeout / error |
| LLM (Tier 3 local) | `nvidia/Qwen3-14B-NVFP4` via vLLM | Offline & Privacy Mode |
| Orchestration | LangGraph `1.2.x` | Agent state graph (`backend/app/agents/graph.py`) |
| Verification search | Keenable Search API (`POST /v1/search`) | Official employer domain lookup outside the curated registry |
| Telemetry / notify | Telegram Bot API | Owner run digest (`notify_self`) and `/stop` kill trigger |
| Template reference | `Suyash728/hackathon-starter` (MIT) | Architectural pattern reference only (router, SSE trace, envelope); no files copied |

All application code in this repository was written after the event kickoff window (`Fri 27 Nov 23:30 IST`); see git commit history.
