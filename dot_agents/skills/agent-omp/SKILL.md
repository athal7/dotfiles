---
name: agent-omp
description: "Use when starting or debugging an OMP (--tool omp) desk session or relying on project defaults — launch, paid/project model scope, session caps, and known quirks."
license: MIT
---

OMP is the default harness for Work, Meta, and Comms desk sessions through aoe/project defaults, not part of the Personal/AoE free pool. Read `~/.agents/skills/aoe/SKILL.md` for session and worktree mechanics.

## Launch

- Start from `desk.session.plan`'s suggestion and the project's registered defaults. A project's `default_tool` outranks the profile default; pass `--tool omp` explicitly only when the project default is not omp. Pass `--no-sandbox`; never `-s`/sandbox, and never `-y` or another permission-skipping mode.
- OMP config is rendered to `~/.config/omp/agent/config.yml`; AoE sets `PI_CONFIG_DIR=.config/omp` and `PI_CODING_AGENT_DIR=.../.config/omp/agent` for spawned sessions. Do not put model roles or machine-specific model names in desk instructions.
- OMP's `aoe` MCP tools exist only inside OMP (`mcp__aoe_*`); the `aoe` CLI remains available for uncovered operations.

## Limits and scope

- Work, Meta, and Comms sessions use OMP and aoe/project defaults unless the maintainer says otherwise. Do not put OMP on Personal/AoE free-pool sessions; those are `agent-pi`, `agent-freebuf`, or `agent-opencode` lanes (never omp).
- The plugin enforces no session cap: keep the desk's self-enforced budget (Meta: one pass session at a time; Comms: one job at a time unless stated).
- The orchestrator's own agent, model, and ACP view are plugin settings, not desk instructions.

## Known quirks

- OMP terminal sessions need a ready input prompt before `send`; a structured/ACP view has no pane, so stall detection reads `aoe acp status`/`history`.
- Approvals and `ask` dialogs are OMP's own; the companion plugin surfaces them to AoE. Never auto-approve. A relayed answer decides what, never who acts — the desk instructions own that.
- A session stuck on an approval or question is waiting, not stalled; read its prompt before treating it as failed.
- If a project default chooses another tool, fix the project registry rather than overriding every instruction; see `aoe` for project and session commands.
