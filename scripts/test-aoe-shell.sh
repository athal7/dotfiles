#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/home" "$WORK/bin"
cat >"$WORK/bin/security" <<'EOF'
#!/bin/sh
printf 'lookup %s\n' "$*" >> "$LOOKUPS"
account=
while [ $# -gt 0 ]; do
  case $1 in
    -a) account=$2; shift 2 ;;
    *) shift ;;
  esac
done
if [ "$account" = "aoe_serve_passphrase" ]; then
  [ "${MISSING_PASSPHRASE:-}" != 1 ] || exit 1
  printf '%s' "${PASSPHRASE_KEY-serve-test-passphrase}"
else
  [ "${MISSING_KEY:-}" != 1 ] || exit 1
  printf '%s' "${KEYCHAIN_KEY-keychain-test-key}"
fi
EOF
cat >"$WORK/bin/aoe" <<'EOF'
#!/bin/sh
printf '%s|%s|%s\n' "${LINEAR_API_KEY-unset}" "${LINEAR_TOKEN-unset}" "${AOE_SERVE_PASSPHRASE-unset}" > "$PROBE"
exit 7
EOF
cp "$ROOT/dot_local/bin/executable_linear-api-key" "$WORK/bin/linear-api-key"
cp "$ROOT/dot_local/bin/executable_aoe-serve-passphrase" "$WORK/bin/aoe-serve-passphrase"
chmod +x "$WORK/bin/security" "$WORK/bin/aoe" "$WORK/bin/linear-api-key" "$WORK/bin/aoe-serve-passphrase"
run_shell() {
  local command=${1:---version}
  shift || true
  # shellcheck disable=SC2016 # The invoked zsh expands these expressions.
  env -i HOME="$WORK/home" PATH="$WORK/bin:/usr/bin:/bin" \
    XDG_STATE_HOME="$WORK/state" XDG_CACHE_HOME="$WORK/cache" \
    LOOKUPS="$WORK/lookups" PROBE="$WORK/probe" AOE_COMMAND="$command" "$@" \
    /bin/zsh -df -c '
      source "$1" 2>/dev/null
      aoe ${=AOE_COMMAND}
      result=$?
      print -r -- "${LINEAR_API_KEY-unset}|${LINEAR_TOKEN-unset}|$result"
    ' -- "$ROOT/dot_zshrc.tmpl"
}
# A shell-started daemon gets the key; the parent shell and unrelated children do not.
[[ "$(run_shell)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|unset' ]]
grep -q aoe_serve_passphrase "$WORK/lookups" && exit 1
# Explicit credentials win without touching Keychain, including the token alias.
rm "$WORK/lookups"
[[ "$(run_shell --version LINEAR_API_KEY=explicit-key)" == 'explicit-key|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'explicit-key|unset|unset' ]]
[[ ! -e "$WORK/lookups" ]]
[[ "$(run_shell --version LINEAR_TOKEN=explicit-token)" == 'unset|explicit-token|7' ]]
[[ "$(cat "$WORK/probe")" == 'unset|explicit-token|unset' ]]
[[ ! -e "$WORK/lookups" ]]
# Missing or empty credentials must not prevent non-Linear AoE use.
[[ "$(run_shell --version MISSING_KEY=1)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'unset|unset|unset' ]]
[[ "$(run_shell --version KEYCHAIN_KEY=)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'unset|unset|unset' ]]
# Only `aoe serve` receives the passphrase, and it comes from Keychain by default.
rm -f "$WORK/lookups"
[[ "$(run_shell 'serve --status')" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|serve-test-passphrase' ]]
grep -q aoe_serve_passphrase "$WORK/lookups"
rm -f "$WORK/lookups"
[[ "$(run_shell 'serve --status' AOE_SERVE_PASSPHRASE=explicit-passphrase)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|explicit-passphrase' ]]
grep -q aoe_serve_passphrase "$WORK/lookups" && exit 1
# Missing passphrase must not stop `aoe serve`.
[[ "$(run_shell 'serve --status' MISSING_PASSPHRASE=1)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|unset' ]]
# A 0600 key file supplies the Linear key and passphrase when Keychain cannot be
# read, as over SSH; an exported value still wins over it.
mkdir -p "$WORK/home/.config/linear" "$WORK/home/.config/agent-of-empires"
printf 'file-test-key\n' >"$WORK/home/.config/linear/api_key"
chmod 600 "$WORK/home/.config/linear/api_key"
printf 'file-test-passphrase\n' >"$WORK/home/.config/agent-of-empires/serve-passphrase"
chmod 600 "$WORK/home/.config/agent-of-empires/serve-passphrase"
rm -f "$WORK/lookups"
[[ "$(run_shell --version MISSING_KEY=1)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'file-test-key|unset|unset' ]]
[[ ! -e "$WORK/lookups" ]]
[[ "$(run_shell 'serve --status' MISSING_KEY=1 MISSING_PASSPHRASE=1)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'file-test-key|unset|file-test-passphrase' ]]
[[ ! -e "$WORK/lookups" ]]
[[ "$(run_shell 'serve --status' LINEAR_API_KEY=explicit-key AOE_SERVE_PASSPHRASE=explicit-passphrase)" == 'explicit-key|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'explicit-key|unset|explicit-passphrase' ]]
# An empty key file falls back to Keychain rather than sending a blank credential.
printf '\n' >"$WORK/home/.config/linear/api_key"
[[ "$(run_shell --version)" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|unset' ]]
printf '\n' >"$WORK/home/.config/agent-of-empires/serve-passphrase"
[[ "$(run_shell 'serve --status')" == 'unset|unset|7' ]]
[[ "$(cat "$WORK/probe")" == 'keychain-test-key|unset|serve-test-passphrase' ]]
printf 'AoE credential precedence, command scope, passphrase supply, key-file fallback, and missing-key behavior pass.\n'
