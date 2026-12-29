#!/bin/zsh
# DESC: Run refuse-question-while-run-has-work.sh and session-pending-work.sh against built project folders and transcripts
#
# Each case builds a project folder (with or without .private/run-active) and a small transcript, feeds the
# hook an AskUserQuestion payload that names them, and compares the exit code (0 passed, 2 refused). The hook's
# own checker is used, with the live-shell lister replaced by a stub, so nothing of this machine's sessions counts.
# -v prints every case, not just failures.
set -uo pipefail

HERE=${0:A:h}
HOOK=$HERE/../refuse-question-while-run-has-work.sh
CHECK=$HERE/../../scripts/session-pending-work.sh
verbose=0
[[ ${1:-} == -v ]] && verbose=1

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fail=0
total=0

print -r -- $'#!/bin/zsh\nexit 0' > $work/no-shell && chmod +x $work/no-shell
print -r -- $'#!/bin/zsh\nprint "4242  01:00  sleep 600"' > $work/live-shell && chmod +x $work/live-shell
export SESSION_SHELLS_LISTER=$work/no-shell
export RUN_MARKERS_DIR=$work/run-markers
mkdir -p $RUN_MARKERS_DIR

row() {  # type json-content
  jq -cn --arg t $1 --argjson c "$2" '{parentUuid: null, isSidechain: false, uuid: "u",
    timestamp: "2026-12-05T05:00:00.000Z", userType: "external", entrypoint: "cli", cwd: "/tmp/run-fixture",
    sessionId: "00000000-0000-4000-8000-000000000009", version: "2.1.299", type: $t}
    + (if $t == "user" then {origin: {kind: "human"}} else {} end) + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
call() { row assistant "$(jq -cn --arg i $1 --arg n $2 --argjson in "$3" '[{type: "tool_use", id: $i, name: $n, input: $in}]')"; }
result() { row user "$(jq -cn --arg i $1 --arg x "$2" '[{type: "tool_result", tool_use_id: $i, content: $x}]')"; }
spawn() { print -r -- "$(call toolu_a$1 Agent '{"description":"do a thing","prompt":"do it","model":"sonnet"}')"$'\n'"$(result toolu_a$1 "Async agent launched successfully. (internal metadata)
agentId: a$1 (internal ID)")"; }
refused_spawn() { print -r -- "$(call toolu_a$1 Agent '{"description":"do a thing","prompt":"do it"}')"$'\n'"$(result toolu_a$1 'PreToolUse:Agent hook error: [require-subagent-sizing.sh]: BLOCKED: name a model')"; }
agent_notify() { row user "$(jq -cn --arg x "<task-notification>\n<task-id>a$1</task-id>\n<tool-use-id>toolu_a$1</tool-use-id>\n<status>completed</status>\n</task-notification>" '$x')"; }
cron() { call toolu_c$1 CronCreate '{"cron":"*/25 * * * *","prompt":"heartbeat","recurring":true}'; }
wakeup() { call toolu_w$1 ScheduleWakeup '{"delaySeconds":600,"prompt":"x","reason":"y"}'; }
wf_launch() { print -r -- "$(call toolu_f$1 Workflow '{"name":"x"}')"$'\n'"$(result toolu_f$1 "Workflow started. Task ID: wf$1")"; }
wf_notify() { row user "$(jq -cn --arg x "<task-notification>\n<task-id>wf$1</task-id>\n<status>completed</status>\n</task-notification>" '$x')"; }

# A project folder: marker kind is none | bare | mine | other, or sess | sessother: no .private/run-active, but a
# per-session marker in the run-markers folder (sess-1's own, or sess-2's) naming a run folder in the project.
project() {  # kind
  local d=$work/proj$total
  mkdir -p $d/.private/decisions $d/src/deeper
  rm -f -- $RUN_MARKERS_DIR/sess-1 $RUN_MARKERS_DIR/sess-2
  case $1 in
    bare) : > $d/.private/run-active ;;
    mine) print "session=sess-1" > $d/.private/run-active ;;
    closed) print "session=sess-1\n2026-12-05\nclosed=2026-12-05T10:00:00+00:00" > $d/.private/run-active ;;
    other) print "session=sess-2" > $d/.private/run-active ;;
    sessnorun) print "project=demo" > $RUN_MARKERS_DIR/sess-1 ;;
    sessempty) : > $RUN_MARKERS_DIR/sess-1 ;;
    sesscrlf) mkdir -p $d/runs/r1/decisions; print "project=demo\r\nrun=$d/runs/r1\r" > $RUN_MARKERS_DIR/sess-1 ;;
    sess|sessother)
      mkdir -p $d/runs/r1/decisions
      local mk=sess-1; [[ $1 == sessother ]] && mk=sess-2
      print "project=demo\nrun=$d/runs/r1" > $RUN_MARKERS_DIR/$mk ;;
  esac
  print -r -- $d
}

# check NAME WANT MARKER-KIND SUBFOLDER TRANSCRIPT-LINES...  (the session is sess-1)
check() {
  local name=$1 want=$2 kind=$3 sub=$4; shift 4
  local d=$(project $kind) t=$work/$total.jsonl got=0 err
  print -rl -- "$@" > $t
  err=$(jq -cn --arg p $t --arg c $d/$sub '{session_id: "sess-1", transcript_path: $p, cwd: $c, hook_event_name: "PreToolUse",
    tool_name: "AskUserQuestion", tool_input: {questions: [{question: "Next?", header: "Next", options: []}]}}' | $HOOK 2>&1 >/dev/null) || got=$?
  total=$(( total + 1 ))
  if [[ $got == $want ]]; then
    (( verbose )) && print "ok    $name"
    if [[ $want == 2 && $kind == sess* ]] && ! print -r -- $err | grep -qF -- "($d/runs/r1/decisions/pending.json," ; then
      fail=$(( fail + 1 )); print "FAIL  $name: refusal does not name the run folder's pending form"
    fi
    if [[ $want == 2 ]] && ! print -r -- $err | grep -q 'decisions/pending.json' ; then
      fail=$(( fail + 1 )); print "FAIL  $name: refusal does not name the pending form"
    fi
    if [[ $want == 2 ]] && ! print -r -- $err | grep -q 'delete .*\(run-active\|run-markers\)' ; then
      fail=$(( fail + 1 )); print "FAIL  $name: refusal does not say how to end a stale marker"
    fi
  else
    fail=$(( fail + 1 )); print "FAIL  $name: want exit $want, got $got ($err)"
  fi
}

P=$(prompt 'run the units')

# The three required cases.
check "marker and an agent pending: refused"        2 mine src "$P" "$(spawn 1)"
check "no marker, agent pending: passed"            0 none src "$P" "$(spawn 1)"
check "marker, no pending work: passed"             0 mine src "$P" "$(spawn 1)" "$(agent_notify 1)"

# Pending work in its other kinds.
SESSION_SHELLS_LISTER=$work/live-shell check "marker and a live background shell: refused" 2 mine src "$P"
SESSION_SHELLS_LISTER=$work/live-shell check "no marker and a live shell: passed"          0 none src "$P"
check "marker and an unreported workflow: refused"  2 mine src "$P" "$(wf_launch 1)"
check "marker and a reported workflow: passed"      0 mine src "$P" "$(wf_launch 1)" "$(wf_notify 1)"
check "marker, one of two agents reported: refused" 2 mine src "$P" "$(spawn 1)" "$(spawn 2)" "$(agent_notify 1)"
check "marker, a spawn a hook refused: passed"      0 mine src "$P" "$(refused_spawn 1)"

# The heartbeat is armed for the whole run and is not pending work.
check "marker, only the heartbeat cron armed: passed" 0 mine src "$P" "$(cron 1)"
check "marker, only a wakeup armed: passed"           0 mine src "$P" "$(wakeup 1)"

# The marker alone is not enough, and where it is found.
check "stale marker (nothing running): passed"       0 bare src "$P"
check "marker without a session, agent pending: refused" 2 bare src "$P" "$(spawn 1)"
check "marker of another session, agent pending: passed" 0 other src "$P" "$(spawn 1)"
check "marker found from a subfolder: refused"       2 mine src/deeper "$P" "$(spawn 1)"

# A per-session marker (~/.claude/run-markers/<session-id>) is found from any folder and read by no other session.
check "session marker, agent pending: refused"                       2 sess src "$P" "$(spawn 1)"
check "session marker, agent pending, run from an unrelated folder: refused" 2 sess .. "$P" "$(spawn 1)"
check "session marker with CRLF lines, agent pending: refused"      2 sesscrlf .. "$P" "$(spawn 1)"
check "session marker with no run=, agent pending: passed (malformed)" 0 sessnorun .. "$P" "$(spawn 1)"
check "empty session marker, agent pending: passed (malformed)"      0 sessempty .. "$P" "$(spawn 1)"
check "session marker, no pending work: passed"                      0 sess .. "$P"
check "session marker, only the heartbeat armed: passed"             0 sess .. "$P" "$(cron 1)"
check "another session's marker, agent pending: passed"              0 sessother .. "$P" "$(spawn 1)"
rm -f $RUN_MARKERS_DIR/*
# run-active behaves as before when run-markers holds files of other sessions.
print "project=x\nrun=/nowhere" > $RUN_MARKERS_DIR/sess-9
check "run-active and another session's marker: refused as before"  2 mine src "$P" "$(spawn 1)"
check "no marker of any kind, agent pending: passed"                 0 none .. "$P" "$(spawn 1)"
rm -f $RUN_MARKERS_DIR/*

# A closed run keeps its marker, so an agent started after the close is still covered.
check "closed marker, agent pending: refused"        2 closed src "$P" "$(spawn 1)"
check "closed marker, no pending work: passed"       0 closed src "$P"
check "closed marker, an unreported workflow: refused" 2 closed src "$P" "$(wf_launch 1)"
# The run's own open form is a live shell: after the close it must not refuse every question.
SESSION_SHELLS_LISTER=$work/live-shell check "closed marker, only a live shell: passed" 0 closed src "$P"
SESSION_SHELLS_LISTER=$work/live-shell check "closed marker, a shell and an agent: refused" 2 closed src "$P" "$(spawn 1)"

# The refusal opens the form as SKILL.md says, never only once the other work is over.
d=$(project mine); t=$work/words.jsonl; print -rl -- "$P" "$(spawn 1)" > $t
total=$(( total + 1 ))
err=$(jq -cn --arg p $t --arg c $d '{session_id: "sess-1", transcript_path: $p, cwd: $c, tool_name: "AskUserQuestion"}' | $HOOK 2>&1 >/dev/null)
if [[ $err == *"as soon as its questions are ready"* && $err != *"no work is left"* ]]; then
  (( verbose )) && print "ok    the refusal says when the form opens"
else
  fail=$(( fail + 1 )); print "FAIL  the refusal says when the form opens (got '$err')"
fi
d=$(project closed); t=$work/closed.jsonl; print -rl -- "$P" "$(spawn 1)" > $t
total=$(( total + 1 ))
err=$(jq -cn --arg p $t --arg c $d '{session_id: "sess-1", transcript_path: $p, cwd: $c, tool_name: "AskUserQuestion"}' | $HOOK 2>&1 >/dev/null)
if [[ $err == *"only leftover work is pending"*"will never continue: delete "*"${d:t}/.private/run-active."* ]]; then
  (( verbose )) && print "ok    closed marker: the refusal says what to do with leftover work"
else
  fail=$(( fail + 1 )); print "FAIL  closed marker: the refusal says what to do with leftover work (got '$err')"
fi

# Fails open.
check "empty transcript, marker: passed"             0 mine src

# A tool other than AskUserQuestion is not this hook's business.
d=$(project mine); t=$work/other.jsonl; print -rl -- "$P" "$(spawn 1)" > $t
total=$(( total + 1 ))
got=0; jq -cn --arg p $t --arg c $d '{session_id: "sess-1", transcript_path: $p, cwd: $c, tool_name: "Bash", tool_input: {command: "ls"}}' | $HOOK >/dev/null 2>&1 || got=$?
if [[ $got == 0 ]]; then (( verbose )) && print "ok    other tool: passed"; else fail=$(( fail + 1 )); print "FAIL  other tool: want exit 0, got $got"; fi

# The checker on its own: names what is pending, prints nothing when nothing is.
total=$(( total + 1 ))
t=$work/checker.jsonl; print -rl -- "$P" "$(spawn 7)" > $t
out=$($CHECK --session sess-1 --transcript $t)
if [[ $out == *"agent a7 has not reported"* ]]; then (( verbose )) && print "ok    checker names the agent"; else fail=$(( fail + 1 )); print "FAIL  checker names the agent: got '$out'"; fi
total=$(( total + 1 ))
print -rl -- "$P" "$(spawn 7)" "$(agent_notify 7)" > $t
out=$($CHECK --session sess-1 --transcript $t)
if [[ -z $out ]]; then (( verbose )) && print "ok    checker silent when nothing pending"; else fail=$(( fail + 1 )); print "FAIL  checker silent when nothing pending: got '$out'"; fi

(( verbose || fail )) && print
print "$(( total - fail ))/$total passed"
(( fail == 0 ))
