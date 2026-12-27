---
name: agent-pi
description: "Use when starting or debugging a Pi (--tool pi) desk session — the Otari aoe-free lane, its 1-concurrent machine-wide cap, upstream 502 failure handling, and fallback lanes."
license: MIT
---

Pi uses its own Otari credential (`~/.pi/agent/auth.json`), and the Personal and AoE orchestrators run on Pi. Work/review sessions use the other free-pool lanes first (see Limits). Read `~/.agents/skills/aoe/SKILL.md` for session and worktree mechanics.

## Launch

- Start from `desk.session.plan`'s suggestion or `aoe add <project> --tool pi --worktree <branch> --no-sandbox ...`; pass `--no-sandbox` (never `-s`), and never `-y`.
- An explicit `--tool pi` overrides the project's default tool; do not rely on project defaults for free-pool sessions.
- Wait for the session to reach Idle before sending further messages.

## Limits

- **1 concurrent Pi session machine-wide**, shared across Personal and AoE (self-enforced; the plugin has no cap).
- **Reserved for orchestrators first**: a work or review session uses `--tool pi` only when no Pi orchestrator is active per `aoe -p main ps`; otherwise use Freebuf or OpenCode.
- Check the other desk's `sessionsCounted` and `aoe -p main ps` before starting; keep each desk's self-cap (Personal ≤3, AoE ≤5 tracked sessions).
- Lanes for work/review sessions in order: `--tool freebuff`, OpenCode once verified, then `--tool pi` (Otari `aoe-free` chain: OpenRouter Free Models Router -> tokenharbor MiMo-V2.6-Flash free -> Google Gemini 3.5 Flash Lite) when the lane is free.

## Failures and fallbacks

- Upstream 502 or `All upstream providers failed` is a **harness fault**, not a failed item: stop/purge the dead session (keep item, branch and PR), note the 502, set Queued or Waiting, and move to Freebuf or OpenCode.
- While Pi is 502ing, start no new Pi sessions and do not retry the same one; recheck Pi's health before using it as primary again.
- Any rate limit, quota, 429, or outage is a harness fault: never loop retries on the same failing session; switch lane or stay Queued.
- Pi's AoE status comes from the Pi companion plugin/extension; approvals stay in Pi's flow, never auto-approve.
