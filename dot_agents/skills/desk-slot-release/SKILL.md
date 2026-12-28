---
name: desk-slot-release
description: "Use when deciding whether to start, stop, or purge a desk work/review session, when sessionsCounted is full, or when an item is Waiting, Needs you, or Queued and still has an old session."
license: MIT
---

Only an **actively running** session holds a slot. `sessionsCounted` in `<prefix>.state` counts every tracked non-parked session plus trashed sessions until purged, so idle, finished, and trashed rows consume budget without doing work.

- A running session on this desk or another holds its slot legitimately: **never stop it**, and never stop another desk's running session to free a slot.
- Before starting a session, read `sessionsCounted` from the desks sharing the budget (and `aoe -p main ps` for Freebuf) so the combined cap holds.
- When an item is Waiting, Needs you (waiting on a maintainer card), or Queued, stop and purge its idle/finished session, keeping the item, branch, and PR. Start a fresh session when the next action is due.
- Only an actively running session holds a slot; an idle session waiting for a free-model quota reset is stopped/purged, and its item is set Waiting (with the reset time) or Queued so the next Queued item can run on a lane with capacity.
- Also purge sessions on ended items, sessions a `purge` event lists, and dead harness-failure sessions.
- Purge with the exact `purge` line from `<prefix>.state` or the item response (`aoe [-p <profile>] remove --purge [--delete-worktree] <sid>`), then call `<prefix>.session.forget`. Never add `--delete-worktree` unless that line carries it; trashing alone keeps disk and the count.
- If an event says `session_restored`, the maintainer took it back from trash: do not purge it.
- Harness failure: stop/purge the dead session (keep branch/PR), note the fault, set Queued or Waiting, and move to another healthy lane per the `agent-*` skill; never loop retries.
- Cross-desk isolation: read another desk's `desk.json`/`state` read-only for budget; never write its store or answer its cards.
