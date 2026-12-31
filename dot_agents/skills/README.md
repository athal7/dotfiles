# Agent Skills

[agentskills.io](https://agentskills.io)-compatible skills, deployed to ~/.agents/skills/. OMP discovers them through its native `agents` provider.

Edit skills here, never in `~/.agents/skills/`; chezmoi manages each authored skill directly without replacing the shared directory.

## Integration Skills

How to drive a specific tool or API.

| Skill | Covers |
|---|---|
| **aoe** | Agent of Empires: session creation, worktrees, dispatch |
| **agent-freebuf** | Freebuf desk sessions: 5× 1x concurrency while daily hours remain, pre-start `aoe -p main ps`, blocked markers, restart in place after a free session ends, terminal-only quirks |
| **agent-omp** | OMP desk sessions: project defaults, paid/project model scope, quirks |
| **agent-opencode** | OpenCode desk free-pool sessions: free DeepSeek default, Otari `aoe-free` fallback (4-rung chain incl. Cloudflare Workers AI), 1–2 concurrent |
| **agent-pi** | Work-only paid Pi sessions (work Otari key, `deepseek-v4.1-flash-1214`); not a free-pool lane |
| **chezmoi** | This repo's deploy workflow, LaunchAgents, template gotchas |
| **elasticsearch** | Production triage: logs, APM traces, errors |
| **gdrive** | Google Drive files, including native Google Slides read/update/verify |
| **gh-stack** | Decide when to use `gh stack`; manage dependent GitHub pull requests safely |
| **reminders** | macOS Reminders via `remindctl` |
| **xh** | HTTPie-compatible HTTP client |

External skills come from `.chezmoidata/packages.yaml` `skills:` — [ical-cli](https://github.com/BRO3886/ical), [modern-web-guidance](https://github.com/GoogleChrome/modern-web-guidance).

## Workflow Skills

| Skill | Covers |
|---|---|
| **code-review** | Review a pull request, post findings, and choose the review verdict. |
| **communication** | Draft human-facing prose for an integration. |
| **desk-design** | Design or edit AoE desk instructions and definitions: plugin capabilities and context-engineering rules. |
| **demo** | Pull, verify, and publish existing demo evidence for a work window to a Quick page or Google Drive deck. |
| **desk-slot-release** | Desk session slots: purge idle/finished sessions, keep item/branch/PR, respect running sessions. |
| **shipit** | Commit and ship small changes as stacked pull requests, or deploy this dotfiles repository. |
| **homebrew-release** | Verify a release, update its Homebrew tap, and verify the local install. |
| **merge-request** | Maintain a pull request after review feedback or conflicts. |

## Other primitives

- **System Prompt** lives at `dot_config/omp/agent/APPEND_SYSTEM.md`.
- **Prompts** live at `dot_agents/prompts/`, deployed to `~/.agents/prompts/` for scheduled agents.
- **Scripts** carry deterministic runtime automation.
