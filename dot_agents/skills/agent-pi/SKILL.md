---
name: agent-pi
description: "Use when running or debugging a work-desk Pi (--tool pi) session — the work-only paid Otari setup (work key, deepseek-v4.1-flash-1214), launch flags, and fallbacks. Pi is not a free-pool lane."
license: MIT
---

Pi is the **work/paid** harness and the target of the OMP → Pi migration. Its agent dir (`~/.pi/agent`) carries only the work Otari credential (`auth.json` key `otari` = the work/paid workspace key) and the paid model `otari/deepseek/deepseek-v4.1-flash-1214`; it has no free `aoe-free` route and no personal Otari key. Personal and free-pool work runs on OpenCode and Freebuf (`agent-opencode`, `agent-freebuf`), never Pi. Read `~/.agents/skills/aoe/SKILL.md` for session and worktree mechanics.

## Launch

- `aoe add <project> --tool pi --worktree <branch> --no-sandbox ...`; pass `--no-sandbox` (never `-s`), and never `-y`.
- An explicit `--tool pi` overrides the project's default tool.
- Wait for the session to reach Idle before sending further messages.

## Limits

- Work only: Work orchestrators/workers follow the Work instructions' session rules; do not start Pi for Personal, AoE, AoE Reviews, Comms or Meta free-pool work.
- Check `aoe -p main ps` before starting; keep each desk's own cap.

## Failures and fallbacks

- Upstream 502 or `All upstream providers failed` is a **harness fault**, not a failed item: stop/purge the dead session (keep item, branch and PR), note the 502, set Queued or Waiting, and move to another harness the desk allows; never loop retries on the same failing session.
- Any rate limit, quota, 429, or outage is a harness fault: switch harness or stay Queued.
- Pi's AoE status comes from the Pi companion plugin/extension; approvals stay in Pi's flow, never auto-approve.
