# Agent Skills

[agentskills.io](https://agentskills.io)-compatible skills, deployed to ~/.agents/skills/. OMP discovers them through its native `agents` provider.

Edit skills here, never in `~/.agents/skills/`; chezmoi manages each authored skill directly without replacing the shared directory.

## Integration Skills

How to drive a specific tool or API.

| Skill | Covers |
|---|---|
| **aoe** | Agent of Empires: session creation, worktrees, dispatch |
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
| **shipit** | Commit and ship small changes as stacked pull requests, or deploy this dotfiles repository. |
| **homebrew-release** | Verify a release, update its Homebrew tap, and verify the local install. |
| **merge-request** | Maintain a pull request after review feedback or conflicts. |
| **qa-report-publish** | Publish local QA evidence in a pull request review. |
| **qa-verification** | Verify a running app in a browser and write local evidence. |
| **demo** | Build a cycle demo deck from tracker issues and QA screenshots, then publish it to Quick. |

## Other primitives

- **System Prompt** lives at `dot_config/omp/agent/APPEND_SYSTEM.md`.
- **Prompts** live at `dot_agents/prompts/`, deployed to `~/.agents/prompts/` for scheduled agents.
- **Scripts** carry deterministic runtime automation.
