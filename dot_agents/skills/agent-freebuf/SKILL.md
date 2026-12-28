---
name: agent-freebuf
description: "Use when starting, admitting, or debugging a Freebuf (--tool freebuff) desk session — its TUI-persisted model and footer, free-tier and 1x concurrency limits, the pre-start aoe -p main ps slot check, blocked markers, fallback to Pi/OpenCode, and terminal-only quirks."
license: MIT
---

Freebuf is a terminal-only AoE agent plugin (`agent-of-empires.aoe-freebuf`): no ACP/structured view. Read `~/.agents/skills/aoe/SKILL.md` for `aoe add`, profile, and worktree mechanics.

## Launch

- Start from `desk.session.plan`'s suggestion or `aoe add <project> --tool freebuff --worktree <branch> --no-sandbox ...`; never `-s`/sandbox, and never `-y`.
- The first task is typed into Freebuf's composer once its ready marker shows (`Enter a coding task or / for commands`); the host waits 150 ms before Enter. Use `aoe send`/the desk's `send` line; if a message stays an unsent draft, the composer swallowed Enter — wait for Idle and send once, never loop.

## Limits and pre-start check

- The freebuff model is persisted in the TUI, not in aoe config: each session's composer footer shows `<model> · <cwd> · /model to change`. Ensure **DeepSeek Flash Efficient (1x)** is selected for parallel sessions (switch via `/model` when the footer shows another model); a desk may run up to 5 concurrent 1x sessions while daily hours remain.
- Free tier: **1 concurrent session machine-wide**. `DeepSeek Flash Efficient` (1x): up to **5 concurrent** across CLI and Desktop, shared machine-wide, until the daily hours run out; it does **NOT** count as a "paid session". A `paid session is in use elsewhere` marker is not proof the 1x lane is full — it appeared with another freebuff live; check each live pane's footer model before declaring the lane blocked, and switch the session to DeepSeek Flash Efficient (1x) if needed. Capacity is not 1 while daily hours remain; if they are exhausted, fall back to Pi/OpenCode until the nightly reset.
- Remaining 1x hours show at the **top of a Freebuf terminal session** (signed-in TUI header) and on the freebuff.com account page — not in any local file; the CLI has no usage command. Allowance resets nightly, no rollover. Plan daily hours: Free 30h, Starter 50h, Plus 80h, Pro 130h.
- Before a `--tool freebuff` start run `aoe -p main ps` to see live `freebuff` rows on any desk or profile. A live row alone never blocks a start: with 1x daily hours remaining, start up to the 1x cap (5 total, counting your new one) — that cap is not a paid-session cap; on the free tier, any live row fills the single slot.
- When a blocked marker below appears, treat the quota as exhausted for now: no new Freebuf starts until it resets; fall back to Pi or OpenCode when healthy, or leave the item Queued.
- Never stop another desk's running or attached session to free a slot. Purge only idle, finished, or dead sessions (`desk-slot-release`).
- The plugin enforces no cap; desk session budgets remain self-enforced.

## Blocked markers: treat as limited, not failed

If the pane shows any of these, Freebuf is limited:

- `paid session is in use elsewhere` (check each live pane footer's model before declaring the lane blocked; it appeared with another freebuff live)
- `5 hour limit reached` / `5-hour limit reached`
- `Weekly limit reached` / `Subscription limit reached`
- `concurrent-session limit across CLI and Desktop`
- `Press Enter to buy more credits`

Do: stop/purge the dead or idle session (keep item, branch and PR), note the marker on the item, set Queued (or Waiting if blocked externally), and restart on another healthy lane (`agent-pi`, `agent-opencode`) or leave it Queued. Never loop retries on the same failing session. Never answer `Take over` or buy credits from a desk session — those stay in the Freebuf window.

## Known quirks

- Freebuf's composer treats a burst of keystrokes as paste and drops Enter; the host's 150 ms pause covers sends, but scripted typing needs the same pause.
- Pane classification trusts only the bottom-most boxed card or dialog above the composer; quoted text in scrollback does not block a session.
- The concurrent-limit modal's `Take over` action stops someone else's session; never choose it.
- Freebuf's terms forbid scripted or third-party client driving: do not treat it as ACP or automate its TUI.
- A released/ended session, quota or billing pause, API failure or hang, or `no capacity` is a harness fault: stop/purge (keep branch/PR), note it, move lanes or Queued, and never retry in a loop.
- The plugin reports dialogs and status to AoE; answer legitimate prompts in the session or its row, never auto-approve.
