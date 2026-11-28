#!/usr/bin/env bash
# Runtime behavior of aoe-sweep: it must nudge only a session parked at an empty
# prompt, and must never revive one, answer a dialog, or start a second session.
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

# Stub records only the calls the dispatcher is allowed to make. `ps` is absent
# on purpose: its state was the thing that lied, so a call to it must fail.
cat >"$BIN/aoe" <<'EOF'
#!/usr/bin/env bash
set -u
case "$*" in
  "list --json --no-autostart")
    [ "${LIST_FAIL:-}" != 1 ] || { echo "daemon not running" >&2; exit 1; }
    cat "$TEST_FIXTURES/list.json"
    ;;
  "session capture "*)
    [ "${CAPTURE_FAIL:-}" != 1 ] || { echo "no such pane" >&2; exit 1; }
    pane="$TEST_FIXTURES/pane-${3}.txt"
    [ -f "$pane" ] || pane="$TEST_FIXTURES/pane.txt"
    [ -f "$pane" ] || { echo "no such pane" >&2; exit 1; }
    cat "$pane"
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

# $1: titles to list, space separated. A title left out is a deleted session.
write_list() {
  local list='[' sep='' t
  for t in $1; do
    for i in 0 1 2; do
      [ "${titles[$i]}" = "$t" ] || continue
      list+="$sep{\"id\":\"${ids[$i]}\",\"title\":\"$t\",\"state\":\"live\"}"
      sep=','
    done
  done
  printf '%s]\n' "$list" >"$TEST_FIXTURES/list.json"
}

# A real capture is coloured, so the prompt row carries escapes like this one.
printf ' \033[38;2;158;252;98m\xe2\x9d\xaf \xe2\x96\x8dAdd to the current task\033[0m\n \033[38;2;172;179;191mDeepSeek V4.1\033[0m \xc2\xb7 ~/code/w\n' \
  >"$TEST_FIXTURES/pane-ready.txt"

# A turn still running: the composer is there, the status line sits above it.
cat >"$TEST_FIXTURES/pane-working.txt" <<'PANE'
  • Thinking
    ...review 6206 next, then post 6085.
 working...                                  1m 52s  ■ Esc
 ❯ ▍Add to the current task
 DeepSeek V4.1 Flash Efficient · ~/code/w · /model to change
PANE

# A released session: the dialog replaced the composer, so no prompt row at all.
cat >"$TEST_FIXTURES/pane-released.txt" <<'PANE'
┌───────────────────────────────────────────────────────┐
│ This session was released. Choose a model to start a  │
│ new session.                                          │
│ Enter: retry  Esc: back to draft                      │
└───────────────────────────────────────────────────────┘
 DeepSeek V4.1 Flash Efficient · ~/code/w · /model to change
PANE

# A question asked at the composer instead of over it.
cat >"$TEST_FIXTURES/pane-prompt.txt" <<'PANE'
 Do you want to proceed? (y/n)
 ❯ ▍Add to the current task
 DeepSeek V4.1 Flash Efficient · ~/code/w · /model to change
PANE

set_panes() {
  local i=0 p
  for p in "$@"; do
    cp "$TEST_FIXTURES/pane-$p.txt" "$TEST_FIXTURES/pane-${ids[$i]}.txt"
    i=$((i + 1))
  done
}

# Only the parked session is nudged; a running turn and a dialog are left alone.
write_list "reviews prs issues"
set_panes ready working released
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "sweep exited nonzero on a normal run"
[ "$(wc -l <"$SENDS" | tr -d ' ')" = 1 ] || fail "expected exactly one send, got: $(cat "$SENDS")"
send=$(cat "$SENDS")
case $send in "send --no-revive 1111111111111111 "*) ;; *) fail "wrong send call: $send" ;; esac
case $send in *"where my review is requested"*) ;; *) fail "reviews prompt not delivered: $send" ;; esac
case $out in *"skip prs: a turn is in progress"*) ;; *) fail "did not skip a running turn: $out" ;; esac
case $out in *"skip issues: no prompt on screen"*) ;; *) fail "did not skip a dialog: $out" ;; esac

# Every session busy: nothing is sent anywhere.
set_panes working working working
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero when every session was busy"
[ -s "$SENDS" ] && fail "sent mid-turn: $(cat "$SENDS")"
case $out in *"skip reviews: a turn is in progress"*) ;; *) fail "missing busy report: $out" ;; esac

# A question at the composer is a person's to answer.
set_panes prompt ready ready
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero with a prompt at the composer"
[ "$(wc -l <"$SENDS" | tr -d ' ')" = 2 ] || fail "expected only prs and issues to sweep: $(cat "$SENDS")"
case $out in *"skip reviews: a dialog is waiting at the prompt"*) ;; *) fail "did not skip the prompt: $out" ;; esac

# Dry run reports intent without sending.
set_panes ready ready ready
: >"$SENDS"
out=$("$BIN/aoe-sweep" --dry-run) || fail "dry run exited nonzero"
[ -s "$SENDS" ] && fail "dry run sent: $(cat "$SENDS")"
case $out in *"would sweep reviews"*) ;; *) fail "dry run did not report: $out" ;; esac

# A deleted session is reported, not created; the rest still sweep.
write_list "prs issues"
set_panes ready ready ready
: >"$SENDS"
out=$("$BIN/aoe-sweep") || fail "exited nonzero with a missing session"
case $out in *"skip reviews: no such session"*) ;; *) fail "missing session report: $out" ;; esac
[ "$(wc -l <"$SENDS" | tr -d ' ')" = 2 ] || fail "expected prs and issues to sweep: $(cat "$SENDS")"

# An unreadable pane is skipped rather than typed at blind.
write_list "reviews prs issues"
set_panes ready ready ready
: >"$SENDS"
out=$(CAPTURE_FAIL=1 "$BIN/aoe-sweep") || fail "exited nonzero with an unreadable pane"
[ -s "$SENDS" ] && fail "sent without reading the pane: $(cat "$SENDS")"
case $out in *"skip reviews: cannot read pane"*) ;; *) fail "missing capture failure report: $out" ;; esac

# Failures are loud, not silent.
set_panes ready ready ready
if LIST_FAIL=1 "$BIN/aoe-sweep" >/dev/null 2>&1; then fail "accepted a failed aoe list"; fi
if SEND_FAIL=1 "$BIN/aoe-sweep" >/dev/null 2>&1; then fail "accepted a failed send"; fi

printf 'aoe-sweep scenarios passed\n'
