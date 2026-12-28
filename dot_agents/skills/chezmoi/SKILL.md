---
name: chezmoi
description: Use when applying, verifying, or debugging this repo's chezmoi state — render-only checks from a worktree, the deploy workflow, destroying managed files, LaunchAgents, externals, and template gotchas.
license: MIT
---

`chezmoi apply` deploys source files to `~` and runs `run_onchange` scripts (brew bundle, skill sync, etc.).

## Deploy workflow

Changes land via `chezmoi-deploy`, not pull requests. The source dir is pinned to the primary checkout, so a bare `chezmoi apply` always reads `main` — work is verified render-only until deployed.

- **Verify render-only — never a bare `chezmoi apply` from a worktree.** Pass `-S "$(pwd)"` with no-mutation verbs: `chezmoi diff -S "$(pwd)"`, `chezmoi apply -n -v -S "$(pwd)"` (dry-run; also shows which scripts would fire), `chezmoi cat -S "$(pwd)" <target>`. A worktree has no gitignored `.chezmoidata/local.yaml`, so add `--override-data-file "$(chezmoi source-path)/.chezmoidata/local.yaml"` (the primary checkout's copy) to render against real machine data.
- **Read the rendered diff, don't re-assert template literals.** `chezmoi diff` is the change report: review it before deploying to confirm the change matches the intention. Scripted tests in `scripts/` are for what a diff cannot judge — values derived from other data, cross-file consistency (packages.yaml → externals → rendered config), and generated scripts' runtime behavior — not for restating template contents.
- **Deploy with `chezmoi-deploy <branch>`.** It locks, rebases the branch onto the primary checkout's `main` when needed, validates its desk renders from the branch worktree, fast-forward-merges it into `main`, validates every desk definition and instruction render with `scripts/validate-desk-renders.py` again, prints the `chezmoi diff` for `~` (aborting if validation or rendering fails), runs `chezmoi apply --force`, and pushes `main` to origin. A rebase conflict is aborted; resolve it in the worktree and retry. Safe from a hosted aoe session: the session runs in a tmux pane independent of any LaunchAgent, and the generator only reloads agents whose plist content actually changed — it never touches the tmux pane a deploy is running from.
- **Desk render guard.** `scripts/validate-desk-renders.py` renders every `dot_config/agent-of-empires/desks/*-definition.json*` and `*-instructions.md*` target with `chezmoi cat` (render-only, never apply) and fails on invalid definition JSON, schema or field limits (setup 8000, rules 12000, brief 8000, instructions 32 KB), or an instruction change over the plugin's 8 KB proposal diff gate. It warns when desk templates hard-code a personal value that chezmoi data supplies. Run it directly from a worktree with `python3 scripts/validate-desk-renders.py --source "$(pwd)" --data-file "$(chezmoi source-path)/.chezmoidata/local.yaml"`; `chezmoi-deploy` runs it against the merged `main` and aborts before applying when it fails.
- **Escape hatch** — to exercise one deployed file's runtime behavior without a full deploy: `chezmoi apply -S "$(pwd)" --exclude=scripts --persistent-state "${TMPDIR:-/tmp}/branch-state.boltdb" <target>` — mutates only that path, runs no scripts, leaves global state untouched.

`chezmoi apply` reloads changed LaunchAgents automatically — the `.chezmoiscripts/run_onchange_after_zz-launch-agents.sh.tmpl` generator renders plists from `dot_config/launchd-yaml/agents.yaml.tmpl` after package installation and reloads only what changed. To force-reload an agent manually during testing:

```sh
# Restart a running agent (picks up plist changes):
launchctl kickstart -k "gui/$(id -u)/<label>"

# Full reload (for structural changes like new binary paths):
launchctl bootout "gui/$(id -u)/<label>"
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/<plist-file>

# Load a new agent for the first time:
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/<plist-file>
```

## Notes

- **Adding a new `[data]` key to `.chezmoi.toml.tmpl` requires `chezmoi init` before `chezmoi apply`** — `apply` alone does not regenerate `~/.config/chezmoi/chezmoi.toml`
- **`chezmoi init` is destructive to the live config** — it re-renders the template from scratch. The "config file template has changed" warning from `chezmoi apply` is cosmetic when scripts are already deployed; do not run `chezmoi init` to silence it.
- **Machine-specific config lives in `.chezmoidata/local.yaml`** in the source directory — calendar config, reminders, per-org config, and OMP `omp_model_roles` (model names are account-specific, so `config.yml.tmpl` ships none; roles absent from the map stay unset). Gitignored. The `local.yaml.example` template must NOT live under `.chezmoidata/` itself — files there get merged into `chezmoi data` and would leak placeholder values into runtime.

## Gotchas

- **`.chezmoidata` values are plain data** — template expressions like `{{ .chezmoi.arch }}` inside YAML string values are not evaluated. Arch/OS logic must live in the `.tmpl` file itself.
- **`.app` bundles via `chezmoiexternal`** — use `type = "archive"` with target `"Applications/<AppName>.app"` (unique TOML key per app) and `stripComponents = 1` to strip the archive's root directory. Without `stripComponents = 1` the app ends up double-nested inside the archive's root directory. TOML does not allow duplicate keys, so each app needs its own unique target path.
- **LaunchAgent binary path changes** — after moving a binary (e.g., brew → `~/.local/bin`), `launchctl bootout` + `bootstrap` is required to pick up the new plist; `kickstart` alone is not sufficient if the service is crash-looping.
- **Inline shell in plist templates** — avoid `/bin/sh -c` with inline scripts in `ProgramArguments`. Three escaping layers (XML entities, shell quoting, content characters) make this fragile — an apostrophe in text content will silently break single-quoted strings, `&` needs `&amp;` in XML, etc. Use `ProgramArguments` with a standalone script instead: each argument is a separate `<string>` element, no shell involved.
- **Deleting a managed file** — `chezmoi apply` does not remove files whose source entry was deleted. Use `chezmoi destroy <target>` *before* removing the source entry — it removes both in one step. **Order matters:** if you `git rm` the source first, `chezmoi destroy` returns `not managed` and you must `rm` the deployed file manually. Note: files managed via `.chezmoiexternal.toml.tmpl` cannot be destroyed this way — chezmoi owns them; remove the external entry instead.
- **Deleting an authored skill** — `dot_agents/skills/` is managed directly at `~/.agents/skills/`. Run `chezmoi destroy ~/.agents/skills/<name>` before deleting its source directory; removing source first makes the target unmanaged. Externally installed skills are separate sibling directories and are never erased during authored-skill updates.
- **`.chezmoiignore` wins over `.chezmoiremove`** — an ignored target is never removed, so listing the path in both places deletes nothing. Remove the stale copies first (or drop the ignore entry, apply, then re-add it), otherwise they linger forever while chezmoi reports them unmanaged.
- **Empty files are skipped** — chezmoi does not deploy 0-byte files. Python `__init__.py` files need at least a comment (e.g., `# package name`) or they won't appear at the target.
- **"X has changed since chezmoi last wrote it" prompt** — chezmoi's persistent state SHA for that target drifted from the live file (often after an external tool rewrote it, after a template edit between sessions, or after picking `s`kip in a previous prompt). If `chezmoi diff` is empty after the prompt, the live and rendered content actually match — pick `o`verwrite (or rerun with `--force`) to resync state. Picking `s`kip leaves state stale and the prompt will reappear next apply. Recurring offender: `~/.zshrc`, occasionally rewritten by tool installers (bun, mise) at session startup.
- **`__pycache__` under managed lib dirs** — Python bytecache in `~/.local/lib/{kb,cal}/__pycache__/` is generated at runtime and triggers "has changed since chezmoi last wrote it" prompts on every apply. Fix: add `**/__pycache__` to `.chezmoiignore`.
- **Non-TTY "has changed" prompt fails** — when `chezmoi apply` runs from an agent session (no TTY attached), the interactive prompt errors with "could not open a new TTY: open /dev/tty: device not configured". Use `chezmoi apply --force` to skip prompts in non-interactive contexts.
- **`chezmoi-templates` pre-commit hook renders the current worktree** — it passes `-S "$(git rev-parse --show-toplevel)"`. Gitignored `.chezmoidata/local.yaml` is absent in worktrees, so the hook layers tracked `local.yaml.example` through `chezmoi execute-template --override-data-file`. Keep placeholder keys there for templates that require private machine data.
