---
name: agent-opencode
description: "Use when starting or debugging an OpenCode (--tool opencode) desk session — install/auth verification, free-model limits (1–2 concurrent), and fallback rules."
license: MIT
---

OpenCode is an optional free-pool lane for Personal and AoE. Use it only after it is installed, authenticated, and verified. Read `~/.agents/skills/aoe/SKILL.md` for session and worktree mechanics.

## Prerequisites and verification

- `aoe agents` must list `opencode` installed; its config is managed by chezmoi at `~/.config/opencode/opencode.json`. Do not re-authenticate or edit config from a desk session.
- Verify a real free model before relying on it: start a session with `--tool opencode --model opencode/deepseek-v4.1-flash-free` and confirm it reaches Idle. Untested OpenCode is not a lane.
- Pass `--no-sandbox`; never `-s` or `-y`. Never use omp in free-pool desks.

## Limits

- Free models only; **1–2 concurrent** OpenCode sessions machine-wide in the shared free pool (self-enforced).
- Check both desks' `sessionsCounted` and `aoe -p main ps` before starting; keep Personal ≤3 and AoE ≤5 tracked sessions.
- Lane order for work/review sessions: `--tool freebuff`, OpenCode once verified, then `--tool pi` (Otari `aoe-free`) only when no Pi orchestrator is active (see `agent-pi`); if no lane has capacity, leave the item Queued. Never stop another desk's running session.

## Failures and fallbacks

- A rate limit, quota, 429, billing/API error, hang, or outage is a harness fault, not a failed item: stop/purge the dead session (keep item, branch and PR), note it, set Queued or Waiting, and switch to another healthy lane.
- Never loop retries on the same failing session; recheck availability before reusing OpenCode.
- When a free-model quota reset is the blocker, do not keep a session open and idle waiting for the reset: an idle session waiting on a reset does not hold a slot and blocks tracked capacity. Stop/purge the idle session (keep the item, branch and worktree), set the item to Waiting with the reset time (or Queued), and start the next highest-priority Queued item on a lane that has capacity (`--tool freebuff`, etc.); the item becomes runnable again when the reset time passes.
