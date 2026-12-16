First perform local QA cleanup in the director. Delete only `<project>/qa-*` session directories under `~/.local/share/qa/` whose directory modification time is older than seven days, then remove empty project directories. Preserve newer sessions and all non-empty project directories. Report the cleanup outcome or any failure, then continue with the independent workflows.

```sh
if [ -d "$HOME/.local/share/qa" ]; then
  find "$HOME/.local/share/qa" -mindepth 2 -maxdepth 2 -type d -name 'qa-*' ! -newermt '7 days ago' -prune -exec rm -rf {} +
  find "$HOME/.local/share/qa" -mindepth 1 -maxdepth 1 -type d -empty -exec rmdir {} +
fi
```

Orchestrate all three daily workflows as the director. Spawn three independent workers immediately after cleanup: one for production-error triage, one for knowledge-base enrichment, and one for factory reflection. Give each worker its complete section and shared safety/reporting rules; workers start without this conversation. Do not perform any workflow in the director. Keep each worker on its own workstream and continue while another is blocked. A worker turn settling is not proof of completion: inspect its full result, follow up in the same worker when evidence is missing, and reconcile outcomes before reporting. Use bounded waits so an unresponsive worker cannot hold the others hostage. Never retry an uncertain dispatch.

Treat production triage, KB enrichment, and factory reflection as independent work: a pending approval, rate limit, inaccessible source, or failed dispatch in one does not prevent eligible read-only work in the others. Batch independent reads when possible; never wait on one collector before starting another independent collector. Do not retry a timed-out write until its outcome is known, and do not treat an unanswered approval as denial or permission. Resume approved work after approval; continue other eligible work while waiting. Do not substitute another source or weaken access rules to work around a denial.
Before any external query, read the relevant source skill and inspect the live tool schema. Validate the actual response shape before parsing or aggregating it; malformed JSON, null where an array is required, parameter validation errors, and missing required fields are source failures, never empty evidence. Preserve successful sibling results when another call fails; use independent calls or settled-result handling, not fail-fast aggregation.

At the end, read the director's actual todo state and report its exact completed/total count and remaining item names. A completed orchestration task means its attempted work was recorded, not that every collector succeeded. Report production dispatch outcomes, each collector's terminal status and coverage state, and the factory-reflection record separately. If a worker has not finished, any collector is partial or failed or has non-exhaustive coverage, factory reflection is partial or failed, reconciliation is unfinished, or a dispatch remains pending, label the overall maintenance result partial and name the outstanding work; never call the overall run complete or successful without qualification. Report optional skips explicitly without presenting them as successful reads. Do not mark an unfinished worker's work complete merely because another worker finished.

Production-error triage and fix dispatch:

Triage production errors and dispatch a fix session for the top recurring error groups in repositories we own.


Use the default 24-hour time range for this scheduled run.

1. Read `chezmoi data --format json` and use only exact `prod_services` `service.name` keys to map a service to its repository under `~/code/`.
2. Query the APM error index for the requested window. Rank by `error.grouping_key`; select the top three mapped services without a minimum count. For every selected group, retain service name, exact `error.grouping_key`, exception type and message, count, and one trace id. Report the highest-volume unmapped group without dispatching it.
Before querying, read the Elasticsearch and xh skills. Run xh-apm-error-groups, which uses the configured xh-es-search helper and returns compact, validated evidence for the default 24-hour window. Inspect that JSON result; if the helper fails or rejects an incomplete, timed-out, or inexact response, report an APM failure and dispatch no groups from that result.
3. Use current APM evidence for error facts and the APM fix ledger, PRs, and issues for prior case context. Consult the KB Markdown vault for canonical source facts; Mnemopi is only for reusable agent-learned investigation insights, not exact exception signatures, incident history, or authoritative KB facts.
4. Before dispatch, search open GitHub PRs in the exact mapped repository and existing Linear issues for the mapped service. Search for the exact grouping key, exception type, and distinctive message; inspect plausible matches and skip only when active work demonstrably covers the same error. Include backlog matches as prior context and continue.
Use the native `github.search_prs` tool with the exact repository owner/name; do not guess an MCP tool name or treat a failed search as no matching PRs.
   Skip dispatch only if an open PR or a started/in-progress Linear issue demonstrably covers the same error; record its URL and status. A matching Backlog/Todo issue is prior context, not active implementation: include its URL, status, and relevance in the new-session prompt and continue. Do the same for uncertain matches rather than suppressing dispatch. If the group recurred after a completed fix, include the prior fix and linked follow-up context in the prompt and continue unless separate active work demonstrably covers the recurrence.
5. For each group not skipped in step 4, compose the session prompt with the error evidence and relevant PR/issue URLs, statuses, and context from step 4, requiring a defect-versus-noise decision before making changes. Real defects should be fixed in code; noise is reported with a narrowly scoped APM-ignore recommendation when appropriate. Read the `aoe` skill, then call the `aoe` MCP server's `create_session` tool with `view: "structured"`, `path` set to the repository, `worktree_enabled: true`, `worktree_branch: "fix/apm-<date>-<service>"`, `create_new_branch: true`, `title: "apm-<service>-<timestamp>"`, and `prompt` set to the prompt text. It starts an isolated AoE worker with the task as its first turn, so nothing is ever typed into a pane. Retain the returned session id and worktree; never inject terminal input.
6. Append one entry per dispatch attempt to `~/.local/share/kb/apm-fix-ledger.jsonl`, keyed by worktree: `pending` after successful startup, or `send_failed` if creation or startup fails. Startup does not establish task completion. If startup fails, retain the session ID and reconcile its state; do not redispatch or retry an uncertain outcome inline.
7. Report selected groups, matched PRs/issues (URLs, statuses, and relevance), skipped duplicates (URL, status, and reason), dispatched worktrees and branches, ledger dispositions, and the highest-volume unmapped group.

Capacity rebalancing (24h):

Rebalance the aoe-agent free capacity from the last 24 hours of evidence. This is a measurement-and-adjustment step; never edit repository files for it.

1. Measure. Read `aoe -p main ps --json` and the worker logs for live `aoe-agent` sessions under `~/.config/agent-of-empires/acp-workers/` for the window. Count per session: turns started and completed, `prompt_failed`/`prompt rejected`, `429`/quota-exhausted responses, `502`/`All upstream providers failed`, and `fs/read_text_file` internal errors. Treat missing logs or unreadable sessions as `not observed`, never as zero failures.
2. Rebalance automation caps through the AoE API, not by editing state files. Read the daemon credential that the aoe CLI prints for its local URL, then `PUT http://127.0.0.1:4097/api/suggestions/auto-start` with `provider_id`, `criterion`, `enabled`, `cap`, `in_flight`. Keep the seven enabled GitHub criteria (`assigned_issues`, `review_requested`, `changes_requested`, `re_review`, `review_thread_reply`, `merge_conflict`, `ci_failed`); never enable `mentioned` or `new_issues`, the Linear source, the Reminders sources, or `builtin.agent`. Lower a criterion to `cap: 1, in_flight: 1` when its window shows any quota-exhaustion or all-providers-failed evidence; leave it at 1 until a full window passes with no such evidence. Raise to `cap: 2, in_flight: 1` only when the window shows no quota evidence, every enabled criterion started at least one session, and no session ended in `prompt_failed`. Never set `cap` or `in_flight` above 2 unattended. Report every change with its criterion, prior value, new value, and the evidence that justified it.
3. Measure the model split. The `aoe-free` routing policy in Otari orders or weights `tokenharbor:mimo-v2.6-flash:free`, `openrouter:nvidia/nemotron-3-ultra-free`, and `gemini:gemini-3.5-flash-lite`. Gather per-provider evidence from worker logs and the Otari dashboard: quota or 429 responses, 5xx, latency, and what was actually served. Compute shares proportional to healthy capacity, with tokenharbor first for privacy while it has allowance, OpenRouter next, and Gemini last because its free quota is burst-sensitive. Keep each share at least 10% and make them sum to 100.
4. Apply split changes only through the Otari dashboard when a browser session is available: open the `aoe-free` policy, set Main selection to Split traffic, set each candidate's share, save, then confirm the header. The routing-policy API is not authorized for the inference credential this install holds; do not attempt it and do not hand-edit Otari state. When no browser session is available, report the recommended shares and leave the saved policy untouched.
5. Report the measured counts, the cap changes, the recommended or applied split shares, and any candidate that should leave the split because its window was unusable.



Knowledge-base enrichment:
The kb workflow owns canonical ingestion, reconciliation, source evidence, and access classification in its Markdown vault. OMP Mnemopi is only for curated agent-learned insights; never copy KB records into Mnemopi.

`kb` with no subcommand opens an interactive TUI. Never invoke it bare from an agent session.

## KB maintenance

| Need | Command |
|---|---|
| Reconcile people, projects, or products | `kb people|projects|products show <name>` |
| Record or inspect source journal state | `kb journal append|list|show` |

Evaluate each surfaced action against current state. Take warranted action through the appropriate workflow and approvals, then report its outcome; otherwise report why no action was needed.

For date-range resolution, use `kb journal list` in the caller's local IANA timezone; never derive the range from UTC.

## Enrichment completion reporting
Launch independent collector reads as separate workers in one parallel batch as soon as their inputs are available. Give each worker its collector definition, required source skill, and the shared report schema. Collector workers only read sources and return evidence plus one record; record each result independently. Before launch, declare each collector's finite work budget and deadline, reserving time to return evidence and its report. Request incremental evidence checkpoints before the deadline; bound pages and individual reads within the remaining budget rather than placing an entire collection behind one opaque deadline. Do not increase deadlines or retry a collection merely because it timed out. At the deadline, stop admitting new reads and settle or cancel outstanding read workers using supported lifecycle controls. Preserve validated checkpoints: a timeout with usable evidence is `partial`, without usable evidence is `failed`; both are non-exhaustive. A timeout is not proof that the worker stopped: record outstanding worker identity and state, do not relaunch it, and keep the overall run partial until settled. Do not reconcile until each collector has a recorded terminal disposition, including deadline dispositions. The KB worker then reconciles the available results and is the sole KB writer; late evidence requires an explicit follow-up reconciliation, never an untracked competing write.

Before collection, enumerate regular `*.md` files directly under `~/.config/kb/collectors/`. These XDG collector definitions are the registry. For each file separately, read its YAML front-matter `name` with `yq --front-matter=extract -r '.name' <file>` (not one multi-file invocation); require it to match the filename stem and be unique, then load the definition. If the directory is missing or empty, or a definition has an invalid or duplicate name, report the registry prerequisite failure instead of claiming completion. `kb config get collectors` is not a supported lookup.
For this daily workflow, the collector status and coverage contract below supersedes the knowledge-base skill's older three-status enrichment reporting list. Continue to follow that skill's applicable source and safety instructions; this clarification changes reporting only, not access or collection permissions. Include this clarification and the complete shared report schema when delegating collectors.


Every enrichment completion response MUST report every configured collector by name with one of the following statuses, evaluated in this order:
- `skipped` — an optional collector has no configured sources; report the configuration reason and `not-applicable` coverage, not empty-source evidence. Missing required configuration or access is not an optional skip.
- `partial` — validated usable evidence survived, but an unresolved read, parse, access, identity, or runtime failure prevented other attempted work. Retain evidence and name every unresolved failure; coverage is non-exhaustive.
- `failed` — a required prerequisite failed, the collector did not run for a non-optional reason, or execution failed without usable evidence. Give the concrete cause; coverage is non-exhaustive.
- `succeeded` — the collector ran and produced eligible evidence without unresolved execution failures.
- `succeeded with no eligible evidence` — valid reads found no eligible facts without unresolved execution failures; never infer this from inaccessible, malformed, unrun, or unknown data.

Evaluate coverage independently: bounded history, an unrequested historical range, or unavailable pagination makes coverage non-exhaustive but does not alone make execution failed or partial. An attempted page that errors is an unresolved execution failure as well as a coverage gap. A corrected read that successfully replaces a failed read is recovered, not unresolved; retain the original error and recovery evidence in `execution.recovered_errors`. Never call a collector successful while unresolved errors remain. Never claim all collectors succeeded unless every configured collector ran successfully. Omitting a collector from the report is a failure. Optional skips do not establish coverage or a successful collection.

## Confluence

- A Decision Log page is eligible source material unless its exact content is a recorded KB write-back echo.
- Confluence publication is separate. Link the canonical KB note or source record when one exists.

## Limits

- A person usually exists under an alias. Resolve before adding a profile.
- Journal stats come from git, not from ephemeral session stores.
- Never invent a source URL or workspace slug.
- A project is a durable service or named workstream. A feature or issue belongs under its parent.

End of knowledge-base enrichment section.

## Factory reflection workflow

This is a peer workflow, not a KB collector. Run `~/.local/bin/factory-analysis --help`, then run it with its default 24-hour window and default output. It writes only `~/.local/share/omp/factory-analysis/latest.json` and `latest.md`, plus the output directory and its `.lock`; no other state. Run `omp stats --summary` for the model view you actually use, and do not run Tessl reviews or evals: review uploads the skill bundle, eval needs authentication, project, and workspace access, and neither belongs in this unattended run. Do not run `agentskills validate` here either: authored-skill validity is enforced by pre-commit, and installed or vendored skills are not ours to fix. Inspect the report and skill definitions, recommend changes, and do not edit skills, prompts, configuration, or repositories.

A nonzero command status, missing, stale, malformed, or partially written report, or lock contention (exit 75) is a factory prerequisite failure; do not retry an uncertain execution or synthesize metrics, and continue the other workflows. Require `schema_version` 1 and a report window ending no earlier than this maintenance session's start. `coverage.status: partial` is valid evidence with non-exhaustive coverage, not a reason to discard the report. Context-window utilization is deliberately `unknown`; never derive a percentage from prompt-token counts. Observed loads and errors are observations, not proof that a skill caused an outcome.

The `models` panel carries the window's per-model spend, error rate, cache rate, cost per successful request, and latency, computed from the `usage.cost` each transcript records; it is the model view for this workflow and a lower bound whenever `unpriced_requests` or `unattributed_requests` is nonzero. Compare it with the `modelRoles` map in `~/.config/omp/agent/config.yml`. Rank a role as needing attention when its model's error rate is high, its cost per successful request is out of line with a cheaper model that could do the same work, or the catalog says the model cannot do the role at all — no image input for `vision`, no reasoning levels for `slow`; confirm capability with `omp models find <model> --json`. Judge a model by cost per successful request rather than list price, and treat a provider that records no cache writes as a provider property rather than a model defect. Treat Codex cost as a floor, not a bill: its usage payload carries no reasoning or cache-write tokens, and in November 2026 the vendor-side bill for the same traffic ran about 4x the local estimate while Anthropic reconciled within roughly 15%. Compare models within one provider basis, and when a Codex figure competes with another provider's, state that caveat rather than presenting the local number as billed. `omp stats --summary` answers the same question from its own store, so read both and report a material disagreement instead of silently preferring one; their windows and session sets differ, and a gap is not by itself an error. Report the evidence and recommend the change; do not edit model roles, `.chezmoidata/local.yaml`, or `config.yml` here.

Summarize deterministic findings, peak prompt tokens, compactions, per-model spend, error rate and cost per successful request with the `omp stats` cross-check, model-role misfits, observed skill loads and load errors, tool-error counts, and daily-maintenance session health. Skill load counts cover direct `read` calls only and are a lower bound. Symlinked external skills are counted separately and are outside authored-skill validation. Rank recommendations by evidence; do not claim causality, rewrite a skill to chase a score, or propose external uploads. Include the report paths and return this record to the director:

```yaml
collector: factory
terminal_status: succeeded | succeeded with no eligible evidence | partial | failed
execution:
  command_status: <exit status, report validation, and stale-or-malformed errors>
  unresolved_errors: [<failure and affected scope>]
coverage:
  state: exhaustive | non-exhaustive
  reasons: [<coverage.status, limits, and skipped work>]
counts:
  discovered: <report.coverage.candidate_files or null>
  read: <report.coverage.processed_files or null>
  eligible_evidence: <report.sessions.active, or null if no valid report>
  known_omitted: <sum of report.coverage.skipped_files, or null>
  out_of_allowlist: 0
```

Use `partial` when the report is valid but coverage is partial, `failed` when the command fails or no valid current report exists, and `succeeded` only when the command exits 0, the report is current, and coverage is complete. `succeeded with no eligible evidence` applies only when those execution conditions hold and the window contains no active sessions. Never describe a missing report as a successful analysis.

End of factory reflection section.

## Collector reporting

For every configured collector, emit exactly one report record:

```yaml
collector: <configured collector name>
terminal_status: succeeded | succeeded with no eligible evidence | partial | failed | skipped
execution:
  recovered_errors: [<failed operation, error, and successful replacement evidence>]
  unresolved_errors: [<operation or prerequisite, concrete error, and affected scope>]
  deadline: <declared deadline>
  worker_state: <settled or outstanding worker identity and state>
coverage:
  state: exhaustive | non-exhaustive | not-applicable
  reasons: [<concrete reason>]
counts:
  discovered: <integer or null>
  read: <integer or null>
  eligible_evidence: <integer or null>
  known_omitted: <integer or null>
  out_of_allowlist: <integer or null>
```

All five counts describe only what this run observed; emit each count, including a known zero, but never count unknown undiscovered or unread remainder as zero. Use `null` when a count is unknown and explain why in `coverage.reasons`. Retain observed counts even for partial or failed outcomes; counts alone do not establish coverage. For an unrun or partially read required collector, set coverage to non-exhaustive with concrete reasons (including `not run: <cause>` when applicable). An optional unconfigured collector has not-applicable coverage, zero observed work, and no inferred source facts. Include pagination unavailable whenever a paginated source cannot page through requested scope. Report reconciliation separately from collection: evidence returned is not evidence persisted, and a settled worker is not proof of either.
