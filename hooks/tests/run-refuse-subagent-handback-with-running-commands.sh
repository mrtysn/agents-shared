#!/bin/bash
# DESC: Run the refuse-subagent-handback-with-running-commands SubagentStop hook against its cases
#
# Each case builds a transcript and a SubagentStop payload in a scratch folder, feeds the
# payload to the hook and compares the exit status (pass = 0, refuse = 2) and, for a refusal,
# the ids the message must name and must not name.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../refuse-subagent-handback-with-running-commands.py"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

total=0
failed=0

bg() { printf '{"type":"user","message":{"role":"user","content":[{"type":"tool_result","content":"Command running in background with ID: %s."}]},"toolUseResult":{"backgroundTaskId":"%s"}}\n' "$1" "$1"; }
mon() { printf '{"type":"user","message":{"role":"user","content":[{"type":"tool_result","content":"Monitor started (task %s, expires in 15m)."}]}}\n' "$1"; }
report() { printf '{"type":"assistant","message":{"role":"assistant","content":[{"type":"tool_use","id":"h1","name":"SubagentHandback","input":{}}]}}\n{"type":"user","message":{"role":"user","content":[{"type":"tool_result","tool_use_id":"h1","content":"Report delivered"}]}}\n'; }
plain() { printf '{"type":"user","message":{"role":"user","content":"hello"}}\n'; }
task() { printf '{"id":"%s","type":"%s","status":"%s","command":"cmd %s"}' "$1" "${2:-shell}" "${3:-running}" "$1"; }

# run NAME WANT_EXIT NAMES_RE NOT_NAMES_RE ACTIVE AGENT_TYPE TRANSCRIPT TASKS...
run() {
    local name=$1 want=$2 yes=$3 no=$4 active=$5 atype=$6 transcript=$7; shift 7
    local tasks; tasks=$(IFS=,; echo "$*")
    printf '%s' "$transcript" > "$TMP/t.jsonl"
    local payload; payload=$(jq -n --arg p "$TMP/t.jsonl" --arg a "$atype" --argjson act "$active" \
        --argjson tasks "[$tasks]" '{hook_event_name:"SubagentStop",agent_id:"ag1",agent_type:$a,
        agent_transcript_path:$p,stop_hook_active:$act,background_tasks:$tasks}')
    local got=0 err
    err=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    local bad=""
    [ "$got" = "$want" ] || bad="want exit $want, got $got"
    if [ -z "$bad" ] && [ -n "$yes" ] && ! tr '\n' ' ' <<<"$err" | grep -Eq "$yes"; then bad="message lacks $yes"; fi
    if [ -z "$bad" ] && [ -n "$no" ] && grep -Eq "$no" <<<"$err"; then bad="message names $no"; fi
    if [ -n "$bad" ]; then failed=$((failed + 1)); printf 'FAIL  %s: %s\n' "$name" "$bad"; fi
}

run "none running"                 0 "" "" false general-purpose "$(plain; bg aaa; report)"
run "own command running"          2 "aaa" "" false general-purpose "$(plain; bg aaa; report)" "$(task aaa)"
run "second hand-back passes"      0 "" "" true general-purpose "$(plain; bg aaa; report)" "$(task aaa)"
run "main session command unnamed" 2 "aaa" "main1" false general-purpose "$(bg aaa; report)" "$(task main1)" "$(task aaa)"
run "only main session commands"   0 "" "" false general-purpose "$(plain; report)" "$(task main1)" "$(task main2)"
run "other agent's command"        0 "" "" false general-purpose "$(bg aaa; report)" "$(task zzz)" "$(task ag2 subagent)"
run "own command already ended"    0 "" "" false general-purpose "$(bg aaa; report)" "$(task aaa shell completed)"
run "own monitor running"          2 "mmm" "" false general-purpose "$(mon mmm; report)" "$(task mmm monitor)"
run "fork skipped"                 0 "" "" false fork "$(bg aaa; report)" "$(task aaa)"
run "unreadable transcript passes" 0 "" "" false general-purpose "" "$(task aaa)"
run "two own commands both named"  2 "aaa.*bbb|bbb.*aaa" "" false general-purpose "$(bg aaa; bg bbb; report)" "$(task aaa)" "$(task bbb)"
run "waiting without a report"     0 "" "" false general-purpose "$(plain; bg aaa)" "$(task aaa)"
run "waiting after an old report"  0 "" "" false general-purpose "$(plain; report; plain; bg aaa)" "$(task aaa)"

# missing transcript file and garbage stdin
total=$((total + 2))
got=0; echo '{"agent_transcript_path":"/nonexistent","background_tasks":[{"id":"a","type":"shell","status":"running"}]}' | "$HOOK" >/dev/null 2>&1 || got=$?
[ "$got" = 0 ] || { failed=$((failed + 1)); echo "FAIL  missing transcript file: got $got"; }
got=0; echo 'not json' | "$HOOK" >/dev/null 2>&1 || got=$?
[ "$got" = 0 ] || { failed=$((failed + 1)); echo "FAIL  garbage stdin: got $got"; }

printf '\n%s cases, %s failed\n' "$total" "$failed"
[ "$failed" = "0" ]
