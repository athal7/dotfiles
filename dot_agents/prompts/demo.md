# Weekly Demo

This demo runs weekly on Monday mornings (09:00 local time). It gathers evidence for the window since the last demo and publishes a demo deck. This prompt is the whole task; carry it out end to end.

## Window
Define the window from the last meeting whose name matches "demo" (case-insensitive, e.g. "Weekly Demo") in Google Calendar: start at that meeting's end and end at now (or at this demo meeting's start). When no such meeting exists, fall back to `vault://kb/last-demo.md`. A specific date or duration (e.g., `2w`, `10d`) overrides the window when given. This is typically 7 days.

## Evidence
Use the `demo` skill (`~/.agents/skills/demo/SKILL.md`) to pull the existing media that workers already attached to PR cards and PR bodies, verify it, and publish the deck for the window in this precedence order:
1. **Desks evidence first:** media under `~/.agent-of-empires/plugin-data/agent-of-empires.desks/<desk>/media/<item-id>/`, mapping item ids through each desk's `desk.json`.
2. **Merged PR body media:** `github.com/user-attachments/assets/...` images or clips in merged PR bodies, downloaded with `gh` auth for private repos.
3. **QA fallback:** `~/.local/share/qa`, `~/.firefox-mcp/output` only when Desks and PR evidence is unavailable or insufficient.

Verify each piece against merged PR diffs (`gh pr diff <n>`) before including it, and include only PRs merged in the window.

## Demo Deck
Publish the demo deck with the `demo` skill to Quick under the requester's prefix (or a Google Drive deck when asked), stating the window and its source date. The deck includes:
- Cycle or window overview
- Team or pod report-out
- One slide per issue/parent with verified evidence
- One slide per product outcome when multiple issues make sense together
- "What comes next" slide with three workstreams, owners, status, and tracker links

## How to Use
1. Resolve the window and pull/verify the existing evidence with the `demo` skill.
2. Publish the deck to Quick under the requester's prefix (or Drive when asked) and return the link.
