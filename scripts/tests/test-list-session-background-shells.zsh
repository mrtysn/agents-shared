#!/bin/zsh
# DESC: Check that list-session-background-shells.sh finds a shell a forked session inherited, and only that one
set -uo pipefail

LISTER=${0:A:h:h}/list-session-background-shells.sh
work=$(mktemp -d)
pids=()
trap '(( ${#pids} )) && kill $pids; rm -rf -- "$work"' EXIT
export CLAUDE_CONFIG_DIR=$work/config
OLD=11111111-1111-4111-8111-111111111111
NEW=22222222-2222-4222-8222-222222222222
mkdir -p $CLAUDE_CONFIG_DIR/projects/-p $work/$OLD/tasks
passed=0 failed=0

check() {  # name want got
  if [[ $3 == ${~2} ]]; then (( ++passed )); else (( ++failed )); print -r -- "FAIL $1: want $2, got: $3"; fi
}
launch() { print -r -- "Command running in background with ID: $1. Output is being written to: $work/$OLD/tasks/$1.output. You will be notified"; }
# The lister also matches the session that runs this test (for /clear), so its other live shells are
# listed too: "lists nothing" means no line about a shell of this test.
ours() { print -r -- "$1" | grep -E "(^| )(${(j:|:)pids})  |inherited |started by session" || true; }
result() { jq -cn --arg x "$1" '{type: "user", message: {role: "user", content: [{type: "tool_result", tool_use_id: "t", content: $x}]}}'; }

for id in started mentioned; do
  sleep 300 > $work/$OLD/tasks/$id.output &
  pids+=($!)
done
{
  result "$(launch started)"
  result "a log that says: $(launch mentioned)"
  result "{\"content\":\"$(launch mentioned)\"}"
} > $CLAUDE_CONFIG_DIR/projects/-p/$NEW.jsonl

out=$($LISTER --session $NEW); code=$?
check "exit status" 0 $code
check "the inherited shell is listed" "*inherited ${pids[1]} *" "$out"
check "with the session that started it" "*started by session $OLD*" "$out"
check "one only read about is not" 0 "$(print -r -- "$out" | grep -c -- "${pids[2]} ")"
check "nor is a young one under --older-than" "" "$(ours "$($LISTER --session $NEW --older-than 5)")"
check "a session with no transcript" "" "$(ours "$($LISTER --session 33333333-3333-4333-8333-333333333333)")"

# A transcript that never launched a background shell: grep finds nothing, which must not end the script
QUIET=44444444-4444-4444-8444-444444444444
result "no launch here" > $CLAUDE_CONFIG_DIR/projects/-p/$QUIET.jsonl
out=$($LISTER --session $QUIET); code=$?
check "exit status with no launch in the transcript" 0 $code
check "and it lists nothing" "" "$(ours "$out")"

print "background shell listing: $passed passed, $failed failed"
(( failed == 0 ))
