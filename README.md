# athal7's dotfiles

A personal macOS development environment managed with [chezmoi](https://chezmoi.io). Review the configuration before applying: it installs software, changes settings, and starts background services.

## What's included

- [Zsh](dot_zshrc.tmpl), [Neovim](dot_config/nvim/), Git, and Ghostty.
- [One package registry](.chezmoidata/packages.yaml) for Homebrew, mise, and release downloads.
- [OMP](dot_config/omp/agent/), [MCP servers](.chezmoidata/mcp.yaml), [shared skills](dot_agents/skills/), and [AoE session management](dot_config/agent-of-empires/config.toml.tmpl).
- [Freebuff Desktop](.chezmoidata/packages.yaml) as a pinned release download, sharing the same skills and MCP registry through `~/.agents/`.
- [LaunchAgents](dot_config/launchd-yaml/agents.yaml.tmpl) for maintenance, updates, and local services.
- [Colima containers](dot_colima/default/colima.yaml), [Homebridge](dot_config/homebridge/), and Naya Create keyboard settings.

`pr-track [number]` aligns a clean worktree with a PR head branch; AoE attempts this automatically at worktree startup. When an Attention action reuses a session, enter the new prompt in that session: it is not sent automatically. Attention session actions run in the background, so their failures are raised as a notification and recorded in `~/.local/state/attention-session/failures.log`; an item whose checkout belongs to a personal (non-work) organization runs on freebuff and is dispatched through the wrapper that types the task into its composer.

## Shared Firefox automation

OMP sessions share one Firefox Nightly process and persistent, agent-only automation profile, including its login; sign in once in that profile. This is separate from the user's normal browser. Each session owns only the tabs it opens. Call `cleanup_session` when finished. Cleanup or disconnect closes only that session's tabs, restores a surviving session's selected tab, and exits Firefox when no session-owned tabs remain. Tabs may remain open while a session stays connected and does not clean up.

The daily `workspace-cleanup` LaunchAgent reports eligible clean worktrees and ignored, untracked Cargo `target/` directories for manual review; it does not remove either directly, because an activity check cannot prevent a build from starting afterward. `--apply` does clear worktree registrations whose directories are already gone, unlocking AoE-managed ones first, so their branches can be checked out again. Targets are reported after 30 days, or 2 days when free space falls below 100 GiB; the recovery goal is 150 GiB. Below that same pressure threshold, Kache previews and then removes target directories whose worktree is gone or that no build has used for at least 2 days, through its target-use leases and native Cargo cleanup, retaining targets in use by a running command or program. After target cleanup, the script previews Kache's compiler cache with `kache clean --cache --dry-run`, or clears it through the running daemon with `--apply`, preserving cache hits while the disk is healthy. Databases are never removed automatically; `workspace-cleanup --database-only --apply` explicitly opts in. Container volumes and VMs are not touched.

`aerial-cleanup` previews unused downloaded Aerial videos; `--apply` removes eligible videos while retaining open files. It requires verified non-Aerial desktops and explicit static screensaver selections; unknown or inherited `default` screensavers preserve all videos. The helper does not change settings or prevent downloads; in Wallpaper settings, “Show on all Spaces” applies your static selection to every Space and display.

## Shared Rust build cache

Kache uses a local-only cache by default. For an opt-in shared S3 cache, add
`rust_cache` to private machine data using the shape in `local.yaml.example`,
and store credentials in the named local AWS profile. From a worktree of that
repository, run `cargo-shared build` (or another supported Cargo subcommand).
It uses a separate receipt-aware cache and daemon; ordinary `cargo` commands
do not use that remote. Successful `build` and `check` commands prune only
obsolete units validated by Kache's recorded command evidence and Cargo locks.
Missing or changed evidence preserves artifacts. Wrapped `run` and `test`
commands hold a command-wide target-use lease; independently launched binaries
are outside that lease. Manifest, Cargo config, and directory overrides are
rejected. This guard does not sandbox build scripts or prevent deliberate bypass.

## Setup

Install chezmoi and initialize the source without applying it:

```sh
sh -c "$(curl -fsLS get.chezmoi.io)" -- init athal7
cd "$(chezmoi source-path)"
cp local.yaml.example .chezmoidata/local.yaml
```

Fill in [machine-specific values](local.yaml.example) in `.chezmoidata/local.yaml`. That file is gitignored, but isn't a secret store.

Before applying on an existing machine, set `umask = 0o077` in the active chezmoi TOML config without running `chezmoi init` (which regenerates it). Managed files become `0600` and directories `0700`, including external app bundles:

```sh
config="$(chezmoi data | jq -r '.chezmoi.configFile')"
yq -i -p=toml -o=toml '.umask = 63' "$config"
```

Also check for these existing-machine risks:

- If `~/.agent-of-empires/` exists, copy its complete contents to `~/.config/agent-of-empires/` before the first apply. AoE switches as soon as the destination exists. Verify `aoe list` and `aoe settings explain session.default_tool` before removing the old tree.
- If Homebridge uses `~/.homebridge`, stop its LaunchAgent, back up any existing `~/.config/homebridge`, and move the entire legacy directory there. Verify `config.json` parses before restarting.
- Colima is not auto-started. The managed profile's memory default is 4 GiB, and Colima cannot shrink disks. If the existing VM is larger than the managed 64 GiB default, raise the [profile's disk size](dot_colima/default/colima.yaml) to at least its current size, and reconcile its memory with a planned restart. Review `colima status` and free space before starting it.

Preview the changes, then apply:

```sh
chezmoi diff
chezmoi apply
```

## Making changes

Edit the source files in this repository. From a worktree, preview that worktree explicitly:

```sh
chezmoi diff -S "$PWD"
chezmoi apply --dry-run --verbose -S "$PWD"
```

Land committed changes with `chezmoi-deploy <branch>`, not a pull request. It rebases onto `main` if needed, fast-forward-merges, applies, and pushes `main`. A bare `chezmoi apply` reads the primary checkout, not your worktree.

## Credentials

Keep secrets in Apple Passwords or 1Password, never tracked files or `.chezmoidata/local.yaml`. For noninteractive access, `keychain_env` reads macOS Keychain items under service `chezmoi`. In a trusted repository's untracked `.envrc`:

```sh
source "$HOME/.config/direnv/lib/keychain.sh"
keychain_env MYAPP_API_KEY myapp_api_key
```

Review it, then run `direnv allow`. Shell startup doesn't load credentials globally. Alternatively, keep 1Password references in an ignored `fnox.local.toml` and use `fnox exec -- <command>` for command-scoped credentials.

One exception to Keychain-only: AoE's Linear plugin reads `LINEAR_API_KEY` from the daemon's environment, and a daemon started from an SSH session cannot read the Keychain item — `security -w` fails with `errSecInteractionNotAllowed` (exit 36) and prints nothing. `linear-api-key` therefore also accepts `~/.config/linear/api_key`, a 0600 one-line file, which is how `gh` answers `gh auth token` over SSH too.

OMP uses the same global model preferences for direct, AoE, and Attention
sessions. Explicit model choices, project settings, and environment overrides
can take precedence.

Freebuff CLI defaults to Solar Mini 4 in direct, AoE, and Attention sessions.
Its unlimited pricing is promotional and account-dependent; an explicit
selection can change the saved preference until the next chezmoi apply.

AoE Serve uses its native token URL for authentication; Tailscale Serve keeps access on the tailnet but does not replace AoE authentication.

Nothing starts AoE Serve: no LaunchAgent runs it. Run `~/.local/bin/aoe-serve`
for the daemon the `aoe` MCP server in `.chezmoidata/mcp.yaml` expects on port
4097, with the Tailscale proxy flags and the Linear key a daemon started from a
TUI or by an agent does not carry. It starts a detached managed daemon, so it
returns once that daemon answers and `aoe serve --stop` still stops it.

Anything else that needs a daemon starts one itself: the AoE TUI, a CLI command,
or an agent autostarts one on the default port 8080 with none of those flags,
and it stays up until stopped or rebooted. AoE allows one daemon per app dir, so
`aoe-serve` refuses while that one lives (`daemon already running`); stop it
first with `aoe serve --stop`, which works because AoE records how it was
started. Stopping the daemon takes the `aoe` MCP server and the cron plugin's
scheduled sessions down with it, and after a reboot nothing brings a daemon back:
the `daily-maintenance` cron job skips an occurrence the worker was not running
for rather than catching up, so a weekday run is lost unless the TUI, a CLI
command, an agent, or `aoe-serve` starts a daemon that day.

The zsh `aoe` command supplies the Linear key from Keychain service `chezmoi`,
account `linear_api_key`, unless a Linear credential is already set. This lets
zsh-started daemons load Linear issue badges without exporting the key globally.

The rendered MCP configs hold no Linear credential: the Linear server's
`Authorization` header resolves the key when the connection opens. Each consumer
uses its own documented mechanism. Inside AoE the header is
`Bearer ${LINEAR_API_KEY}`, expanded from the session environment, and
`aoe-linear-env` is a `before_session` host hook that prints
`LINEAR_API_KEY=<value>` for every agent; it is ungated because the Linear server
is available to all agents, not only `omp`. A directly launched `omp` runs before
any AoE hook, so its header uses OMP's `!command` indirection and reads the same
Keychain item in its own process.

The two paths differ in *where* the read happens, and that difference matters.
AoE spawns structured-view workers detached, where the login Keychain can read as
locked (`security` exits 36) even though the same worker reads the item once the
Keychain is unlocked. Resolving in a `before_session` hook moves the read to
session launch inside the daemon, so it no longer depends on the lock state at
connect time. A directly launched `omp` never enters that worker, so it resolves
in its own process, where the Keychain is available.

## Naya Create keyboard

Open the downloaded `~/Applications/OpenFlow-*.dmg` and copy `OpenFlow.app` into `~/Applications`. Grant Create Companion Input Monitoring and Accessibility permissions in macOS settings.

Open OpenFlow manually, then run `chezmoi apply` to load the repository profile. GUI edits to OpenFlow and Create Companion are captured as local Git commits; review them before deploying. The watchers don't push. If GUI and repository edits conflict, resolve the reported conflict before applying again.

**Applying dotfiles never flashes the keyboard.** Review profiles before writing to a device, and keep NayaFlow installed until OpenFlow's firmware and recovery support is verified for your hardware.
