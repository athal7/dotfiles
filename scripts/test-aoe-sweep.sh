#!/usr/bin/env bash
# Runtime behavior of aoe-sweep: it must nudge only idle sessions and must
# never revive, answer a dialog, or launch a second session.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/aoe-sweep-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

BIN="$WORK/bin"
mkdir -p "$BIN" "$WORK/fixtures"
cp "$ROOT/dot_local/bin/executable_aoe-sweep" "$BIN/aoe-sweep"
chmod +x "$BIN/aoe-sweep"
export TEST_FIXTURES="$WORK/fixtures"
export SENDS="$WORK/sends.log"
: >"$SENDS"

fail() { printf 'FAIL: %s\n' "$1" >&2; exit 1; }

# Stub records only the calls the dispatcher is allowed to make; anything else
# (a different subcommand reaching for a pane or a session create) is a bug.
cat >"$BIN/aoe" <<'EOF'
#!/usr/bin/env bash
set -u
case "$*" in
  "list --json --no-autostart")
    [ "${LIST_FAIL:-}" != 1 ] || { echo "daemon not running" >&2; exit 1; }
    cat "$TEST_FIXTURES/list.json"
    ;;
  "ps --json --no-autostart")
    cat "$TEST_FIXTURES/ps.json"
    ;;
  "session capture "*)
    [ "${CAPTURE_FAIL:-}" != 1 ] || { echo "no such pane" >&2; exit 1; }
    # The pane the session would show; a released session shows the model picker.
    cat "$TEST_FIXTURES/pane.txt"
    ;;
  "send --no-revive "*)
    printf '%s\n' "$*" >>"$SENDS"
    [ "${SEND_FAIL:-}" != 1 ] || exit 1
    ;;
  *)
    printf 'unexpected aoe call: %s\n' "$*" >&2
    exit 99
    ;;
esac
EOF
chmod +x "$BIN/aoe"
export AOE_BIN="$BIN/aoe"

ids=(1111111111111111 2222222222222222 3333333333333333)
titles=(reviews prs issues)
write_fixtures() {
  # $1..$3: state per title ("" = absent from `ps`, "missing" = not in `list`)
  local list='[' ps='[' list_sep='' ps_sep=''
  for i in 0 1 2; do
    if [ "${state[$i]}" != missing ]; then
      list+="$list_sep{\"id\":\"${ids[$i]}\",\"title\":\"${titles[$i]}\",\"state\":\"live\"}"
      list_sep=','
    fi
    if [ -n "${state[$i]}" ] && [ "${state[$i]}" != missing ]; then
      ps+="$ps_sep{\"session\":\"${ids[$i]}\",\"state\":\"${state[$i]}\"}"
      ps_sep=','
    fi
  done
  list+=']'; ps+=']'
  printf '%s\n' "$list" >"$TEST_FIXTURES/list.json"
  printf '%s\n' "$ps" >"$TEST_FIXTURES/ps.json"
}

# An ordinary idle pane: the composer is waiting for a message.
cat >"$TEST_FIXTURES/pane-ready.txt" <<'EOF'
│ ? for help · /model to change · Chat: Reviewing Requested PRs │
EOF

# A released session: `idle` per the status rule, but the model picker is up.
cat >"$TEST_FIXTURES/pane-released.txt" <<'EOF'
┌───────────────────────────────────────────────────────┐
│ This session was released. Choose a model to start a  │
│ new session.                                          │
│ Enter: retry  Esc: back to draft                      │
└───────────────────────────────────────────────────────┘
EOF
cp "$TEST_FIXTURES/pane-ready.txt" "$TEST_FIXTURES/pane.txt"

# Only `reviews` is idle; the other two are busy or blocked on a person.
state=(idle running waiting)
write_fixtures
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "sweep exited nonzero on a normal run"
[ "$(wc -l <"$SENDS" | tr -d ' ')" = 1 ] || fail "expected exactly one send, got: $(cat "$SENDS")"
send=$(cat "$SENDS")
case $send in "send --no-revive 1111111111111111 "*) ;; *) fail "wrong send call: $send" ;; esac
case $send in *"where my review is requested"*) ;; *) fail "reviews prompt not delivered: $send" ;; esac
case $out in *"skip prs: running"*) ;; *) fail "did not skip a running sweep: $out" ;; esac
case $out in *"skip issues: waiting"*) ;; *) fail "did not skip a dialog: $out" ;; esac

# A stopped session stays stopped: no send and no revive.
state=("" "" "")
write_fixtures
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero when nothing was running"
[ -s "$SENDS" ] && fail "sent to a session that is not running: $(cat "$SENDS")"
case $out in *"skip reviews: not running"*) ;; *) fail "missing not-running report: $out" ;; esac

# A deleted session is reported, not created.
state=(missing idle idle)
write_fixtures
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero with a missing session"
case $out in *"skip reviews: no such session"*) ;; *) fail "missing session report: $out" ;; esac
[ "$(wc -l <"$SENDS" | tr -d ' ')" = 2 ] || fail "expected prs and issues to sweep: $(cat "$SENDS")"

# Dry run reports intent without touching a pane.
state=(idle idle idle)
write_fixtures
: >"$SENDS"
out=$("$BIN/aoe-sweep" --dry-run) || fail "dry run exited nonzero"
[ -s "$SENDS" ] && fail "dry run sent: $(cat "$SENDS")"
case $out in *"would sweep reviews"*) ;; *) fail "dry run did not report: $out" ;; esac

# A released session reports `idle` while the model picker is up; typing at it
# would answer the dialog, so the pane is read and the send is skipped.
state=(idle idle idle)
write_fixtures
cp "$TEST_FIXTURES/pane-released.txt" "$TEST_FIXTURES/pane.txt"
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero with a released session"
[ -s "$SENDS" ] && fail "typed into a released session's dialog: $(cat "$SENDS")"
case $out in *"skip reviews: released"*) ;; *) fail "missing released report: $out" ;; esac
cp "$TEST_FIXTURES/pane-ready.txt" "$TEST_FIXTURES/pane.txt"

# An unreadable pane is skipped rather than typed at blind.
state=(idle idle idle)
write_fixtures
: >"$SENDS"
out=$(CAPTURE_FAIL=1 "$BIN/aoe-sweep") || fail "exited nonzero with an unreadable pane"
[ -s "$SENDS" ] && fail "sent without reading the pane: $(cat "$SENDS")"
case $out in *"skip reviews: cannot read pane"*) ;; *) fail "missing capture failure report: $out" ;; esac

# Failures are loud, not silent.
state=(idle idle idle)
write_fixtures
if LIST_FAIL=1 "$BIN/aoe-sweep" >/dev/null 2>&1; then fail "accepted a failed aoe list"; fi
if SEND_FAIL=1 "$BIN/aoe-sweep" >/dev/null 2>&1; then fail "accepted a failed send"; fi

printf 'aoe-sweep scenarios passed\n'
