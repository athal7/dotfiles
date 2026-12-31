#!/usr/bin/env bash
# Runtime checks for the AoE daemon start/restart helpers:
# - aoe-serve-start leaves a tailnet + passphrase daemon alone, replaces a
#   daemon in another mode (token or non-tailnet) after stopping it, uses the
#   0600 passphrase file, clears a foreign :443 route, and retries once after a
#   cleared-route race.
# - aoe-core-dev-sync clears a stale non-owned route before restart and falls
#   back to the tailnet passphrase helper when restart fails.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
START_SCRIPT="$REPO_ROOT/dot_local/bin/executable_aoe-serve-start"
SYNC_SCRIPT="$REPO_ROOT/dot_local/bin/executable_aoe-core-dev-sync"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/aoe-daemon-start-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT INT TERM

pass=0
fail=0
ok() { printf '  ok   %s\n' "$1"; pass=$((pass + 1)); }
no() { printf '  FAIL %s\n' "$1"; fail=$((fail + 1)); }
assert_eq() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (want '$3', got '$2')"; fi; }
assert_contains() { if printf '%s' "$2" | grep -Fq -- "$3"; then ok "$1"; else no "$1 (missing '$3' in: $2)"; fi; }
assert_not_contains() { if printf '%s' "$2" | grep -Fq -- "$3"; then no "$1 (unexpected '$3' in: $2)"; else ok "$1"; fi; }

write_launch() {
  local dir="$1" tailnet="$2" auth="$3"
  printf '{"tailnet": %s, "auth_mode": "%s"}\n' "$tailnet" "$auth" \
    >"$dir/home/.config/agent-of-empires/serve.launch"
}

make_env() {
  local dir="$1"
  mkdir -p "$dir/home/.config/agent-of-empires" "$dir/home/Library/Logs" "$dir/bin" "$dir/state"
  printf 'test-passphrase\n' >"$dir/home/.config/agent-of-empires/serve-passphrase"
  chmod 600 "$dir/home/.config/agent-of-empires/serve-passphrase"
  cat >"$dir/bin/aoe" <<'AOE'
#!/bin/sh
printf '%s\n' "$*" >>"$TEST_STATE/aoe_calls"
case "$1 $2" in
  "serve --status")
    [ -f "$TEST_STATE/running" ] && exit 0 || exit 1 ;;
  "serve --stop")
    rm -f "$TEST_STATE/running"
    rm -f "$HOME/.config/agent-of-empires/serve.launch"
    exit 0 ;;
  "serve --restart")
    [ -n "${AOE_SERVE_PASSPHRASE-}" ] && printf '%s' "$AOE_SERVE_PASSPHRASE" >"$TEST_STATE/restart_passphrase"
    if [ -f "$TEST_STATE/restart_fail" ]; then exit 1; fi
    touch "$TEST_STATE/running"
    exit 0 ;;
  "serve --tailnet")
    printf '%s' "${AOE_SERVE_PASSPHRASE-}" >"$TEST_STATE/passphrase_seen"
    if [ -f "$TEST_STATE/fail_once" ]; then rm -f "$TEST_STATE/fail_once"; exit 1; fi
    printf '{"auth_mode": "passphrase", "tailnet": true}\n' >"$HOME/.config/agent-of-empires/serve.launch"
    touch "$TEST_STATE/running"
    exit 0 ;;
esac
exit 0
AOE
  chmod +x "$dir/bin/aoe"
  cat >"$dir/bin/tailscale" <<'TS'
#!/bin/sh
printf '%s\n' "$*" >>"$TEST_STATE/tailscale_calls"
case "$1 $2" in
  "serve status")
    if [ -f "$TEST_STATE/route_8080" ]; then
      printf 'https://example.ts.net (tailnet only)\n|-- / proxy http://127.0.0.1:8080\n'
    elif [ -f "$TEST_STATE/route_4097" ]; then
      printf 'https://example.ts.net (tailnet only)\n|-- / proxy http://127.0.0.1:4097\n'
    fi ;;
  "serve --https=443")
    rm -f "$TEST_STATE/route_8080" "$TEST_STATE/route_4097" ;;
esac
exit 0
TS
  chmod +x "$dir/bin/tailscale"
}

run_start() {
  local dir="$1"
  (cd "$dir" && env -u AOE_SERVE_PASSPHRASE -u AOE_NO_AUTOSTART \
    HOME="$dir/home" XDG_CONFIG_HOME="$dir/home/.config" PATH="$dir/bin:$PATH" TEST_STATE="$dir/state" \
    sh "$START_SCRIPT") >"$dir/stdout" 2>"$dir/stderr"
}

echo "aoe-serve-start"
D="$WORK/start"
make_env "$D"
touch "$D/state/running"
write_launch "$D" true passphrase
run_start "$D"
assert_eq "matching daemon is left alone" "$(cat "$D/state/aoe_calls")" "serve --status"
if [ ! -f "$D/state/passphrase_seen" ]; then ok "no duplicate start"; else no "started a second daemon"; fi

D="$WORK/start-token"
make_env "$D"
touch "$D/state/running"
write_launch "$D" false token
run_start "$D"
assert_contains "token-mode daemon stopped" "$(cat "$D/state/aoe_calls")" "serve --stop"
assert_contains "token-mode daemon replaced tailnet passphrase" "$(cat "$D/state/aoe_calls")" "serve --tailnet --auth passphrase --port 4097 --no-open"
assert_eq "replacement passphrase comes from file" "$(cat "$D/state/passphrase_seen")" "test-passphrase"

D="$WORK/start-tailnet-token"
make_env "$D"
touch "$D/state/running"
write_launch "$D" true token
run_start "$D"
assert_contains "tailnet token-auth daemon stopped" "$(cat "$D/state/aoe_calls")" "serve --stop"
assert_contains "tailnet token-auth daemon replaced" "$(cat "$D/state/aoe_calls")" "serve --tailnet --auth passphrase --port 4097 --no-open"

D="$WORK/start-token-no-passphrase"
make_env "$D"
rm -f "$D/home/.config/agent-of-empires/serve-passphrase"
touch "$D/state/running"
write_launch "$D" false token
if run_start "$D"; then no "missing passphrase fails"; else ok "missing passphrase fails"; fi
assert_not_contains "missing passphrase leaves daemon running" "$(cat "$D/state/aoe_calls")" "serve --stop"

D="$WORK/start-route"
make_env "$D"
touch "$D/state/route_8080"
run_start "$D"
assert_contains "foreign route cleared" "$(cat "$D/state/tailscale_calls")" "serve --https=443 off"
assert_contains "started tailnet passphrase daemon" "$(cat "$D/state/aoe_calls")" "serve --tailnet --auth passphrase --port 4097 --no-open"
assert_eq "passphrase comes from file" "$(cat "$D/state/passphrase_seen")" "test-passphrase"

D="$WORK/start-retry"
make_env "$D"
touch "$D/state/fail_once"
run_start "$D"
assert_eq "failed start retried once" "$(grep -c '^serve --tailnet' "$D/state/aoe_calls")" "2"
assert_contains "route cleared after failed start" "$(cat "$D/state/tailscale_calls")" "serve --https=443 off"

echo "aoe-core-dev-sync fallback"
make_sync_env() {
  local dir="$1"
  make_env "$dir"
  mkdir -p "$dir/src"
  git -C "$dir/src" init -q -b main
  git -C "$dir/src" config user.name Test
  git -C "$dir/src" config user.email test@example.invalid
  printf 'x\n' >"$dir/src/file"
  git -C "$dir/src" add file
  git -C "$dir/src" commit -qm init
  mkdir -p "$dir/src/target/dev-release" "$dir/dest" "$dir/bin"
  cat >"$dir/bin/cargo" <<EOF
#!/bin/sh
printf 'build\n' >>"\$TEST_STATE/cargo_calls"
cat >"$dir/src/target/dev-release/aoe" <<'AOE'
#!/bin/sh
printf '%s\n' "\$*" >>"\$TEST_STATE/aoe_calls"
case "\$1 \$2" in
  "serve --status")
    [ -f "\$TEST_STATE/running" ] && exit 0 || exit 1 ;;
  "serve --restart")
    if [ -f "\$TEST_STATE/restart_fail" ]; then exit 1; fi
    touch "\$TEST_STATE/running"
    exit 0 ;;
  "serve --tailnet")
    printf '%s' "\${AOE_SERVE_PASSPHRASE-}" >"\$TEST_STATE/passphrase_seen"
    printf '{"auth_mode": "passphrase", "tailnet": true}\n' >"\$HOME/.config/agent-of-empires/serve.launch"
    touch "\$TEST_STATE/running"
    exit 0 ;;
esac
exit 0
AOE
chmod +x "$dir/src/target/dev-release/aoe"
EOF
  chmod +x "$dir/bin/cargo"
  cat >"$dir/bin/security" <<'EOF'
#!/bin/sh
exit 1
EOF
  chmod +x "$dir/bin/security"
  cat >"$dir/bin/osascript" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >>"$TEST_STATE/osascript_calls"
exit 0
EOF
  chmod +x "$dir/bin/osascript"
  cat >"$dir/bin/sysctl" <<'EOF'
#!/bin/sh
key="$2"
case "$1" in -n) ;; *) key="$1" ;; esac
case "$key" in
  vm.swapusage)
    printf 'total = 4096.00M  used = %sM  free = 1.00M  (encrypted)\n' "${TEST_SWAP_USED:-100.00}" ;;
  vm.loadavg)
    printf '{ %s 0.10 0.10 }\n' "${TEST_LOAD1:-0.20}" ;;
  hw.ncpu)
    printf '%s\n' "${TEST_NCPU:-4}" ;;
esac
exit 0
EOF
  chmod +x "$dir/bin/sysctl"
}

run_sync() {
  local dir="$1"; shift
  (cd "$dir" && env -u AOE_SERVE_PASSPHRASE -u AOE_BUILD_MAX_SWAP_MB -u AOE_BUILD_MAX_LOAD \
    TEST_SWAP_USED="${TEST_SWAP_USED:-100.00}" TEST_LOAD1="${TEST_LOAD1:-0.20}" TEST_NCPU="${TEST_NCPU:-4}" "$@" \
    HOME="$dir/home" XDG_CONFIG_HOME="$dir/home/.config" PATH="$dir/bin:$PATH" TEST_STATE="$dir/state" \
    AOE_CORE_SRC="$dir/src" AOE_BIN="$dir/dest/aoe" \
    XDG_STATE_HOME="$dir/home/.local/state" \
    AOE_SERVE_START="$START_SCRIPT" \
    sh "$SYNC_SCRIPT") >"$dir/stdout" 2>"$dir/stderr"
}

D="$WORK/sync-route"
make_sync_env "$D"
touch "$D/state/route_8080"
run_sync "$D"
assert_contains "stale route cleared before restart" "$(cat "$D/state/tailscale_calls")" "serve --https=443 off"
assert_contains "restart attempted" "$(cat "$D/state/aoe_calls")" "serve --restart"

D="$WORK/sync-fallback"
make_sync_env "$D"
touch "$D/state/restart_fail"
run_sync "$D"
assert_contains "restart failed and fallback started tailnet daemon" "$(cat "$D/state/aoe_calls")" "serve --tailnet --auth passphrase --port 4097 --no-open"
assert_eq "fallback sourced passphrase file" "$(cat "$D/state/passphrase_seen")" "test-passphrase"

echo "aoe-core-dev-sync pressure guard"
D="$WORK/sync-defer-swap"
make_sync_env "$D"
mkdir -p "$D/home/.local/state/aoe-core-dev-sync"
printf 'oldstamp\n' >"$D/home/.local/state/aoe-core-dev-sync/installed-commit"
TEST_SWAP_USED=2700.00 run_sync "$D"
if [ ! -f "$D/state/cargo_calls" ]; then ok "swap pressure defers the build"; else no "swap pressure ran cargo"; fi
assert_contains "defer notification names swap pressure" "$(cat "$D/state/osascript_calls" 2>/dev/null || true)" "swap pressure"
assert_contains "defer notification says deferred" "$(cat "$D/state/osascript_calls" 2>/dev/null || true)" "; deferred"
assert_eq "defer keeps installed-commit" "$(cat "$D/home/.local/state/aoe-core-dev-sync/installed-commit")" "oldstamp"

D="$WORK/sync-defer-load"
make_sync_env "$D"
TEST_LOAD1=9.50 TEST_NCPU=4 run_sync "$D"
if [ ! -f "$D/state/cargo_calls" ]; then ok "load above 2x cores defers the build"; else no "load pressure ran cargo"; fi
assert_contains "defer notification names load pressure" "$(cat "$D/state/osascript_calls" 2>/dev/null || true)" "load pressure"

D="$WORK/sync-healthy"
make_sync_env "$D"
TEST_SWAP_USED=100.00 TEST_LOAD1=1.00 TEST_NCPU=4 run_sync "$D"
if [ -f "$D/state/cargo_calls" ]; then ok "healthy machine builds normally"; else no "healthy machine skipped the build"; fi
if [ -x "$D/dest/aoe" ]; then ok "healthy build installs the binary"; else no "healthy build did not install the binary"; fi

D="$WORK/sync-override-swap"
make_sync_env "$D"
TEST_SWAP_USED=2700.00 run_sync "$D" AOE_BUILD_MAX_SWAP_MB=5000
if [ -f "$D/state/cargo_calls" ]; then ok "AOE_BUILD_MAX_SWAP_MB raises swap threshold"; else no "swap override ignored"; fi

D="$WORK/sync-override-load"
make_sync_env "$D"
TEST_LOAD1=9.50 TEST_NCPU=4 run_sync "$D" AOE_BUILD_MAX_LOAD=20
if [ -f "$D/state/cargo_calls" ]; then ok "AOE_BUILD_MAX_LOAD raises load threshold"; else no "load override ignored"; fi

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
