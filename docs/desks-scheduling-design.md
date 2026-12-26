# Desks scheduling, sorting, and finishing: a first-principles design

Status: design analysis. No plugin or desk-instruction change is made by this note.

## 1. Why this note exists

Desk scheduling, sorting, and finishing have been reworked repeatedly through desk
instructions, skills, and one-off orchestrator fixes. The same failures keep returning:
items left in `new`, queued work not started, stages written as if they ended an item,
one-shot due alarms that fire and are never re-armed, silently polled sources, idle
sessions still counted against capacity, and answers arriving on items whose stage was
never updated.

The failure is structural, not a wording problem. Several mechanical invariants are
enforced only by orchestrator compliance, while desk instructions carry both policy and
restated mechanics across five near-copy templates. From first principles:

- The worker is deterministic and never starts work or sessions. Its guarantees are
  durable only where code checks them.
- The orchestrator is an agent. Instructions steer it, but do not make a state
  transition happen, cannot deduplicate alarms, and drift when copied per desk.
- A Meta desk cannot repair other desks' stores, so oversight without plugin-visible
  anomalies cannot close the gap either.

The split that makes scheduling reliable: **plugin core owns state invariants, durable
alarms, accounting, and deterministic views; desk instructions own policy; the Meta desk
observes across desks and raises work, but never writes another desk's store.**

## 2. What the system actually is today

### 2.1 Worker and orchestrator

- One worker process per desk runs every desk's jobs under one lock. Each desk has one
  long-lived orchestrator session; the worker never starts work sessions itself.
- Wakes are event-driven:
  - answers and urgent events (a session's question file, CI failure, change request)
    wake the orchestrator at once;
  - ordinary events are batched, at most one message every 5 minutes;
  - low-signal events (`quiet`) wait for the next message, or 20 minutes;
  - a refresh ("look for new work") is sent when the GitHub look sees a change, and at
    most every 2 hours otherwise;
  - `due` fires one event when its time passes.
- The desk commands are open to any local agent that can call `aoe plugin call`; the
  worker cannot authenticate the orchestrator. The guarantees must therefore be
  idempotent properties of the store, not "the orchestrator was told".

### 2.2 Item model today

An item has independent fields that are not constrained against each other:

- `state`: lifecycle (`open` card, `answered`/unread, `active`, `done`, `dropped`).
- `stage`: a free short label chosen by the orchestrator (1–40 chars, lower-cased). It
  is never validated against the desk's declared `stages`. The worker itself creates
  items at stage `new` and question items at `asked`, though neither appears in the
  definitions' declared stages (`working`, `waiting`, `queued`).
- `parked`: boolean; grouping also treats the literal stage `parked` as parked, so there
  are two ways to park.
- `due` (`what`, `at`) and `waits` (`for`, `on`, `since`): scheduling metadata.
- `card`: at most one open card; answers are undoable for two seconds and until read.
- `sessions`: attached work/review sessions with role, tool, profile, and last status.

### 2.3 Sorting and grouping

- Page/terminal groups are computed in `state.group_of`: open card → Needs you; ended →
  Done; answered → In progress; late due → Late; parked → Parked; else the stage's
  declared group (`waiting`/`queued`); else In progress. An undeclared stage such as
  `done` therefore falls into In progress.
- Ordering within groups is the orchestrator's `view.set {order}` list, then recency.
- Priority exists only in desk instruction prose. The plugin stores no rank or class.

### 2.4 Slots and sessions

- The plugin enforces no session cap (removed in brief version 36).
- `sessionsCounted` counts every tracked non-parked session plus trashed sessions until
  purged, regardless of whether the session is Running, Idle, finished, or from a closed
  item. Only an explicit `aoe remove --purge` plus `session.forget` reduces it.
- A proposed plugin change to release slots automatically was declined; the rule stayed
  in the shared `desk-slot-release` skill: "only an actively running session holds a
  slot; release idle sessions of non-working items." Nothing in the plugin enforces or
  even reports which counted sessions are live.

### 2.5 Due and waits

- `due.at` must be in the future when set; the same `what`+`at` keeps its record; `{}`
  clears it.
- On the 30-second tick, a past due without `told` emits one urgent `due` event and sets
  `told: true` permanently. Ten minutes later it sets `late` and phones once. It never
  fires again, never repeats, and `told` is cleared only if the orchestrator replaces or
  clears the due.
- `waits` is counted from `since`; `wait_old` fires once after 24h (people) or 2h
  (checks). It never re-fires.
- Recurring cadence (polls, daily runs) is therefore implemented by orchestrator prose:
  on each wake, clear or replace the due with a fresh future `at`.

### 2.6 Completion

- `item.end` (its `as` set to `done` or `dropped`, with a short `why`) is the completion transaction: it closes an
  open card, sets `result`, `closedAt`, clears `asks`/`due`/`waits`, slims watch data,
  and lists attached sessions for purge.
- Nothing prevents the orchestrator from writing a completion-looking stage (`done`)
  with `item.put` instead, nor from moving a stage without ending the item. An active
  item at stage `done` stays in In progress, still holds due/waits/cards, and still
  counts sessions.

## 3. Live evidence (snapshot 2026-12-26, read-only)

Counts are from the five live desk stores (`~/.agent-of-empires/plugin-data/
agent-of-empires.desks/{work,aoe,personal,comms,kb}/desk.json`). They illustrate
mechanisms, not blame on any desk's orchestrator.

| Symptom | Observation | Mechanism |
| --- | --- | --- |
| Finishing by stage instead of `item.end` | 35 active items on the review-heavy desk at stage `done`; 1 on the Meta desk; `k89` past due for 5.5h, `told/late/phoned` all true, still active | `stage` is a free label; `item.end` is not the only completion path; overdue state is not surfaced as an anomaly |
| Work stuck in `new` | 43 active `new` items on the review-heavy desk (18 explicitly held by a maintainer "reviews paused" decision, 25 untriaged roughly 1–42h old); 6 `new` items on Personal 2 days old | Item creation (`look`/events) makes a bare `new` item with only a note; promotion is prose; no triage deadline, priority, or anomaly report |
| Queued work not started | 11 queued items on Work while 8 tracked sessions sit Idle on queued/waiting items; 5 queued on AoE | Queue drain is prose in a shared include; plugin exposes no runnable queue; priority is only prose |
| Idle sessions hold slots | Work: 8 tracked sessions, all `Idle`, on queued/waiting items (Work instructions state no numeric cap; AoE/Personal instructions do state caps, and their counters count the same idle/unpurged sessions) | `sessionsCounted` conflates live work with unpurged/attached sessions; no automatic accounting split |
| One-shot due promises | `k89` due 15:42 still set at 21:15, `late` and `phoned` set; `wait_old` set on two AoE items and one Work item and never cleared | Due/waits fire once by design; no repeat/retry until acknowledged or cleared |
| Answered cards on unchanged stages | 24 of the 35 `done`-stage active items have an answered card in history; stage never moved and none ended | Card answer closes to `active`; no invariant or gate links answer to stage/queue |
| Stage vocabulary drift | `Parked` as stage vs `parked: true`; poll item stages `queued` vs `waiting`; Comms uses `due` as a timed wake on `waiting` items (prep times); Meta `k89` stage `done` | Stages are free text; `due` has "promise" framing in the brief and "next timed wake" usage in practice |
| Plugin defaults are undeclared | `new` and `asked` stages are written by the worker but absent from every live definition | Declared `stages` are advisory only; grouping silently falls back to In progress |

Two conclusions follow. First, every repeated failure maps to a missing code-level
invariant or a repeated prose procedure, not to a missing instruction. Second, the
Meta desk sees all of this in raw stores but has no sanctioned primitive to flag or
repair it on another desk.

## 4. Scheduler model from first principles

Separate what an item **is** from what the desk **wants to do next** from when it
**wakes**.

### 4.1 Axes of an item

1. **Lifecycle** (plugin-owned): `open` (a card waits on the maintainer), `answered`
   (unread answer), `active`, `done`, `dropped`. Only commands move it:
   `card.put` → open, answer → answered, `events` read → active, `item.end` →
   done/dropped.
2. **Queue position** (desk-owned vocabulary, plugin-validated): a stage from the
   desk's declared set, each with a group (`queued`, `waiting`), plus `parked`. The
   lifecycle groups override: an open card is always Needs you; ended is always Done.
   The plugin's own `new`/`asked` stages must be declared or reserved.
3. **Ordering** (plugin-stored, desk-policy): an explicit priority rank on live items,
   set by the orchestrator. The plugin never decides which item matters; it stores and
   sorts by the rank deterministically so sorting is inspectable and survives orchestrator
   restarts. Prose priority lists become a mapping from policy classes to ranks.
4. **Alarm** (`due`, plugin-owned mechanics): the next time this item must be visited,
   independent of stage and lifecycle. Semantics: "wake at `at` to do or revisit `what`".
   That covers promises (what happens by then) and scheduled work (poll cadence, prep
   time). A due can be one-shot or repeating.
5. **Wait** (`waits`): external dependency metadata used for aging (old after 24h/2h),
   cleared when it ends.
6. **Sessions**: actual work processes; capacity is derived from what is running.

### 4.2 What wakes an orchestrator

Event transport is right as is: answers and urgent events at once; other events batched;
look-based refresh. What is missing is that **time** is unreliable:

- A due must be durable until the orchestrator acknowledges or replaces it, or the item
  ends. If `told` is set and the due is still past, re-wake with backoff and keep it
  visible as overdue; never silently drop it because the orchestrator was paused, out of
  usage, or replaced.
- Repeating cadence (poll every N minutes, weekday daily pass) should be one `due` with a
  repeat interval. The worker advances `at` and fires the next occurrence; the
  orchestrator may change or clear it. This removes "re-arm with a fresh at, never reuse
  the same what+at while told is set" from every desk prompt and removes the failure
  mode where a missed re-arm stops the cadence forever.
- A `late` due should keep showing in state and stay in the anomaly view until resolved,
  not just set a flag once.

### 4.3 When work starts

The worker must still never start work sessions; the orchestrator is the actor. But the
plugin can compute and expose a deterministic **runnable queue**:

`runnable(item)` = active, not parked, stage in the desk's `queued` group (or eligible
`new` transition), no open card, due absent or `at <= now`, no running session, and
within the desk's available capacity.

`desk.state` returns the runnable list ordered by priority rank, plus separate counts of
running, idle, and purge-backlog sessions. The orchestrator's job on each wake becomes
mechanical: (1) release/purge what the state lists, (2) promote/prioritize by policy,
(3) start from the runnable head until capacity. Draining is no longer a prose parse of
the store; it is reading an ordered list.

### 4.4 Slots

Split the two meanings currently collapsed in `sessionsCounted`:

- **Active slots**: sessions aoe reports Running (optionally with a grace period after
  the last activity). This is what a capacity limit governs.
- **Attached idle sessions**: tracked, not running, on a non-working item. They should
  not consume a capacity slot; the desk should release them when it next drains.
- **Purge backlog**: trashed sessions and sessions of ended items still holding disk.
  Must remain visible on the desk and count against disk floors, but not against active
  session capacity.

Stopping and purging stays an explicit orchestrator command (destructive, and disk
floors are already enforced by the plugin). The plugin owns the accounting, lists what
to release, and can offer a batch release of the exact computed purge lines rather than
having prose rules for which session to stop.

### 4.5 Finishing

- Ending is only `item.end`; a completion-looking stage (`done`, `dropped`, `complete`,
  `finished`) is not a valid stage. The plugin refuses transition to it and rejects
  undeclared stages, or maps declared workflow stages to an explicit group.
- A stage move is a queue transition, not a closer.
- `item.end` remains idempotent: closes an open card, clears alarms/waits, lists sessions.
- `desk.state` exposes anomalies so both the desk and the Meta desk see the same facts:
  active item at a terminal/undeclared stage, active waiting item with no due/card,
  overdue due, `wait_old` unresolved, answered card whose stage never moved, idle
  sessions on non-working items, untriaged `new` older than the desk's cadence.

### 4.6 Sorting

- Fixed group order stays: Needs you, Late, In progress, Waiting, Queued, Parked, Done.
- Within In progress/Queued: priority rank first, then stage order, then age.
- The page and terminal both read the same `state.group_of`/order computation, so sorting
  changes once in the core, not in page/terminal code.

## 5. Responsibility split

| Concern | Plugin core (`desk_core`) | Desk instructions / definition | Meta desk |
| --- | --- | --- | --- |
| Lifecycle (`open`/`answered`/`active`/`done`/`dropped`) | Owns transitions, invariants, `item.end` | Policy for when to end vs wait; who acts | Reads only; flags anomalies on its own desk/card |
| Stages & groups | Declared stages, validation, grouping, ordering | Chooses stage vocabulary and groups; workflow labels | Flags drift; proposes template/definition fix via its own work item |
| Priority | Stores rank; sorts by it | Defines priority tiers, lane caps, when higher tiers block lower | Oversees fairness/starvation; files repair work |
| Wake transport | Owns batching, urgent/quiet, refresh look, due | Defines what needs an urgent card vs feed | Escalation thresholds only |
| Due/recurrence | Owns durable alarm semantics, repeat, overdue visibility | Sets cadence values (poll minutes, daily time, prep lead) | Detects overdue/unrearmed polls; cards maintainer |
| Waits | Owns aging timers and fields | Defines when to set/clear a wait vs card | Flags `wait_old` unresolved past policy |
| Capacity / slots | Owns active/idle/purge accounting; reports runnable queue and release list | Sets caps per desk/pool and shared-pool arbitration | Flags over-cap or idle-held slots |
| Queue draining | Exposes runnable queue ordered by rank | Policy: promotion rules, eligibility, card gates | Flags starvation/accretion; does not start sessions |
| Completion | `item.end` transaction; anomaly report | Completion-notice card conventions; when done/dropped | Audits ended vs active-done stages, open cards on ended items |
| Cross-desk coordination | Isolation: one store per desk, no cross-desk writes | Shared-pool caps and repo ownership | Read-only across stores; writes only its own items/cards; reports across desks |

### 5.1 Meta desk role

The Meta desk should be **oversight plus repair of shared assets, advisory on its own
desk** — not a second orchestrator:

- Read-only across all desks' `desk.json`/`definition.json` and registry; compare against
  policy and the plugin's anomaly report.
- Raise maintainer-facing cards only on its own desk; the card may reference other desks'
  items but the Meta desk never writes another desk's store, never answers another desk's
  cards, never starts another desk's sessions, and never edits another desk's
  instructions.
- Own repair work that lives in shared repositories (dotfiles templates, skills, plugin
  issues/PRs) as work items on the Meta desk, dispatched as work sessions per the pass
  rules.
- Detect and escalate, with thresholds tied to the desk's own cadence: untriaged `new`
  older than one cadence, queued work while capacity is free, active item at a
  completion stage, overdue due older than the late window, `wait_old` past policy,
  idle sessions on non-working items above the desk's cap, polls without a next due.
- Never treat its observations as permission to mutate another desk; if a desk's
  orchestrator is stuck, the outcome is a card for the maintainer naming the desk, item,
  and recommended action.

## 6. Minimal plugin primitives

Ordered by leverage; each fixes an observed failure and keeps the worker hands-off.

1. **Stage/state invariants and declared stages.**
   - Validate `stage` against the desk's declared stages plus reserved lifecycle stages
     (`new`, `asked`); reject undeclared or terminal-looking stages (`done`, `dropped`)
     with a message pointing to `item.end`.
   - Ensure every definition declares `new` and `asked`, or the core supplies them.
   - Keep grouping derived from state first (open card, ended), then stage/parked.
   - Fixes: 35+ active items at `done`, stage drift (`Parked` vs flag), undeclared
     defaults.
2. **Durable and repeating `due`.**
   - Fire while past and unresolved, with backoff, instead of once by `told`.
   - Add `every` (interval or daily time) so polls and prep wakes are one field; worker
     advances to the next occurrence until cleared or the item ends.
   - Keep `late`/overdue visible in `state` until cleared/retried; include next due in
     the item summary.
   - Fixes: one-shot promises left stale, missed re-arms, per-desk poll re-arm prose.
3. **Slot accounting split + release list.**
   - Report `sessionsActive`, `sessionsIdle` (non-working items), `sessionsPurgeBacklog`
     separately; keep the disk floors on backlog. Optionally expose a release operation
     that purge-lists exactly the non-running sessions of non-working items.
   - Fixes: idle sessions holding 8/5 slots with no code-level visibility.
4. **Priority rank + runnable queue in `state`.**
   - `item.put` accepts a rank (or `priority`), stored and used for deterministic sort.
   - `desk.state` returns `runnable` ordered by rank, with reasons an item is not
     runnable (due future, open card, parked, capacity, session running).
   - Fixes: sorting in prose, queued work never started, promotion ambiguity.
5. **Anomaly report in `desk.state` (shared with Meta).**
   - Deterministic list of invariant/policy signals a desk can act on: active at
     terminal stage, answered card with unchanged stage, overdue due, old wait, untriaged
     `new` beyond cadence, idle session on non-working item, over-cap active sessions,
     next poll missing. The plugin reports facts; policy decides response.
   - Fixes: Meta desk scraping raw stores and inconsistent judgment.
6. **What not to add as a plugin primitive:**
   - Cross-desk `event.put`/wake injection. Isolation is instruction-level today and the
     commands are unauthenticated; adding cross-desk injection expands blast radius
     without solving scheduling. Keep per-desk wakes internal (events, due, session
     files); Meta communicates through its own cards and work items.
   - Automatic work/session starts in the worker. Keep the actor boundary: plugin
     computes runnable/release lists, orchestrator acts.
   - A new setting for caps, cadence, or stage names. Per repository policy these are
     instruction/definition policy, not plugin settings.

## 7. What stays instruction/skill policy

- Scope and ownership (repositories, orgs, branch prefixes).
- Priority tiers and eligibility rules mapped to priority ranks; lane arbitration and
  per-desk caps (for example "keep at most N tracked sessions on this desk, M on the
  shared-pool desk"); shared-pool etiquette.
- Stage vocabulary per desk (declared in `definition.json` `stages`) and what each stage
  means for work.
- Card gates: what waits on a maintainer answer, who acts, what posts/merges; no item
  waits in `waiting` for a maintainer decision without a card.
- Cadence values (poll interval, weekday run time, meeting-prep lead) expressed as
  `due.every` once available; setup/onboarding text; completion-notice conventions.
- Which harness/lane to use per desk (in `agent-*` skills), release/purge procedure and
  safety rules (in `desk-slot-release` skill: keep the non-destructive rules; drop the
  accounting claims once the plugin reports live vs backlog).

## 8. What to stop doing

1. **Stop writing stages as lifecycle end states.** Never set a `done` stage; end with
   `item.end`. The plugin should reject it; instructions keep the one-line rule only.
2. **Stop encoding recurring cadence as re-arm prose in every desk template.** One field
   (`due.every`) replaces "re-arm any due with a fresh at; never reuse the same what+at
   while told is set".
3. **Stop restating slot accounting in skills/instructions as if it were policy.** The
   rule "only a running session holds a slot" is an accounting invariant; until the
   plugin splits the counters, every template repeats a workaround that fails (8 noted
   sessions on one desk's queued/waiting items, none of them running).
4. **Stop letting `look` create unclassified bare-`new` items.** On the same turn an
   event creates an item, require a card, a due/waits, or promotion/priority; the Meta
   desk flags untriaged `new` after one cadence.
5. **Stop using `stage: "Parked"` and the `parked` flag interchangeably**; choose the
   flag and declared stages, or have the plugin reject undeclared stages.
6. **Stop duplicating the same shared include text across desk templates** where the
   rule is a plugin invariant; keep shared includes only for true cross-desk policy
   (for example shared-pool etiquette) and keep desk-specific values in data-driven
   templates.
7. **Stop the Meta desk acting as a shadow orchestrator for other desks.** No writing
   another desk's store, answering its cards, or starting its sessions; report and
   escalate.

## 9. Concrete change list (ordered)

### Plugin issues (one per primitive; each independently shippable)

1. Stage validation + reserved lifecycle stages + reject terminal stages; declare
   `new`/`asked` in core and validate definition stages. Add tests for grouping and
   rejection.
2. Durable/repeating due: overdue retries until resolved, `every` for poll/daily cadence,
   keep overdue in state. Update `due.py`, brief change entry, docs.
3. Slot accounting split (`active` / `idle` / `purge backlog`) in `state` and page; add a
   non-destructive release-list (or batch purge command) for non-running sessions of
   non-working items.
4. Priority rank + deterministic runnable queue in `state`; sort within groups by rank.
5. Anomaly report in `state` (facts only) shared by page, terminal, and Meta reads.

### Dotfiles instruction/skill changes (after or alongside primitives)

6. Rewrite shared `desk-wake-drain` to be short policy: "on every wake, act on `state`
   runnable queue/release list, then poll, then set next due." Remove duplicated
   accounting/re-arm mechanics.
7. Per-desk definitions: declare the full stage set used by the desk (including `new`),
   remove `done`/`Parked` stage usage, one poll item per desk using `due.every`.
8. Per-desk instructions: express priority as tiers mapping to ranks; remove restated
   plugin mechanics (`desk-design` rule already says this); keep caps and eligibility
   rules; make Comms's timed prep waits explicit as due alarms on waiting items (same
   field semantics).
9. `desk-slot-release` skill: keep safety rules (never stop running sessions, purge line
   exactness, `session_restored`, cross-desk read-only); delete claims the plugin now
   enforces.
10. Meta instructions: add the oversight thresholds in 5.1, require using the plugin's
    anomaly report, and state the hard boundary: read-only other desks, cards/items on
    Meta only.
11. `desk-design` skill: add an explicit "mechanics vs policy" checklist item and
    forbid restating stage lifecycle, due re-arm, and slot accounting once primitives
    exist.

### Sequencing and measurement

- Land plugin primitives first where they are backward compatible (state additions),
  then instructions; avoid another round of prose-only fixes before the counters/due
  semantics exist.
- After landing, verify with the same live snapshot: active items at terminal stages
  → 0, overdue dues resolved or visible, idle/backlog counts correct against caps,
  untriaged `new` bounded by one cadence, polls firing without manual re-arm.
- Do not deploy or change desk instructions as part of this note; each instruction
  change goes through the normal approval card flow.
