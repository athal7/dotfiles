---
name: desk-incidents
description: "Use when recording or weekly-reviewing the desks incident log — date, complaint, root cause, fix, and the scorecard metric that moved; pairs with the `desk-scorecard` tool in Meta's weekly review."
license: MIT
---

# Desk incidents

Keep one short log of real complaints and the structural fix each produced. The log shows whether a fix moved a scorecard number or only rewrote prose. Never invent numbers; quote the scorecard baseline or the store/git evidence.

## Format

One row per incident: `date | complaint | root cause | fix (commit/issue) | metric moved (scorecard delta)`.

- `date`: ISO date the complaint landed (maintainer card/feed item or observed symptom).
- `complaint`: the complaint or symptom in one line.
- `root cause`: the mechanism, not blame on a desk's orchestrator.
- `fix`: commit sha, plugin issue, or skill/instruction change; cite the item key when useful.
- `metric moved`: name the scorecard metric and the delta from the previous baseline; `unmeasured` when no scorecard metric covers it, with the manual signal used.

Run `~/.local/bin/desk-scorecard` (read-only) for the current baseline before and after a fix. Append a new row in the Meta weekly review; update an open row's `metric moved` once the number changes.

## Log

| Date | Complaint | Root cause | Fix (commit/issue) | Metric moved (scorecard delta) |
| --- | --- | --- | --- | --- |
| 2026-12-26 | "Cards are both in progress and done" (k103); "a card that's hours late" (k104); k89 armed past due for 5.5h with `told`/`late`/`phoned` set, still active (k100 snapshot) | One-shot `due` warns once and stays; recurring cadence lived only in orchestrator prose; `done` stage was written instead of `item.end`, leaving 36 active items at stage `done` (k100 snapshot) | 9df349c (drain + due re-arm + end only with `item.end`), 55b9829 (keep due until acknowledged; surface Late); plugin issues #227–#231 (k101) | `contradictions`: active done-stage 0 at 2026-12-27 baseline (was 36 on 2026-12-26); total 2 (`asked` without card, a206/a230). `due_misses` 2 (a1, k8) and `late_dues` 2 still open |
| 2026-12-27 | "Seems you have some in flight sessions" (k112); 8 tracked sessions all Idle on one desk with 11 queued items (k100 snapshot) | `sessionsCounted` counts every tracked and unpurged session, including idle and trashed; release was only prose in the shared skill | cd90a91 (shared `desk-slot-release` include on all desks) | `idle sessions holding slots` 9 on Work at 2026-12-27 baseline (w96, w115, w121, w95, w91, w77, w76, w69, w50); target 0, open |
| 2026-12-27 | AoE desk kept suggesting fixes on other people's PRs (k116) | Shared PR rules treated every change request as an actionable fix; no own-PR or owned-branch gate | 0612036 (fixes only on own PRs/owned branches); approval cards opened on AoE, Personal, Work | unmeasured by scorecard; baseline `scope_leaks` 0, `contradictions` 2; manual signal: no recurrence since 0612036 |
