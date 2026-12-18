#!/bin/bash
# DESC: Run the refuse-protected-folders-in-background-session PreToolUse hook against its case file
#
# usage: run-refuse-protected-folders-in-background-session.sh [-v]
# The hook does nothing off macOS, so there the runner only says so.
#
# Bash, not zsh, to match the hook under test.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../refuse-protected-folders-in-background-session.sh"
CASES="$HERE/refuse-protected-folders-in-background-session-cases.tsv"

case "$OSTYPE" in darwin*) ;; *) echo "skipped: macOS only"; exit 0 ;; esac

total=0 failed=0
while IFS= read -r line; do
    case "$line" in ''|'#'*) continue ;; esac
    IFS=$'\t' read -r verdict session tool text <<<"$line"
    case "$verdict" in pass) want=0 ;; block) want=2 ;; *) echo "unknown verdict '$verdict'" >&2; exit 1 ;; esac
    case "$session" in bg) job=(CLAUDE_JOB_DIR=/Users/example/.claude/jobs/0) ;; fg) job=() ;; *) echo "unknown session '$session'" >&2; exit 1 ;; esac
    case "$tool" in
        Bash|Monitor) input=$(jq -n --arg c "${text//\\n/$'\n'}" '{command: $c}') ;;
        Grep|Glob) input=$(jq -n --arg p "${text%%|*}" --arg q "${text#*|}" '{pattern: $q} + if $p == "" then {} else {path: $p} end') ;;
        NotebookEdit) input=$(jq -n --arg p "$text" '{notebook_path: $p, new_source: "~/Documents"}') ;;
        *) input=$(jq -n --arg p "$text" '{file_path: $p, content: "~/Documents"}') ;;
    esac
    got=0
    reason=$(jq -n --arg t "$tool" --argjson i "$input" '{tool_name: $t, cwd: "/Users/example/project", tool_input: $i}' \
        | env -u CLAUDE_JOB_DIR HOME=/Users/example ${job[@]+"${job[@]}"} "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    # A pass must also be silent: a broken jq or perl line prints an error and would pass every case.
    if [ "$got" != "$want" ] || { [ "$want" = 0 ] && [ -n "$reason" ]; }; then
        failed=$((failed + 1))
        printf 'FAIL  want %s, got %s: %s\n      %s\n' "$want" "$got" "$line" "${reason%%$'\n'*}"
    elif [ "${1-}" = -v ]; then
        printf 'ok    %s\n' "$line"
    fi
done < "$CASES"

printf '\n%s cases, %s failed\n' "$total" "$failed"
[ "$failed" = 0 ]
