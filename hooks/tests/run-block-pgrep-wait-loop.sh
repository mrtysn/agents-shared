#!/bin/bash
# DESC: Run the block-pgrep-wait-loop PreToolUse hook against its case file
#
# Bash, not zsh, to match the hook under test and to keep working on Linux
# machines that sync agents-shared without /bin/zsh.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../block-pgrep-wait-loop.py"
CASES="$HERE/block-pgrep-wait-loop-cases.tsv"
CWD_FIXTURE="/Users/example/project"

usage() {
    cat <<'USAGE'
usage: run-block-pgrep-wait-loop.sh [-v] [case-file]

Feeds each case to the hook as a PreToolUse payload and compares the exit
status against the expected verdict (pass = 0, block = 2; the -monitor verdicts send the case as a Monitor call).

  -v   print every case, not just failures
USAGE
}

VERBOSE=0
while [ $# -gt 0 ]; do
    case "$1" in
        -v|--verbose) VERBOSE=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) CASES=$1; shift ;;
    esac
done

for f in "$HOOK" "$CASES"; do
    if [ ! -r "$f" ]; then
        echo "missing: $f" >&2
        exit 1
    fi
done

total=0
failed=0

while IFS=$'\t' read -r verdict command; do
    case "${verdict-}" in
        ''|'#'*) continue ;;
    esac
    if [ -z "${command-}" ]; then
        continue
    fi

    case "$verdict" in
        pass) want=0; tool=Bash ;;
        block) want=2; tool=Bash ;;
        pass-monitor) want=0; tool=Monitor ;;
        block-monitor) want=2; tool=Monitor ;;
        *) echo "unknown verdict '$verdict'" >&2; exit 1 ;;
    esac

    decoded=$(printf '%b' "$command")
    payload=$(jq -Rn --arg t "$tool" --arg c "$decoded" --arg cwd "$CWD_FIXTURE" \
        '{tool_name: $t, cwd: $cwd, tool_input: {command: $c}}')

    got=0
    reason=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || got=$?

    total=$((total + 1))
    oneline=$(printf '%s' "$command" | tr '\n' ' ')

    if [ "$got" = "$want" ]; then
        if [ "$VERBOSE" = "1" ]; then
            printf 'ok    %-6s %s\n' "$verdict" "$oneline"
        fi
    else
        failed=$((failed + 1))
        printf 'FAIL  want %s, got %s: %s\n' "$want" "$got" "$oneline"
        printf '      %s\n' "$(printf '%s' "$reason" | head -1)"
    fi
done < "$CASES"

# --- duplicate wait: a process already runs the same loop (fixture process list, nothing real runs)
run_dup() { # name want command-text ps-fixture
    local name=$1 want=$2 cmd=$3 fixture=$4 got=0 payload reason
    payload=$(jq -Rn --arg c "$cmd" '{tool_name: "Bash", tool_input: {command: $c}}')
    reason=$(printf '%s' "$payload" | BLOCK_WAIT_LOOP_ME=300 BLOCK_WAIT_LOOP_PS_FILE="$fixture" "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    if [ "$got" != "$want" ]; then
        failed=$((failed + 1))
        printf 'FAIL  dup %s: want %s, got %s\n' "$name" "$want" "$got"
    elif [ "$want" = 2 ] && ! printf '%s' "$reason" | grep -q "pid $5"; then
        failed=$((failed + 1))
        printf 'FAIL  dup %s: message lacks pid %s: %s\n' "$name" "$5" "$reason"
    elif [ "$VERBOSE" = "1" ]; then
        printf 'ok    dup %s\n' "$name"
    fi
}

TMPD=$(mktemp -d)
trap 'rm -rf "$TMPD"' EXIT
LOOP='while kill -0 32534 2>/dev/null; do sleep 30; done; echo ended'
SNAP='/bin/zsh -c source /snap.sh 2>/dev/null || true && \builtin setopt NO_EXTENDED_GLOB && eval '"'"'while kill -0 32534 2>/dev/null; do sleep 30; done; echo ended'"'"' < /dev/null && pwd -P >| /tmp/cwd'
printf '%s\n' "100 1 /sbin/launchd" "200 100 claude" "300 200 /bin/zsh hook-parent" \
    "4770 1 $SNAP" "4999 1 vim notes.txt" > "$TMPD/ps-running"
printf '%s\n' "100 1 /sbin/launchd" "4999 1 vim notes.txt" > "$TMPD/ps-none"
# the hook's own ancestor holds the loop text (the call being made): never a match
printf '%s\n' "100 1 /sbin/launchd" "200 100 $SNAP" "300 200 hook" > "$TMPD/ps-ancestor"

printf '%s\n' "77 1 sh -c $LOOP" > "$TMPD/ps-plain"
run_dup "running copy, eval-quoted" 2 "$LOOP" "$TMPD/ps-running" 4770
run_dup "running copy, plain text" 2 "$LOOP" "$TMPD/ps-plain" 77
run_dup "no copy running" 0 "$LOOP" "$TMPD/ps-none"
run_dup "different pid waited on" 0 'while kill -0 999 2>/dev/null; do sleep 30; done' "$TMPD/ps-running"
run_dup "loop without sleep" 0 'while read l; do echo $l; done' "$TMPD/ps-running"
run_dup "not a loop" 0 'echo while kill -0 32534' "$TMPD/ps-running"
run_dup "own ancestor is skipped" 0 "$LOOP" "$TMPD/ps-ancestor"

printf '\n%s cases, %s failed\n' "$total" "$failed"
[ "$failed" = "0" ]
