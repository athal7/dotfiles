#!/usr/bin/env bash
# Server-profile checks: the things a `chezmoi diff` on the Mac cannot show.
#
# Everything asserted here is a runtime property of the templates rather than a
# line of their output: that init works without a TTY, that the server profile
# changes what chezmoi manages, that AoE itself accepts the rendered config and
# re-serializes it byte for byte, and that a template that shells out to `gh`
# still renders when `gh` is absent. Literal key/value assertions belong in the
# diff you review before `chezmoi-deploy`, not here.
#
# Needs chezmoi, jq, and the AoE nightly (its config schema is what the config
# template is written against). Runs in a throwaway HOME, so it touches nothing.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/aoe-server-profile.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT INT TERM

for bin in chezmoi aoe jq git; do
  command -v "$bin" >/dev/null 2>&1 || {
    echo "missing '$bin' on PATH; see README for the AoE nightly install" >&2
    exit 1
  }
done

pass=0
fail=0
ok() { printf '  ok   %s\n' "$1"; pass=$((pass + 1)); }
no() { printf '  FAIL %s\n' "$1"; fail=$((fail + 1)); }
eq() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (want '$3', got '$2')"; fi; }

H="$WORK/home"
mkdir -p "$H"
# chezmoi and AoE follow XDG_CONFIG_HOME when it is set, and a CI runner sets it
# to its own user's config dir. Pin every XDG dir under the throwaway home so
# nothing is written outside it and the paths this script edits are the ones
# chezmoi actually used, whatever the host has exported.
export XDG_CONFIG_HOME="$H/.config"
export XDG_DATA_HOME="$H/.local/share"
export XDG_STATE_HOME="$H/.local/state"
export XDG_CACHE_HOME="$H/.cache"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CACHE_HOME"
cmo() { HOME="$H" chezmoi --source "$REPO_ROOT" "$@"; }
# shellcheck disable=SC2317 # referenced by the EXIT trap after the subshell
stop_aoe() { HOME="$H" aoe serve --stop >/dev/null 2>&1 || true; }
trap 'stop_aoe; rm -rf "$WORK"' EXIT INT TERM

echo "init without a TTY"
if cmo init --no-tty >"$WORK/init.log" 2>&1; then
  ok "chezmoi init succeeds with no terminal"
else
  no "chezmoi init with no terminal"
  tail -5 "$WORK/init.log" | sed 's/^/       /'
fi
eq "init records the server profile" "$(cmo data --format json | jq -r '.profile')" "server"

echo "managed set"
count() { cmo managed 2>/dev/null | grep -cE "$1" || true; }
eq "server leaves out the macOS app trees" "$(count '^(Library|Applications)/')" "0"
eq "server leaves out the macOS run scripts" "$(count '^\.chezmoiscripts/')" "0"

# Flip the recorded profile to prove the exclusions are driven by it and not by
# the host we happen to run on (CI is Linux, the Mac is darwin).
sed -i.bak 's/^\( *\)profile = "server"/\1profile = "macos"/' "$H/.config/chezmoi/chezmoi.toml"
if [ "$(count '^(Library|Applications)/')" -gt 0 ]; then
  ok "macOS profile still manages the app trees"
else
  no "macOS profile manages the app trees"
fi
if [ "$(count '^\.chezmoiscripts/')" -gt 0 ]; then
  ok "macOS profile still manages the run scripts"
else
  no "macOS profile manages the run scripts"
fi
sed -i.bak2 's/^\( *\)profile = "macos"/\1profile = "server"/' "$H/.config/chezmoi/chezmoi.toml"
eq "server profile is restored" "$(cmo data --format json | jq -r '.profile')" "server"

echo "rendered AoE config"
cfg="$H/.config/agent-of-empires/config.toml"
mkdir -p "$(dirname "$cfg")"
# Render to a temp path and move it into place: a fresh box has no destination
# file, and creating an empty one first would change what the template merges.
if cmo cat "$cfg" >"$WORK/render.toml" 2>"$WORK/cat.log"; then
  install -m 600 "$WORK/render.toml" "$cfg"
  ok "renders ~/.config/agent-of-empires/config.toml"
else
  no "renders the AoE config"
  tail -5 "$WORK/cat.log" | sed 's/^/       /'
fi

# AoE's own schema decides whether the render is a valid config and what the
# daemon actually resolves out of it: `session.default_tool` is what starts a
# session, and `acp.allowed_agents` is what the ACP layer will launch.
explain() { HOME="$H" aoe settings explain "$1" 2>/dev/null | sed -n "s/^$1 = //p"; }
# Not acp.default_agent: AoE resolves that against the agents registered in this
# throwaway HOME, and the bundled aoe-agent is not one of them, so it falls back
# to a built-in agent whatever the template says. The render's own value is in
# the diff; what matters here is that AoE accepts the file at all.
eq "AoE accepts the render and resolves the session tool" "$(explain session.default_tool)" '"omp"'
eq "AoE accepts the render's ACP allowlist" "$(explain acp.allowed_agents)" '["omp","aoe-agent"]'

# Byte-identity: AoE rewrites the whole file on any settings mutation, in its own
# key order and with its schema defaults filled in. Disable/enable is the
# cheapest offline mutation; if the render is not already canonical the file
# drifts, and every later `chezmoi diff` shows a phantom change.
# `default_profile = "main"` is only kept while that profile exists; create it
# the way the install flow does before AoE rewrites the file.
HOME="$H" aoe profile create main >/dev/null 2>&1 || true
cp "$cfg" "$WORK/rendered.toml"
HOME="$H" aoe plugin disable aoe.web >/dev/null 2>&1 || true
HOME="$H" aoe plugin enable aoe.web >/dev/null 2>&1 || true
if cmp -s "$WORK/rendered.toml" "$cfg"; then
  ok "AoE re-serializes the render byte for byte"
else
  no "render survives an AoE rewrite unchanged"
  diff -u "$WORK/rendered.toml" "$cfg" | sed -n '3,25p' | sed 's/^/       /'
fi

echo "render without gh"
CHEZMOI_BIN="$(command -v chezmoi)"
# A bin dir holding nothing but chezmoi: CI images ship `gh`, so trimming PATH
# to /usr/bin:/bin still finds an unauthenticated one, which is not the fresh
# server this check is about.
BIN="$WORK/bin"
mkdir -p "$BIN"
ln -s "$CHEZMOI_BIN" "$BIN/chezmoi"
if PATH="$BIN" HOME="$H" "$BIN/chezmoi" cat "$H/.config/git/config" >"$WORK/gitconfig" 2>"$WORK/git.log"; then
  ok "git config renders with no gh on PATH"
  email="$(git config --file "$WORK/gitconfig" --get user.email || true)"
  if [ -n "$email" ]; then
    ok "identity falls back to a usable email"
  else
    no "identity falls back to a usable email"
  fi
else
  no "git config renders without gh"
  tail -3 "$WORK/git.log" | sed 's/^/       /'
fi

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
