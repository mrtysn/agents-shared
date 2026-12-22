#!/bin/zsh
# DESC: Run refuse-unclickable-path-in-reply.py against built transcripts and check block or pass for each case
#
# Each case writes a small transcript (a typed prompt, then the assistant's rows) and feeds the hook a Stop
# payload pointing at it. -v prints every case, not just failures.
set -uo pipefail

HERE=${0:A:h}
HOOK=$HERE/../refuse-unclickable-path-in-reply.py
verbose=0
[[ ${1:-} == -v ]] && verbose=1

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fail=0
total=0

row() {  # type json-content
  jq -cn --arg t $1 --argjson c "$2" '{parentUuid: null, isSidechain: false, uuid: "u", timestamp: "2026-11-30T12:00:00.000Z",
    userType: "external", entrypoint: "cli", cwd: "/tmp/path-fixture", sessionId: "00000000-0000-4000-8000-000000000003",
    version: "2.1.299", type: $t} + (if $t == "user" then {origin: {kind: "human"}} else {} end)
    + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
say() { row assistant "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }

notify() {  # a background-task notification: a user row of another origin
  jq -cn --argjson c "$(jq -cn --arg x "<task-notification>done</task-notification>" '$x')" '{parentUuid: null, isSidechain: false, uuid: "n",
    timestamp: "2026-11-30T12:00:00.000Z", userType: "external", entrypoint: "cli", cwd: "/tmp/path-fixture",
    sessionId: "00000000-0000-4000-8000-000000000003", version: "2.1.299", type: "user", origin: {kind: "task-notification"},
    message: {role: "user", content: $c}}'
}
injected() {  # a mid-turn injection: a meta user row with no origin
  jq -cn '{parentUuid: null, isSidechain: false, isMeta: true, uuid: "m", timestamp: "2026-11-30T12:00:00.000Z",
    userType: "external", entrypoint: "cli", cwd: "/tmp/path-fixture", sessionId: "00000000-0000-4000-8000-000000000003",
    version: "2.1.299", type: "user", message: {role: "user", content: "<system-reminder>note</system-reminder>"}}'
}

meta() {  # a user row with no origin: a Stop hook's feedback, a scheduled prompt
  row user "$(jq -cn --arg x "$1" '$x')" | jq -c 'del(.origin) + {isMeta: true}'
}
handback() {  # a sub-agent's hand-back as the transcript queues it: no origin
  jq -cn --arg x "Another Claude session sent a message: $1" '{type: "queue-operation", operation: "enqueue",
    timestamp: "2026-11-30T12:00:00.000Z", sessionId: "00000000-0000-4000-8000-000000000003", content: $x}'
}
refusal() {  # reply-text: the feedback row the hook's own refusal of that reply leaves
  local t=$work/refusal.jsonl
  print -rl -- "$(prompt go)" "$(say "$1")" > $t
  meta "Stop hook feedback:"$'\n'"$(jq -cn --arg p $t '{transcript_path: $p, stop_hook_active: false}' | $HOOK | jq -r .reason)"
}

check() {  # name want active transcript-lines...
  local name=$1 want=$2 active=$3; shift 3
  local t=$work/$total.jsonl
  print -rl -- "$@" > $t
  local out got=pass
  out=$(jq -cn --arg p $t --argjson a $active '{session_id: "s", transcript_path: $p, stop_hook_active: $a, hook_event_name: "Stop"}' | $HOOK)
  [[ $(print -r -- "$out" | jq -r '.decision // empty' 2>/dev/null) == block ]] && got=block
  total=$(( total + 1 ))
  if [[ $got == $want ]]; then (( verbose )) && print "ok    $name"
  else fail=$(( fail + 1 )); print "FAIL  $name: want $want got $got"; fi
}

SCRATCH=/private/tmp/claude-501/-Users-someone-dev-project/00000000-0000-4000-8000-000000000003/scratchpad/bar-before.png
LONG=/Users/someone/dev/personal/some-project/with/a/very/deep/tree/of/folders/that/goes/on/and/on/and/on/report.html
SHORT=/Users/someone/dev/project/staging/compare/index.html
P='show me the screenshots'

check "path followed by prose is a sentence"    pass  false "$(prompt $P)" "$(say "$LONG records the same exception.")"
check "path with a note in parentheses"         pass  false "$(prompt $P)" "$(say "- $LONG (the newer ones are in a subfolder)")"
check "spaced file name is still a path"        block false "$(prompt $P)" "$(say "${LONG%/*}/My Final Report (v2).html")"
check "long path with its open -R line"         pass  false "$(prompt $P)" "$(say "Here:"$'\n\n'"$LONG"$'\n\n```\nopen -R \''"$LONG"$'\'\n```')"
check "scratch path on its own line"            block false "$(prompt $P)" "$(say "Here:"$'\n\n'"$SCRATCH")"
check "scratch path in backticks"               block false "$(prompt $P)" "$(say "Here:"$'\n\n'"\`$SCRATCH\`")"
check "scratch path as a list item"             block false "$(prompt $P)" "$(say "Files:"$'\n'"- $SCRATCH")"
check "scratch path in a table cell"            block false "$(prompt $P)" "$(say $'| file |\n|---|\n'"| $SCRATCH |")"
check "short /tmp path"                         block false "$(prompt $P)" "$(say "Saved to"$'\n\n'"/tmp/out/report.html")"
check "var folders path"                        block false "$(prompt $P)" "$(say $'\n/var/folders/ab/cd/T/x.log')"
check "long repo path"                          block false "$(prompt $P)" "$(say "Open"$'\n\n'"$LONG")"
check "short repo path"                         pass  false "$(prompt $P)" "$(say "Open"$'\n\n'"$SHORT")"
check "short home-relative path"                pass  false "$(prompt $P)" "$(say $'Open\n\n~/dev/project/staging/index.html')"
check "already continuing (stop_hook_active)"   pass  true  "$(prompt $P)" "$(say "Here:"$'\n\n'"$SCRATCH")"
check "path inside a fenced code block"         pass  false "$(prompt $P)" "$(say $'```\nopen -R \''"$SCRATCH"$'\'\n```')"
check "bare path inside a fenced code block"    pass  false "$(prompt $P)" "$(say $'```\n'"$SCRATCH"$'\n```')"
check "path inside a sentence"                  pass  false "$(prompt $P)" "$(say "The scratchpad lives at $SCRATCH and is cleared on reboot.")"
check "code reference"                          pass  false "$(prompt $P)" "$(say $'See `src/foo.ts:42`.')"
check "path given before the last prompt"       pass  false "$(prompt $P)" "$(say $'\n'"$SCRATCH")" "$(prompt 'thanks, next')" "$(say 'Done.')"
check "path given before a task notification"   pass  false "$(prompt $P)" "$(say $'\n'"$SCRATCH")" "$(notify)" "$(say 'Still running.')"
check "path given after a task notification"    block false "$(prompt $P)" "$(say 'Working.')" "$(notify)" "$(say $'\n'"$SCRATCH")"
check "path before two notifications, clean end" pass false "$(prompt $P)" "$(say $'\n'"$SCRATCH")" "$(notify)" "$(say 'One.')" "$(notify)" "$(say 'Two.')"
check "path before a mid-turn injection"        block false "$(prompt $P)" "$(say $'\n'"$SCRATCH")" "$(injected)" "$(say 'More.')"
OLD=$'Here:\n\n'$SCRATCH
FB=$(refusal $OLD)
BOTH=$(refusal $OLD$'\n\n'$LONG)
check "refused path, hand-back, clean reply"    pass  false "$(prompt $P)" "$(say $OLD)" "$FB" "$(handback done)" "$(say 'Recorded.')"
check "refused path, scheduled prompt, clean"   pass  false "$(prompt $P)" "$(say $OLD)" "$FB" "$(meta 'continue the run')" "$(say 'Recorded.')"
check "second path of one refusal, clean reply" pass  false "$(prompt $P)" "$(say $OLD$'\n\n'$LONG)" "$BOTH" "$(handback done)" "$(say 'Recorded.')"
check "new bad path after a refused one"        block false "$(prompt $P)" "$(say $OLD)" "$FB" "$(handback done)" "$(say $'\n'$LONG)"
check "parent of a refused path is a new path"  block false "$(prompt $P)" "$(say $OLD)" "$FB" "$(handback done)" "$(say $'\n'${SCRATCH:h})"
check "quoted refusal in a typed prompt"        block false "$(prompt "$(print -r -- $FB | jq -r .message.content)")" "$(say $OLD)"
BANG=$'Run `! tsh login`.'
BFB=$(refusal $BANG)
check "refused bang command, hand-back, clean"  pass  false "$(prompt $P)" "$(say $BANG)" "$BFB" "$(handback done)" "$(say 'Recorded.')"
check "new bang command after a refused one"    block false "$(prompt $P)" "$(say $BANG)" "$BFB" "$(handback done)" "$(say $'Run `! gcloud auth login`.')"
check "one-segment path is not a handoff"       pass  false "$(prompt $P)" "$(say $'\n/tmp')"
B='sign in to the cluster'
check "bang command inline"                     block false "$(prompt $B)" "$(say $'Run `! tsh login --proxy=x`, then tell me.')"
check "bang command with env var"               block false "$(prompt $B)" "$(say $'1. `! AGY_ADC_AUTH=true agy models`')"
check "bang command in a fence"                 block false "$(prompt $B)" "$(say $'```\n! gcloud auth login\n```')"
check "bang command, already continuing"        pass  true  "$(prompt $B)" "$(say $'Run `! tsh login`.')"
check "cd and command is fine"                  pass  false "$(prompt $B)" "$(say $'```\ncd /Users/someone && tsh login\n```')"
check "shebang and != are not bang commands"    pass  false "$(prompt $B)" "$(say $'```\n#!/bin/zsh\nif ! grep -q x f; then :; fi\n[[ $a != b ]]\n```')"
check "negation in an inline span"              pass  false "$(prompt $B)" "$(say $'It runs `if ! cmd; then` and `[[ ! -e x ]]`.')"
check "quoted output line with capital"         pass  false "$(prompt $B)" "$(say $'```\n! Needs authentication\n```')"
check "bang with no space"                      pass  false "$(prompt $B)" "$(say $'Use `!x` or `!=`.')"
check "missing transcript"                      pass  false

(( verbose || fail )) && print
print "$(( total - fail ))/$total passed"
(( fail == 0 ))
