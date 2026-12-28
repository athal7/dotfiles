# athal7's dotfiles

A personal macOS development environment managed with [chezmoi](https://chezmoi.io). Review the configuration before applying: it installs software, changes settings, and starts background services.

## What's included

- [Zsh](dot_zshrc.tmpl), [Neovim](dot_config/nvim/), Git, and Ghostty.
- [One package registry](.chezmoidata/packages.yaml) for Homebrew, mise, and release downloads.
- [OMP](dot_config/omp/agent/), [MCP servers](.chezmoidata/mcp.yaml), [shared skills](dot_agents/skills/), and [AoE session management](dot_config/agent-of-empires/config.toml.tmpl).
- Pi (`pi-coding-agent` and `pi-acp`) in `~/.pi/agent/` with the `pi-otari` extension and its own Otari credential.
- [Freebuff Desktop](.chezmoidata/packages.yaml) as a pinned release download, sharing the same skills and MCP registry through `~/.agents/`.
- [LaunchAgents](dot_config/launchd-yaml/agents.yaml.tmpl) for maintenance, updates, and local services.
- [Colima containers](dot_colima/default/colima.yaml), [Homebridge](dot_config/homebridge/), and Naya Create keyboard settings.

`pr-track [number]` aligns a clean worktree with a PR head branch; AoE attempts this at worktree startup. Each registered AoE project carries the agent its sessions start (`default_tool`). Project-to-agent defaults, per-agent view preferences, and model selections are machine-local configuration in AoE's registry and gitignored local data, not checked into this repository.

## Shared Firefox automation

OMP sessions share one Firefox Nightly process and persistent, agent-only automation profile, including its login; sign in once in that profile. This is separate from the user's normal browser. Each session owns only the tabs it opens. Call `cleanup_session` when finished. Cleanup or disconnect closes only that session's tabs, restores a surviving session's selected tab, and exits Firefox when no session-owned tabs remain. Tabs may remain open while a session stays connected and does not clean up.

The daily `workspace-cleanup` LaunchAgent reports eligible clean worktrees and ignored, untracked Cargo `target/` directories for manual review; it does not remove either directly, because an activity check cannot prevent a build from starting afterward. `--apply` does clear worktree registrations whose directories are already gone, unlocking AoE-managed ones first, so their branches can be checked out again. It also removes CBM indexes whose indexed root is missing or not a directory while preserving directory and uninspectable roots, and removes `~/tmp` files and directories whose newest content is older than seven days after confirming no open files reference them; symlinks and unverifiable entries are preserved. Targets are reported after 30 days, or 2 days when free space falls below 100 GiB; the recovery goal is 150 GiB. Kache also prunes obsolete units in live targets through `kache clean --units --dry-run`/`--yes`, and previews then removes target directories whose worktree is gone or that no build has used for at least 2 days through `kache clean --stale 2d`, retaining targets in use by a running command or program. Below the same pressure threshold, the script previews Kache's compiler cache with `kache clean --cache --dry-run`, or clears it through the running daemon with `--apply`, preserving cache hits while the disk is healthy. Databases are never removed automatically; `workspace-cleanup --database-only --apply` explicitly opts in. Container volumes and VMs are not touched.

`aerial-cleanup` previews unused downloaded Aerial videos; `--apply` removes eligible videos while retaining open files. It requires verified non-Aerial desktops and explicit static screensaver selections; unknown or inherited `default` screensavers preserve all videos. The helper does not change settings or prevent downloads; in Wallpaper settings, “Show on all Spaces” applies your static selection to every Space and display.

## Shared Rust build cache

Direct heavy Cargo builds and tests (`cargo build`, `cargo check`, `cargo test`) from desk sessions run through `workspace-pool <worktree> -- <cargo command>`. It serializes builds per repository with a lock and sets `CARGO_TARGET_DIR` to one shared target under `~/code/.workspace-pool/<repo>/target`, bounding disk use to one target per repository instead of one per worktree. Do not wrap `cargo-shared` (it rejects `CARGO_TARGET_DIR`) or scripts that expect a worktree's own `target/` (for example `aoe-core-dev-sync`).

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

Fill in [machine-specific values](local.yaml.example) in `.chezmoidata/local.yaml`. That file is gitignored; the repository carries it encrypted as `local.yaml.sops` (sops/age). On a machine with the age key in its Keychain (service `chezmoi`, account `sops_age_key`; copy it from Apple Passwords/1Password after transferring), run `.local/bin/local-data decrypt` — or just `chezmoi-deploy`, which decrypts before applying — to write `.chezmoidata/local.yaml`. After editing it, run `.local/bin/local-data encrypt` and commit `local.yaml.sops`; `local-data edit` does decrypt-edit-reencrypt in one step. `local.yaml.sops` and `.sops.yaml` are source-only and never rendered to `~`.

Before applying on an existing machine, set `umask = 0o077` in the active chezmoi TOML config without running `chezmoi init` (which regenerates it). Managed files become `0600` and directories `0700`, including external app bundles:

```sh
config="$(chezmoi data | jq -r '.chezmoi.configFile')"
yq -i -p=toml -o=toml '.umask = 63' "$config"
```

Also check for these existing-machine risks:

- If `~/.agent-of-empires/` exists, copy its complete contents to `~/.config/agent-of-empires/` before the first apply. AoE switches as soon as the destination exists. Verify `aoe list` and `aoe settings explain session.default_tool` before removing the old tree.
- If Homebridge uses `~/.homebridge`, stop its LaunchAgent, back up any existing `~/.config/homebridge`, and move the entire legacy directory there. Verify `config.json` parses before restarting.
- Colima is not auto-started. The managed profile's memory default is 10 GiB, and Colima cannot shrink disks. If the existing VM is larger than the managed 64 GiB default, raise the [profile's disk size](dot_colima/default/colima.yaml) to at least its current size, and reconcile its memory with a planned restart. Colima rewrites this file in its own commented format on every start, so a formatting-only `chezmoi diff` after a start is expected: the values are unchanged, and `chezmoi apply` restores the compact managed form. Review `colima status` and free space before starting it.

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

Keep secrets in Apple Passwords or 1Password, never tracked plaintext files; `.chezmoidata/local.yaml` is gitignored and its tracked copy `local.yaml.sops` is age-encrypted (the age identity is a 0600 Keychain item under service `chezmoi`, account `sops_age_key`; `security` reads the login keychain, not Apple Passwords' iCloud-synced store, so keep a copy of the key in Apple Passwords/1Password for transfer to another Mac and add it to that Mac's Keychain). For noninteractive access, `keychain_env` reads macOS Keychain items under service `chezmoi`. In a trusted repository's untracked `.envrc`:

```sh
source "$HOME/.config/direnv/lib/keychain.sh"
keychain_env MYAPP_API_KEY myapp_api_key
```

Review it, then run `direnv allow`. Shell startup doesn't load credentials globally. Alternatively, keep 1Password references in an ignored `fnox.local.toml` and use `fnox exec -- <command>` for command-scoped credentials.

One exception to Keychain-only: a process started from an SSH session cannot read the Keychain item — `security -w` fails with `errSecInteractionNotAllowed` (exit 36) and prints nothing. Both Linear readers avoid it the way `gh` does: the Linear MCP header reads the Linear CLI's 0600 credential file, and AoE's Linear plugin reads `~/.config/linear/api_key`, a 0600 one-line file (or `LINEAR_API_KEY`/`LINEAR_TOKEN` in its daemon's environment).

OMP uses the same global model preferences for direct and AoE sessions.
Explicit model choices, project settings, and environment overrides can take
precedence.

Freebuff CLI uses the model chosen in local data. Chezmoi writes that model into
`~/.config/manicode/settings.json` on apply and leaves other settings untouched.
An explicit `/model` pick in any Freebuff session rewrites the shared settings
file, so the configured model returns on the next `chezmoi apply`. Its unlimited
pricing is promotional and account-dependent.

AoE Serve runs behind Tailscale Serve with passphrase login (`--auth passphrase`),
not no-auth: the Desks plugin only accepts desk choices, card answers and
instruction approvals stamped as coming from a signed-in dashboard session, and
AoE sets that principal only for a passphrase/passkey login (`--auth none` and
token auth stamp every click as `token` and the plugin refuses them). The
passphrase is held in Keychain (service `chezmoi`, account `aoe_serve_passphrase`)
and a 0600 `~/.config/agent-of-empires/serve-passphrase`. The daemon records its
own copy in `serve.passphrase` while it runs: that survives `aoe serve --restart`
but is removed on clean shutdown, so a fresh start after `aoe serve --stop` or a
reboot takes the passphrase explicitly, e.g.
`AOE_SERVE_PASSPHRASE="$(cat ~/.config/agent-of-empires/serve-passphrase)" aoe serve --tailnet --auth passphrase`
(or `--passphrase-stdin`). A passkey enrolled from the tailnet hostname signs
daily use in without typing it.

The `aoe` MCP server in `.chezmoidata/mcp.yaml` expects the daemon on port 4097,
which `[serve] port` in `~/.config/agent-of-empires/config.toml` sets. The
`aoe-serve-start` helper starts it with
`aoe serve --tailnet --auth passphrase`, reading the passphrase from the 0600
`serve-passphrase` file. The login LaunchAgent runs it at load, every 5
minutes, and retries a failed start after 30 seconds, so a crash or a TUI/CLI
autostart in local token mode is repaired automatically. The helper checks
`~/.config/agent-of-empires/serve.launch` for `"tailnet": true` and
`"auth_mode": "passphrase"`; if another mode is running it stops that daemon
(detached) before starting the tailnet passphrase daemon. It binds loopback on
4097 and serves `https://<machine>.<tailnet>.ts.net` through `tailscale serve`,
reachable only inside the tailnet, and removes the route when the daemon stops.
It detaches into a managed daemon, which is what lets `aoe serve --stop` and `aoe update`
manage it later. The helper is idempotent, so `aoe-serve-start` is also safe
to run manually. `aoe serve --restart` replays the recorded launch and recalls
the recorded passphrase, so the tailnet passphrase policy survives daemon
restarts while the daemon is running; when a rebuild's restart fails, the
`aoe-core-dev-sync` helper clears a stale non-owned `:443` Tailscale Serve route
and falls back to `aoe-serve-start` instead of leaving the daemon down.
`AOE_NO_AUTOSTART=1` in the shell environment and GUI launchd session keeps the
TUI and CLI commands from falling back to a local token-mode daemon.

The `aoe` MCP entry authenticates with this machine's own dashboard login instead
of the daemon token: `aoe-mcp-auth` reads the session id and device-binding
secret from `~/.config/agent-of-empires/mcp-login` (0600; line 1 the session, line
2 the binding, minted by `POST /api/login` with the passphrase). The session
slides for 30 days on use; re-mint the file with the passphrase if it ever lapses.

Anything else that needs a daemon starts one itself: the AoE TUI, a CLI command,
or an agent autostarts one on port 4097 with no tailnet route and in the default
token mode, and it stays up until stopped or rebooted. AoE allows one daemon per
app dir, so a start refuses while one lives (`daemon already running`); stop it
first with `aoe serve --stop`, which works because AoE records how it was started.
Stopping the daemon takes the `aoe` MCP server and the cron plugin's scheduled
sessions down with it, and after a reboot nothing brings a daemon back: the
`daily-maintenance` cron job skips an occurrence the worker was not running for
rather than catching up, so a weekday run is lost unless the TUI, a CLI command,
an agent, or `aoe serve --tailnet --auth passphrase` starts a daemon that day.

The rendered MCP configs hold no Linear credential: the Linear server's
`Authorization` header runs `linear auth token` when the connection opens, the
same way the github entry runs `gh auth token`. The key itself lives in the
Linear CLI's own credential file (`~/.config/linear/credentials.toml`, mode 0600,
written by `linear auth login --plaintext`), so that read needs no Keychain and
no environment: it behaves the same in a directly launched `omp`, in an AoE
session whose ACP-declared servers go through the same header resolution, and
over SSH. It also survives `aoe update`, which restarts the daemon with the
launch record's flags and no environment. A Keychain-backed CLI login would have
put the read back on the login Keychain, which AoE's detached structured-view
workers cannot rely on being unlocked.

## Naya Create keyboard

Open the downloaded `~/Applications/OpenFlow-*.dmg` and copy `OpenFlow.app` into `~/Applications`. Grant Create Companion Input Monitoring and Accessibility permissions in macOS settings.

Open OpenFlow manually, then run `chezmoi apply` to load the repository profile. GUI edits to OpenFlow and Create Companion are captured as local Git commits; review them before deploying. The watchers don't push. If GUI and repository edits conflict, resolve the reported conflict before applying again.

**Applying dotfiles never flashes the keyboard.** Review profiles before writing to a device, and keep NayaFlow installed until OpenFlow's firmware and recovery support is verified for your hardware.
