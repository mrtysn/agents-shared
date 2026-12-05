#!/bin/zsh
# DESC: Run note-unrecorded-setting-fix.sh against built transcripts and check block or pass for each case
#
# Each case writes a small transcript (a typed prompt, then tool calls) and feeds the hook a Stop payload
# pointing at it, with its own session id and an empty state folder. -v prints every case.
set -uo pipefail

HERE=${0:A:h}
HOOK=$HERE/../note-unrecorded-setting-fix.sh
verbose=0
[[ ${1:-} == -v ]] && verbose=1

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export CLAUDE_CONFIG_DIR=$work/config
fail=0
total=0

row() {  # type json-content
  jq -cn --arg t $1 --argjson c "$2" '{parentUuid: null, isSidechain: false, uuid: "u", timestamp: "2026-12-05T05:00:00.000Z",
    userType: "external", entrypoint: "cli", cwd: "/tmp/fix-fixture", sessionId: "00000000-0000-4000-8000-000000000004",
    version: "2.1.292", type: $t} + (if $t == "user" then {origin: {kind: "human"}} else {} end)
    + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
bash() { row assistant "$(jq -cn --arg c "$1" '[{type: "tool_use", id: "t", name: "Bash", input: {command: $c}}]')"; }
edit() { row assistant "$(jq -cn --arg f "$1" '[{type: "tool_use", id: "t", name: "Edit", input: {file_path: $f, old_string: "a", new_string: "b"}}]')"; }

run() {  # session active transcript -> block or pass
  local out
  out=$(jq -cn --arg s $1 --arg p $3 --argjson a $2 '{session_id: $s, transcript_path: $p, stop_hook_active: $a, hook_event_name: "Stop"}' | $HOOK)
  [[ $(print -r -- "$out" | jq -r '.decision // empty' 2>/dev/null) == block ]] && print block || print pass
}
check() {  # name want active transcript-lines...
  local name=$1 want=$2 active=$3; shift 3
  local t=$work/$total.jsonl got
  print -rl -- "$@" > $t
  got=$(run case$total $active $t)
  total=$(( total + 1 ))
  if [[ $got == $want ]]; then (( verbose )) && print "ok    $name"
  else fail=$(( fail + 1 )); print "FAIL  $name: want $want got $got"; fi
}

check "defaults write, no note"            block false "$(prompt 'make tabs open at the end')" "$(bash 'defaults write com.googlecode.iterm2 AddNewTabAtEndOfTabs -bool true')"
check "currentHost write after cd"         block false "$(prompt 'hide the icon')" "$(bash 'cd x && defaults -currentHost write com.apple.controlcenter ScreenMirroring -int 2')"
check "a click in an app"                  block false "$(prompt 'tick it')" "$(bash 'agent-ui-clicker click --app Finder --title General')"
check "a settings pane opened"             block false "$(prompt 'open it')" "$(bash 'open-app-for-user "x-apple.systempreferences:com.apple.ControlCenter-Settings.extension"')"
check "PlistBuddy set"                     block false "$(prompt 'set it')" "$(bash '/usr/libexec/PlistBuddy -c "Set :Key 1" f.plist')"
check "write, then the note edited"        pass  false "$(prompt 'fix it')" "$(bash 'defaults write a b -int 1')" "$(edit '/repo/dev-env/fixes/iterm.md')"
check "write, then the check run"          pass  false "$(prompt 'fix it')" "$(bash 'defaults write a b -int 1')" "$(bash 'cd /repo/dev-env && ./fixes/check-fixes.py')"
check "read only"                          pass  false "$(prompt 'what is it set to')" "$(bash 'defaults read com.googlecode.iterm2 AddNewTabAtEndOfTabs')"
check "the word in a grep"                 pass  false "$(prompt 'find it')" "$(bash 'grep -n "defaults write" import.sh')"
check "change in an earlier turn"          pass  false "$(prompt 'fix it')" "$(bash 'defaults write a b -int 1')" "$(prompt 'thanks, now list the files')" "$(bash 'ls')"
check "already continuing from a hook"     pass  true  "$(prompt 'fix it')" "$(bash 'defaults write a b -int 1')"

# Once per session: the same transcript and session id a second time passes.
t=$work/once.jsonl
print -rl -- "$(prompt 'fix it')" "$(bash 'defaults write a b -int 1')" > $t
first=$(run once false $t) second=$(run once false $t)
total=$(( total + 1 ))
if [[ $first == block && $second == pass ]]; then (( verbose )) && print "ok    asked once per session"
else fail=$(( fail + 1 )); print "FAIL  asked once per session: got $first then $second"; fi

print "$total cases, $fail failed"
(( fail == 0 ))
