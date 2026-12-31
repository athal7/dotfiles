---
name: agent-opencode
description: "Use when starting or debugging an OpenCode (--tool opencode) desk session — free DeepSeek default, Otari aoe-free fallback, 1–2 concurrent free-pool limits, and failure rules."
license: MIT
---

OpenCode is a free-pool lane for Personal and AoE. Its managed config (`~/.config/opencode/opencode.json`) defaults to OpenCode's own free DeepSeek `opencode/deepseek-v4.1-flash-free`, and also defines Otari `aoe-free` from the private `pi_agent` data (personal key only in that private file) as the explicit fallback `--model otari/aoe-free`. That Otari `aoe-free` route is the same server-side chain all lanes share (OpenRouter free -> MiMo-V2.6-Flash -> Gemini 3.5 Flash Lite -> Cloudflare Workers AI `@cf/mistralai/mistral-small-3.1-24b-instruct`; chain rungs below), so the OpenCode fallback carries the extra free capacity too. OpenCode has no built-in model fallback: when the free DeepSeek limit is reached it stops, so switch model or lane yourself. Read `~/.agents/skills/aoe/SKILL.md` for session and worktree mechanics.

## Prerequisites and verification

- `aoe agents` must list `opencode` installed; its config is managed by chezmoi at `~/.config/opencode/opencode.json`. Do not re-authenticate, print its key, or edit config from a desk session.
- Verify the lane before relying on it: `opencode models` lists `opencode/deepseek-v4.1-flash-free` and `otari/aoe-free`, and a session started with `--tool opencode` (free DeepSeek default) or `--tool opencode --model otari/aoe-free` reaches Idle. Untested OpenCode is not a lane.
- Pass `--no-sandbox`; never `-s` or `-y`. Never use omp in free-pool desks.

## Limits

- Free DeepSeek default, Otari `aoe-free` fallback; **1–2 concurrent** OpenCode sessions machine-wide in the shared free pool (self-enforced).
- Check both desks' `sessionsCounted` and `aoe -p main ps` before starting; keep Personal ≤3 and AoE ≤5 tracked sessions.
- Lane order for work/review sessions: `--tool freebuff`, then `--tool opencode` (free DeepSeek default; on `Free usage limit reached` retry with `--model otari/aoe-free`). Pi is the work-only paid harness and not a free lane — if no lane has capacity, leave the item Queued. Never stop another desk's running session.
- The Otari `aoe-free` chain (server-side): OpenRouter Free Models Router -> tokenharbor MiMo-V2.6-Flash free -> Google Gemini 3.5 Flash Lite -> Cloudflare Workers AI `@cf/mistralai/mistral-small-3.1-24b-instruct` (free tier 10,000 Neurons/day). Groq is not wired.

## Failures and fallbacks

- A rate limit, quota, 429, billing/API error, hang, or outage is a harness fault, not a failed item: stop/purge the dead session (keep item, branch and PR), note it, set Queued or Waiting, and switch to another healthy lane (`agent-freebuf`).
- Never loop retries on the same failing session; recheck availability before reusing OpenCode.
- `Free usage limit reached` on the default `opencode/deepseek-v4.1-flash-free` is that model's quota, not an outage: retry once with `--model otari/aoe-free` (Otari `aoe-free`), then fall back to `agent-freebuf`.
- When a free-model quota reset is the blocker, do not keep a session open and idle waiting for the reset: it still counts in `sessionsCounted` and blocks tracked capacity. Stop/purge the idle session (keep the item, branch and worktree), set the item to Waiting with the reset time (or Queued), and start the next highest-priority Queued item on a lane that has capacity (`--tool freebuff`, etc.); the item becomes runnable again when the reset time passes.
