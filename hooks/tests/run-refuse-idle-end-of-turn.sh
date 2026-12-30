#!/bin/zsh
# DESC: Run refuse-idle-end-of-turn.sh against built transcripts and real transcript tails, checking block or pass
#
# Built cases write a small transcript (a typed prompt, then the assistant's rows) and feed the hook a Stop
# payload pointing at it. Real cases cut a recorded transcript at the line where a bad turn ended; they are
# listed in fixtures/idle-end-of-turn-real.tsv (session id, last line, want, name) and skipped when that
# transcript is not on this machine. -v prints every case, not just failures.
#
# At most JOBS hook runs go at once. A case starts in the background and leaves its verdict in a file named after its
# number; the verdicts are read in order at the end, and a case that left none counts as failed.
set -uo pipefail

HERE=${0:A:h}
HOOK=$HERE/../refuse-idle-end-of-turn.sh
REAL=$HERE/fixtures/idle-end-of-turn-real.tsv
verbose=0
[[ ${1:-} == -v ]] && verbose=1

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fail=0
total=0
skipped=0
JOBS=6
typeset -a judged
# One line in the pipe per free slot: a run takes one (waiting when none is free) and gives it back.
mkdir $work/verdicts && mkfifo $work/slots && exec {slots}<>$work/slots || exit 1
repeat $JOBS print -u $slots free
slot_take() { local x; read -r -u $slots x; }
slot_give() { print -u $slots free; }

# No away stretch unless a case says so.
print -r -- $'#!/bin/zsh\nprint \'{"open": false}\'' > $work/away-closed; chmod +x $work/away-closed
print -r -- $'#!/bin/zsh\nprint \'{"open": true}\'' > $work/away-open; chmod +x $work/away-open
export AWAY_OBLIGATION=$work/away-closed
# No live background shell unless a case says so: the real lister matches by session id, so a shell of the machine's own
# sessions (a session id that contains "s") would turn every idle case into a pass.
print -r -- $'#!/bin/zsh\nexit 0' > $work/no-shell && chmod +x $work/no-shell
export SESSION_SHELLS_LISTER=$work/no-shell
# No session facts and no write to the real log, unless a case says so (the close-check cases below).
print -r -- $'#!/bin/zsh\nprint "{}"' > $work/no-facts && chmod +x $work/no-facts
export SESSION_FACTS=$work/no-facts CLOSE_CHECK_LOG=$work/close-check.jsonl

row() {  # type json-content [origin-kind]
  jq -cn --arg t $1 --argjson c "$2" --arg o "${3:-human}" '{parentUuid: null, isSidechain: false, uuid: "u",
    timestamp: "2026-10-28T05:00:00.000Z", userType: "external", entrypoint: "cli", cwd: "/tmp/idle-fixture",
    sessionId: "00000000-0000-4000-8000-000000000003", version: "2.1.299", type: $t}
    + (if $t == "user" then {origin: {kind: $o}} else {} end) + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
say() { row assistant "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
call() {  # id tool input-json
  row assistant "$(jq -cn --arg i $1 --arg n $2 --argjson in "$3" '[{type: "tool_use", id: $i, name: $n, input: $in}]')"
}
result() {  # id text
  row user "$(jq -cn --arg i $1 --arg x "$2" '[{type: "tool_result", tool_use_id: $i, content: $x}]')"
}
ask() { call toolu_q AskUserQuestion '{"questions":[{"question":"Next?","header":"Next","options":[{"label":"Build it"},{"label":"Stop here"}],"multiSelect":true}]}'; }
answered() { result toolu_q "Your questions have been answered: \"Next?\"=\"${1:-Build it}\""; }
bash_call() { call toolu_b$1 Bash "{\"command\":\"echo $1\"${2:+,\"run_in_background\":true}}"; }
spawn() { print -r -- "$(call toolu_a$1 Agent '{"description":"do a thing","prompt":"do it","model":"sonnet"}')"$'\n'"$(result toolu_a$1 "Async agent launched successfully. (internal metadata)
agentId: a$1 (internal ID)")"; }
refused_spawn() { print -r -- "$(call toolu_a$1 Agent '{"description":"do a thing","prompt":"do it"}')"$'\n'"$(result toolu_a$1 'PreToolUse:Agent hook error: [require-subagent-sizing.sh]: BLOCKED: name a model')"; }
agent_notify() { row user "$(jq -cn --arg x "<task-notification>\n<task-id>a$1</task-id>\n<tool-use-id>toolu_a$1</tool-use-id>\n<status>completed</status>\n<result>This agent's report was delivered to you as a message</result>\n</task-notification>" '$x')" task-notification; }
handback() { jq -cn --arg x "<agent-message from=\"a$1\">\n[Subagent hand-back] done" '{type: "queue-operation", operation: "enqueue",
    timestamp: "2026-10-28T05:01:00.000Z", sessionId: "00000000-0000-4000-8000-000000000003", content: $x}'; }
queued() { jq -cn --arg x "$1" '{type: "queue-operation", operation: "enqueue",
    timestamp: "2026-10-28T05:01:00.000Z", sessionId: "00000000-0000-4000-8000-000000000003", content: $x}'; }
# Claude Code writes a queued slash command as an enqueue with no content, and its run at the turn's end as a dequeue.
bare_queued() { jq -cn '{type: "queue-operation", operation: "enqueue",
    timestamp: "2026-10-28T04:59:00.000Z", sessionId: "00000000-0000-4000-8000-000000000003"}'; }
dequeued() { jq -cn '{type: "queue-operation", operation: "dequeue",
    timestamp: "2026-10-28T04:59:30.000Z", sessionId: "00000000-0000-4000-8000-000000000003"}'; }
resume() { print -r -- "$(call toolu_s$1 SendMessage "{\"to\":\"a$1\",\"message\":\"critique this\"}")"$'\n'"$(result toolu_s$1 "{\"success\":true,\"message\":\"Resuming agent a$1\",\"resumedAgentId\":\"a$1\"}")"; }
notify() { row user "$(jq -cn --arg x "<task-notification>\n<task-id>t$1</task-id>\n<tool-use-id>toolu_b$1</tool-use-id>\n<status>completed</status>\n</task-notification>" '$x')" task-notification; }

check() {  # name want active transcript-lines...
  local name=$1 want=$2 active=$3; shift 3
  local t=$work/$total.jsonl
  print -rl -- "$@" > $t
  run_case "$name" $want $active $t
}

check_last() {  # name want last-assistant-message transcript-lines...: the transcript lags, the payload has the reply
  local name=$1 want=$2 last=$3; shift 3
  local t=$work/$total.jsonl
  print -rl -- "$@" > $t
  run_case "$name" $want false $t "$last"
}

run_case() {  # name want active transcript [last-assistant-message]
  local n=$total
  total=$(( total + 1 ))
  judged+=($n)
  slot_take
  { judge_case $n "$@"; slot_give; } &
}

judge_case() {  # number name want active transcript [last-assistant-message]
  local n=$1 name=$2 want=$3 active=$4 t=$5 last=${6:-} out got=pass
  out=$(jq -cn --arg p $t --argjson a $active --arg l "$last" '{session_id: "s", transcript_path: $p, stop_hook_active: $a,
    hook_event_name: "Stop"} + (if $l != "" then {last_assistant_message: $l} else {} end)' | $HOOK)
  [[ $(print -r -- "$out" | jq -r '.decision // empty' 2>/dev/null) == block ]] && got=block
  if [[ $got == $want ]]; then print -r -- "ok    $name"
  else print -r -- "FAIL  $name: want $want got $got"; fi > $work/verdicts/$n
}

REPORT=$'The camera fretboard is built, committed and pushed (ec98b6d).\n\n**Your steps**\n- Open Music Playground and go to Guitar → Practice.\n- Earlier steps, still open: loopback latency, a real .nam capture.'
SOURCES=$'I found four public sets with real guitar footage and known string and fret.\n\nSources:\n- [Guitar-TECHS](https://guitar-techs.github.io)\n- [GuitarSet](https://archives.ismir.net/ismir2018/paper/000188.pdf)'
CHOICE=$'Nothing is being set up yet. What I\'d set up, if you want it, is a way to measure accuracy. The choice that shapes it is where the answer key comes from.'
ANNOUNCE=$'Both renders pass. I\'ll render a tall-phone aspect too.'
GOAHEAD=$'The skill is drafted. Say go ahead and I\'ll edit its SKILL.md.'
STEPS=$'To do that I need from Ecem: her CV and the signed form.'
DONE=$'Committed and pushed (ab12cd3).\n\nNothing left: the fix is in and the tests pass.'
DONE_OFFER=$'Committed.\n\nWant me to also add a test?\nNothing left otherwise.'
ASSET_STEPS=$'The banner is made: /Users/x/brand/x-banner-black.png.\n\nWhat\'s left is all yours:\n- **Upload the banner** to X.\n- **Bios:** paste the GitHub and YouTube text.\n- **hire@:** check in ImprovMX that it forwards to your inbox.'
ASSET_STEPS_OFFER=$ASSET_STEPS$'\n\nIf you want the site to match the banner, I can change its dark background to pure black.'
ASSET_DONE=$'The banner is made: /Users/x/brand/x-banner-black.png.\n\nNothing left: the black banner you asked for is made.'

check "user step due later, named on the Nothing left line" pass false "$(prompt 'record the welcome email')" "$(bash_call 1)" "$(say $'Recorded (commit ab12cd3).\n\nNothing left: the email is recorded. Yours by 2026-11-19: the background check, recorded in log.html.')"
check "report of user steps, nothing asked"          block false "$(prompt 'build T14')" "$(bash_call 1)" "$(say $REPORT)"
check "research answer, no tool call: ends with the answer" pass false "$(prompt 'find videos with guitars with known ground truths?')" "$(say $SOURCES)"
check "research answer after a search, nothing asked" block false "$(prompt 'find videos with guitars with known ground truths?')" "$(bash_call 1)" "$(say $SOURCES)"
check "one-word reply the user asked for, no tool"   pass  false "$(prompt 'reply with the single word ok, nothing else, use no tools')" "$(say 'ok')"
check "choice posed in prose"                        block false "$(prompt 'what are we setting up? why have you stopped?')" "$(say $CHOICE)"
check "announced next step, then ended"              block false "$(prompt 'render it')" "$(bash_call 1)" "$(say $ANNOUNCE)"
check "permission asked in prose for settled work"   block false "$(prompt 'improve the skill')" "$(say $GOAHEAD)"
check "user-steps list, no tool call"                pass  false "$(prompt 'apply for her')" "$(say $STEPS)"
check "user-steps list after work"                   block false "$(prompt 'apply for her')" "$(bash_call 1)" "$(say $STEPS)"
HAND_STEPS=$'The old driver is out of the way; the rest needs your hands.\n\nYour steps:\n1. Open System Settings, then Keyboard.\n2. Click Modifier Keys and set Caps Lock to Escape.\n3. Restart the Mac.\n\nReply when done or stuck.'
handed() {  # name want text
  check_last "$1" $2 "$3" "$(prompt 'read the unread pages and save them')" "$(bash_call 1)"
}
handed "ordered run handed back, agents cannot start it" block $'The tools are ready.\n\nYour steps:\n1. Click Start. Only you can do this, because agents can\'t start the queue.\n2. Leave it open.'
handed "...with the reason above the list"               block $'It waits on your click, because agents cannot start the queue.\n\nYour steps:\n1. Click Start.'
handed "a deploy agents may not run"                     block $'The build is green.\n\n**Your steps:**\n1. Run the deploy; agents may not run it.'
handed "a step that needs the user\'s password"          pass  $'Installed.\n\nYour steps:\n1. Type your password in the prompt; agents cannot enter it.'
handed "a login only they have"                          pass  $'Installed.\n\nYour steps:\n1. Log in to the console, which an agent cannot do.'
handed "handed back, but said that nothing runs"         pass  $'Nothing runs until you do step 1: agents cannot start the queue.\n\nYour steps:\n1. Click Start.'
handed "the limit only quoted"                           pass  $'The page says "agents cannot start this".\n\nYour steps:\n1. Restart the Mac.'
check "numbered steps for the user under Your steps, after work" pass false "$(prompt 'walk me through removing it')" "$(bash_call 1)" "$(say $HAND_STEPS)"
check "numbered steps under a bold Your steps heading"   pass  false "$(prompt 'walk me through removing it')" "$(bash_call 1)" "$(say $'Removed what I could.\n\n**Your steps:**\n\n1. Restart the Mac.\n2. Enter your password at the prompt.')"
check "numbered steps for the user, then a prose offer"  block false "$(prompt 'walk me through removing it')" "$(bash_call 1)" "$(say "$HAND_STEPS"$'\n\nLet me know when you are done.')"
DENIED='Permission for this action was denied by the Claude Code auto mode classifier. Reason: [Destructive or Unwanted Actions]. If you have other tasks that do not depend on this action, continue working on those.'
check "one auto-mode denial handed to the user under Your steps" pass  false "$(prompt 'restart iterm')" "$(bash_call 1)" "$(result toolu_b1 $DENIED)" "$(say $'The restart was denied.\n\nYour steps:\n1. Quit iTerm.\n2. Reopen it.')"
check "numbered list after work, no Your steps line"     block false "$(prompt 'fix the build')" "$(bash_call 1)" "$(say $'Fixed three things:\n1. The linker flag.\n2. The stale cache.\n3. The test path.')"
EITHER_Q=$'now that the footer text has no left and right side\ndo we keep this text left aligned or swap to right aligned'
VERDICT=$'Keep it left-aligned: rule 13 puts the footer on the content\'s left edge.\n\nStill open: pushing 323abd1 after you look at it.'
check "either/or question answered in text after a read" pass false "$(prompt $EITHER_Q)" "$(bash_call 1)" "$(say $VERDICT)"
check "either/or question answered with a short verdict"  pass false "$(prompt 'should we use pnpm or npm?')" "$(bash_call 1)" "$(say 'pnpm.')"
check "either/or question answered, then a prose offer"   block false "$(prompt $EITHER_Q)" "$(bash_call 1)" "$(say "$VERDICT"$'\n\nIf you want, I can right-align it instead.')"
check "either/or followed by an order, report after work" block false "$(prompt 'should we bump X or not, then deploy')" "$(bash_call 1)" "$(say $VERDICT)"
check "slash-command answer, no tool call"           pass  false "$(prompt $'<command-message>be-literal</command-message>\n<command-name>/be-literal</command-name>\n<command-args>why had you stopped?</command-args>')" "$(say 'I stopped because the answer was the whole task as I read it.')"
check "ends asking the user to type a slash command" pass  false "$(prompt 'go')" "$(bash_call 1)" "$(say $'The skills are on for this repo.\n\nType `/reload-plugins`, and I will load them once its output is here.')"
check "ends asking to type a slash command, full stop"  pass  false "$(prompt 'go')" "$(bash_call 1)" "$(say $'The skills are on for this repo.\n\nType /reload-plugins.')"
check "ends offering to run a script by absolute path"  block false "$(prompt 'go')" "$(bash_call 1)" "$(say $'Built.\n\nWant me to run /Users/x/dev/make-brand-kit.zsh now?')"
check "ended on an answered question"                pass  false "$(prompt 'what next?')" "$(say 'Two items remain.')" "$(ask)" "$(answered 'Stop here')" "$(say 'Stopping here.')"
check "worked after the answer, then reported"       block false "$(prompt 'what next?')" "$(ask)" "$(answered)" "$(bash_call 1)" "$(say 'Built and committed.')"
check "answered, then a prose offer"                 block false "$(prompt 'what next?')" "$(ask)" "$(answered 'Stop here')" "$(say 'Stopping. Want me to clean up the branch?')"
check "answered, then a line that only waits on the user" pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Leave it until you say go')" "$(say $'Nothing left: the takeover waits for your go.')"
check "answered, then waiting on the user's word"     pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Leave it until you say go')" "$(say 'Nothing left: the switch is on your word.')"
check "answered, then a different item left to them"  block false "$(prompt 'what next?')" "$(ask)" "$(answered 'Stop here')" "$(say 'Stopping. The cleanup is your call.')"
check "waits for your go, no question answered"       block false "$(prompt 'what next?')" "$(bash_call 1)" "$(say 'The takeover waits for your go.')"
REJECTED="The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, the new_string was NOT written to the file). STOP what you are doing and wait for the user to tell you how to proceed."
INTERRUPT='[Request interrupted by user for tool use]'
check "question rejected, interrupt marker, then text" pass  false "$(prompt 'fix it')" "$(ask)" "$(result toolu_q $REJECTED)" "$(prompt $INTERRUPT)" "$(say 'Understood.')"
check "question rejected, user complains, text"        pass  false "$(prompt 'fix it')" "$(ask)" "$(result toolu_q $REJECTED)" "$(prompt $INTERRUPT)" "$(prompt 'stay on topic')" "$(say 'Here is the answer.')"
check "question rejected, prose offer still blocks"    block false "$(prompt 'fix it')" "$(ask)" "$(result toolu_q $REJECTED)" "$(prompt 'why?')" "$(say 'Because of X. Want me to fix it?')"
check "question rejected, one line of what is unfinished" pass false "$(prompt 'fix it')" "$(ask)" "$(result toolu_q $REJECTED)" "$(prompt 'why?')" "$(say 'Unfinished: the comparison link is not opened for you yet.')"
check "Nothing left line that names something undone" block false "$(prompt 'open the link')" "$(bash_call 1)" "$(say $'Nothing left to build. Only the opening of the browser is undone.\n\nNothing left: deployed; the browser open was blocked.')"
check "Nothing left line with nothing undone"        pass  false "$(prompt 'open the link')" "$(bash_call 1)" "$(say 'Nothing left: the page is deployed and open in your browser.')"
# A hook still running near its timeout leaves a record, since a killed hook looks like a pass.
print -r -- $'import time\ntime.sleep(3)' > $work/slow-reader.py
print -r -- "$(prompt 'what next?')" > $work/slow.jsonl
slot_take
jq -cn --arg p $work/slow.jsonl '{session_id: "slow", transcript_path: $p}' \
  | TRANSCRIPT_READER=$work/slow-reader.py HOOK_DEADLINE_S=1 HOOK_STATE_DIR=$work/state NOTIFY_CMD=/usr/bin/true $HOOK >/dev/null
slot_give
total=$(( total + 1 ))
if [[ $(jq -r '.hook' $work/state/hook-overruns.jsonl 2>/dev/null) != refuse-idle-end-of-turn ]]; then
  fail=$(( fail + 1 )); print "FAIL  a slow run leaves no overrun record"
fi

# Picks are judged only on a reply straight after the answer (2026-12-24: of 105 refusals on any later close, one caught
# an undone pick, and it was straight after the answer). A later close passes, named or not, the 2026-12-09 case included.
check "Nothing left, picked work never started"       pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(say 'Starting.')" "$(prompt 'why that way?')" "$(say 'Because.')" "$(prompt 'and the reply')" "$(bash_call 1)" "$(say 'Nothing left: the reply is drafted.')"
check "same, the last prompt a plain question"        pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(say 'Starting.')" "$(prompt 'the comments go to linear maybe?')" "$(bash_call 1)" "$(say $'Yes, the comments belong on the issue, next to the table they discuss.\n\nNothing left: the comment is drafted.')"
check "Nothing left, picked work edited, not named"   pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(call toolu_e Edit '{"file_path":"/tmp/x","old_string":"a","new_string":"b"}')" "$(result toolu_e ok)" "$(prompt 'and the reply')" "$(bash_call 1)" "$(say 'Nothing left: built, and the reply is drafted.')"
check "Your steps after a pick, pick not named"       pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(say 'Noted.')" "$(prompt 'walk me through the merge')" "$(bash_call 1)" "$(say $'Ready.\n\nYour steps:\n1. Open the PR.\n2. Click merge.')"
check "Your steps after a pick, pick named"           pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(say 'Noted.')" "$(prompt 'walk me through the merge')" "$(bash_call 1)" "$(say $'Build it: running in a background agent.\n\nYour steps:\n1. Open the PR.\n2. Click merge.')"
check "Your steps with no pick before"                pass  false "$(prompt 'walk me through the merge')" "$(bash_call 1)" "$(say $'Ready.\n\nYour steps:\n1. Open the PR.\n2. Click merge.')"
check "Nothing left after the user picked Stop here"  pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Stop here')" "$(prompt 'and the reply')" "$(bash_call 1)" "$(say 'Nothing left: the reply is drafted.')"
check "Nothing left, pick four prompts back"          pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" "$(prompt 'a')" "$(say 'A.')" "$(prompt 'b')" "$(say 'B.')" "$(prompt 'c')" "$(bash_call 1)" "$(say 'Nothing left: c is answered.')"
check "Nothing left, typed answer, not a pick"        pass  false "$(prompt 'what next?')" "$(ask)" "$(answered 'what does this ask')" "$(prompt 'and the reply')" "$(bash_call 1)" "$(say 'Nothing left: the reply is drafted.')"
# A reply straight after the answer has to name each pick.
hookfb() { row user "$(jq -cn --arg x "Stop hook feedback:"$'\n'"$1" '[{type: "text", text: $x}]')" | jq -c 'del(.origin) + {isMeta: true}'; }
PICKED=( "$(prompt 'what next?')" "$(ask)" "$(answered 'Build it')" )
DONE_LINE='Nothing left: the reply is drafted.'
ask3() { call toolu_q3 AskUserQuestion '{"questions":[{"question":"Which?","header":"Which","options":[{"label":"Run the test suite (Recommended)"},{"label":"Write the changelog"},{"label":"Stop here"}],"multiSelect":true}]}'; }
answered3() { result toolu_q3 "Your questions have been answered: \"Which?\"=\"$1\""; }
BOTH=( "$(prompt 'what next?')" "$(ask3)" "$(answered3 'Run the test suite (Recommended), Write the changelog')" )
check "pick named in the close, with its state"            pass  false $PICKED "$(bash_call 1)" "$(say $'Build it: done, the build passes.\n\n'$DONE_LINE)"
check "pick named in another case"                         pass  false $PICKED "$(say $'build it: not done, the compiler is missing.\n\n'$DONE_LINE)"
check "pick named without its (Recommended) suffix"        pass  false "$(prompt 'what next?')" "$(ask3)" "$(answered3 'Run the test suite (Recommended)')" "$(say $'Run the test suite: not done, Docker is down.\n\n'$DONE_LINE)"
check "pick named loosely, most of its words"              pass  false "$(prompt 'what next?')" "$(ask3)" "$(answered3 'Write the changelog')" "$(say $'The changelog: I did write it, three entries.\n\n'$DONE_LINE)"
check "two picks, both named"                              pass  false $BOTH "$(say $'Run the test suite: done, all pass. Write the changelog: done.\n\n'$DONE_LINE)"
check "two picks, one named"                               block false $BOTH "$(say $'Write the changelog: done.\n\n'$DONE_LINE)"
check "two picks, one named, after a call"                 pass  false $BOTH "$(bash_call 1)" "$(say $'Write the changelog: done.\n\n'$DONE_LINE)"
check "steps straight after the answer, pick not named"    block false $PICKED "$(say $'Ready.\n\nYour steps:\n1. Open the PR.\n2. Click merge.')"
check "a pick stalled behind a second question"            block false $BOTH "$(ask)" "$(answered 'Build it')" "$(say 'Build it: starting on it next.')"
check "a pick of an earlier prompt, a new answer named"    pass  false $BOTH "$(say 'Noted.')" "$(prompt 'and now?')" "$(ask)" "$(answered 'Build it')" "$(say 'Build it: starting on it next.')"
# The transcript lags: the reply that names the pick is only in the payload (2026-12-24, two such closes refused).
check_last "pick named in a reply the transcript lacks"      pass  $'Build it: done, pushed.\n\n'$DONE_LINE $PICKED
check_last "pick not named in a reply the transcript lacks"  block $DONE_LINE $PICKED
check "a close straight after the answer, pick not named" block false $PICKED "$(say $DONE_LINE)"
check "a close straight after the answer, pick named"     pass  false $PICKED "$(say $'Build it: done.\n\n'$DONE_LINE)"
# Saying a pick is started, with no call that starts it and without naming it, is the 2026-12-18 failure.
check "a plain reply straight after the answer"            block false $PICKED "$(say 'Starting on it.')"
check "a plain reply straight after the answer, pick named" pass false $PICKED "$(say 'Build it: starting on it next.')"
check "pick named only before a tool call"                 pass  false $PICKED "$(say 'Build it: done.')" "$(bash_call 1)" "$(say $DONE_LINE)"
check "pick done through an agent, not named"              pass  false $PICKED "$(spawn 1)" "$(agent_notify 1)" "$(say $DONE_LINE)"
check "pick done through a command, not named"             pass  false $PICKED "$(call toolu_h Bash '{"command":"cat > notes.md <<EOF\nhi\nEOF"}')" "$(result toolu_h ok)" "$(say $DONE_LINE)"
# A pick is named by its "<header>: ..." record too, when it was the only pick of that question, and "Leave it" is no pick.
askh() { call toolu_qh AskUserQuestion '{"questions":[{"question":"How often?","header":"Retries","options":[{"label":"Three tries with a pause (Recommended)"},{"label":"Leave it"}]}]}'; }
answeredh() { result toolu_qh "Your questions have been answered: \"How often?\"=\"${1:-Three tries with a pause (Recommended)}\""; }
HEADED=( "$(prompt 'what next?')" "$(askh)" "$(answeredh)" )
check "record led by the header names the pick"            pass  false $HEADED "$(say $'Retries: three attempts, done.\n\n'$DONE_LINE)"
check "record in a list, bold, another case"               pass  false $HEADED "$(say $'Done:\n- **retries:** three attempts.\n\n'$DONE_LINE)"
check "header only as the subject of a sentence"           block false $HEADED "$(say $'The retries section would be split.\n\n'$DONE_LINE)"
check "header only inside another word"                    block false $HEADED "$(say $'Autoretries: none.\n\n'$DONE_LINE)"
check "neither header nor label named"                     block false $HEADED "$(say $DONE_LINE)"
check "Leave it picked: no pick to account for"            pass  false "$(prompt 'what next?')" "$(askh)" "$(answeredh 'Leave it')" "$(say $DONE_LINE)"
check "two picks of one question, header and one label"    block false $BOTH "$(say $'Which: Write the changelog, done.\n\n'$DONE_LINE)"
# A ready /compact block ends the turn: nothing may follow what the user copies (claude/skills/compact-time).
COMPACT=$'Good time.\n\n```\n/compact Keep: next step is the paging test; prices are in cents\n```'
check "compact block last, after work"                     pass  false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $COMPACT)"
check_last "compact block last, reply only in the payload"  pass  $COMPACT "$(prompt '/compact-time')" "$(bash_call 1)"
check "compact block with a language tag"                  pass  false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $'Good time.\n\n```text\n/compact\n```\n')"
check "compact block straight after an answer"             pass  false $PICKED "$(say $COMPACT)"
check "compact block followed by prose"                    block false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $COMPACT$'\n\nWant me to commit first?')"
check "compact message of two lines"                       pass  false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $'Good time.\n\n```\n/compact Keep: next step is the paging test;\nprices are in cents\n```')"
check "compact block, then another block"                  block false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $COMPACT$'\n\n```\nmake test\n```')"
check "prose offer above the compact block"                block false "$(prompt '/compact-time')" "$(bash_call 1)" "$(say $'Want me to commit first?\n\n'$COMPACT)"
# Lines that belong to the closing line, set on their own below it.
check "Safe to close on its own last line"                 pass  false "$(prompt 'closing time')" "$(bash_call 1)" "$(say $'Nothing left: the fix is in.\n\nSafe to close.')"
check "Safe to close below a Done and Open line"           pass  false "$(prompt 'closing time')" "$(bash_call 1)" "$(say $'Done: the fix is in. Open: the release waits on Dana.\nSafe to close, written down in TODO.md.')"
check "Yours by on its own last line"                      pass  false "$(prompt 'record it')" "$(bash_call 1)" "$(say $'Nothing left: the email is recorded.\nYours by 2026-11-19: the background check, recorded in log.html.')"
check "Safe to close with no closing line"                 block false "$(prompt 'closing time')" "$(bash_call 1)" "$(say $'The fix is in.\n\nSafe to close.')"
check "another command in the last block"                  block false "$(prompt 'go')" "$(bash_call 1)" "$(say $'Built.\n\n```\nmake install\n```')"
check "slash command queued mid-turn"                pass  false "$(prompt 'build T14')" "$(queued '/be-literal why are you holding it back?')" "$(bash_call 1)" "$(say $REPORT)"
check "slash command queued, prose offer"              pass  false "$(prompt 'build T14')" "$(queued '/outstanding')" "$(say 'Built. Want me to commit it?')"
check "a waiter will tell me when: not an offer"       pass  false "$(prompt 'run the test')" "$(bash_call 1 bg)" "$(say 'The read runs on the laptop. A waiter will tell me when it finishes.')"
check "tell me when: an offer"                         block false "$(prompt 'run the test')" "$(say 'The test is ready. Tell me when you want it run.')"
check "tell me if it happens: a report asked for"   pass  false "$(prompt 'run the test')" "$(bash_call 1)" "$(say $'Done. Tell me if it stutters.\n\nNothing left: the view is built.')"
check "your call, meaning a meeting"             pass  false "$(prompt 'run the test')" "$(bash_call 1)" "$(say $'Pick that camera in your call.\n\nNothing left: the camera steps.')"
check "it is your call: an offer"                block false "$(prompt 'run the test')" "$(bash_call 1)" "$(say 'It is your call whether I build it.')"
check "the question is, inside the Nothing left line"  pass  false "$(prompt 'does band mean promoted?')" "$(say $'Yes, the band is the promoted tiles.\n\nNothing left: the question is answered.')"
check "tell me when, as a numbered step under Your steps" pass false "$(prompt 'file it')" "$(bash_call 1)" "$(say $'Filed.\n\nYour steps:\n1. Set up MFA in the console.\n2. Run aws login.\n3. Tell me when it is done.')"
check "if you want, describing a control"              pass  false "$(prompt 'offset the rows')" "$(bash_call 1)" "$(say $'Each row starts one role later.\n\n- The pixel slider is still there if you want an extra offset on top.\n\nNothing left: the rows are offset.')"
check "if you want inside a condition"                pass  false "$(prompt 'which one is faster')" "$(bash_call 1)" "$(say $'The second starts faster; that matters if you want to resume many sessions at once.\n\nNothing left: the comparison is given.')"
check "if you want, I can: still an offer"             block false "$(prompt 'offset the rows')" "$(bash_call 1)" "$(say $'Each row starts one role later.\n\nIf you want, I can add a pixel offset too.')"
# 2026-12-17 review of the prose-offer list: a clause about a decision, a rule that waits on the user, and "my"
# alone in an "if you want" sentence are no offer; the real offers beside them still refuse.
check "the decision is, mid-sentence: not an offer"       pass  false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'It still does not claim the decision is yours.\n\nNothing left: the check is saved.')"
check "so the choice is: still an offer"                  block false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'Both work. So the choice is: keep the old layout or switch to the new one.')"
check "a wait that ends only on your word: not an offer"  pass  false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'The rule says a wait you set ends only on your word.\n\nNothing left: the rule is recorded.')"
check "I will proceed on your word: still an offer"       block false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'The patch is ready. I will proceed on your word.')"
check "if you want with only my: not an offer"            pass  false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'If you want, open the full reply instead of the summary line; the drafts in my previous message stay as they are.\n\nNothing left: the drafts are shown.')"
check "I can write it if you want it: still an offer"     block false "$(prompt 'check it')" "$(bash_call 1)" "$(say $'The thread is read. I can write that DM if you want it.')"
check "slash command queued in an earlier turn, no text" pass  false "$(bare_queued)" "$(prompt 'build T14')" "$(bash_call 1)" "$(say $REPORT)"
check "no-text enqueue already run, still idle"         block false "$(bare_queued)" "$(dequeued)" "$(prompt 'build T14')" "$(bash_call 1)" "$(say $REPORT)"
check "plain message queued mid-turn, still idle"      block false "$(prompt 'build T14')" "$(queued 'also check the logs')" "$(bash_call 1)" "$(say $REPORT)"
check "background agent still running"               pass  false "$(prompt 'fix the setup')" "$(spawn 1)" "$(say 'Findings come when it reports.')"
check "question promised for the next message"       block false "$(prompt 'fix it at its source')" "$(bash_call 1)" "$(say $'Three things are open now.\n\nI\'ll ask all three in my next message.')"
check "next-message promise on a show request"       block false "$(prompt 'show me the open items')" "$(say $'Open: the heading style and the table side.\n\nThe question follows on your next message.')"
check "next-message phrase only quoted"              pass  false "$(prompt 'why did it say that?')" "$(say 'The hook text told it to write "the question follows on your next message", so it did.')"
REFUSED_ASK='PreToolUse:AskUserQuestion hook error: [refuse-requested-content-before-tool-call.sh]: BLOCKED: you wrote a copy-ready draft (a fenced code block) in the same turn as a tool call.'
check "question refused by a hook, then promised for later" block false "$(prompt 'regroup the settings screen')" "$(bash_call 1)" "$(ask)" "$(result toolu_q $REFUSED_ASK)" "$(say $'The layout is above.\n\nNext I\u2019ll ask that, and whether to build the layout.')"
check "question refused by a hook, then the turn ends idle" block false "$(prompt 'regroup the settings screen')" "$(bash_call 1)" "$(ask)" "$(result toolu_q $REFUSED_ASK)" "$(say 'The layout is above.')"
check "first-person ask that defers nothing"          pass  false "$(prompt 'add the export')" "$(bash_call 1)" "$(say $'Export added (ab12cd3). I\'ll ask before deleting anything.\n\nNothing left: the export is added.')"
check "promise to ask once a running agent reports"  pass  false "$(prompt 'review it')" "$(spawn 7)" "$(say $'The review is running. I\'ll ask whether to build it once it reports.')"
check "Agent call refused by a hook, nothing asked"   block false "$(prompt 'fix the setup')" "$(refused_spawn 1)" "$(bash_call 1)" "$(say 'Fixed in three commits.')"
check "Agent call refused in an earlier turn"        block false "$(prompt 'vet the plan')" "$(refused_spawn 1)" "$(say 'Nothing left: vetted by hand.')" "$(prompt 'now fix it')" "$(bash_call 1)" "$(say 'Fixed.')"
check "refused Agent call, then one that launched"   pass  false "$(prompt 'vet the plan')" "$(refused_spawn 1)" "$(spawn 2)" "$(say 'The reviewer is out.')"
# A foreground spawn (run_in_background false) has returned by the time the turn ends: it is not pending work.
fg_spawn() { print -r -- "$(call toolu_a$1 Agent '{"description":"do a thing","prompt":"do it","model":"sonnet","run_in_background":false}')"$'\n'"$(result toolu_a$1 "The report.
agentId: a$1 (use SendMessage with to: 'a$1' to continue this agent)")"; }
check "foreground agent that returned, nothing asked" block false "$(prompt 'fix the setup')" "$(fg_spawn 1)" "$(say 'It fixed the setup in three commits.')"
check "background Bash refused by a hook"            block false "$(prompt 'serve it')" "$(call toolu_b9 Bash '{"command":"serve","run_in_background":true}')" "$(result toolu_b9 'PreToolUse:Bash hook error: [x]: BLOCKED: not this way')" "$(bash_call 1)" "$(say 'Served another way.')"
check "background agent reported, nothing asked"     block false "$(prompt 'fix the setup')" "$(spawn 1)" "$(handback 1)" "$(say 'It fixed the setup in three commits.')"
check "agent from an earlier turn still running"     pass  false "$(prompt 'vet the plan')" "$(spawn 1)" "$(say 'The reviewer is out.')" "$(prompt 'also search the web')" "$(say 'Both run; I relay them when they report.')"
check "agent from an earlier turn, since reported"   block false "$(prompt 'vet the plan')" "$(spawn 1)" "$(say 'The reviewer is out.')" "$(prompt 'what did it say?')" "$(handback 1)" "$(bash_call 1)" "$(say 'It found two gaps.')"
check "agent from an earlier turn, relayed with no tool" pass false "$(prompt 'vet the plan')" "$(spawn 1)" "$(say 'The reviewer is out.')" "$(prompt 'what did it say?')" "$(handback 1)" "$(say 'It found two gaps.')"
check "agent resumed in an earlier turn, running"    pass  false "$(prompt 'vet the plan')" "$(spawn 1)" "$(handback 1)" "$(resume 1)" "$(say 'Critique round sent.')" "$(prompt 'ok')" "$(say 'Waiting on its critique.')"
# A watcher launched in an earlier turn is invisible in this turn's rows; the process table decides.
print -r -- $'#!/bin/zsh\nprint "4242  10:00  until grep -q done log; do sleep 60; done"' > $work/live-shell && chmod +x $work/live-shell
SESSION_SHELLS_LISTER=$work/live-shell check "earlier-turn shell still running"  pass  false "$(prompt 'how is it going?')" "$(say 'The rebuild is at 2 of 20; its watcher reports when done.')"
SESSION_SHELLS_LISTER=$work/no-shell   check "no shell running, nothing asked"   block false "$(prompt 'how is it going?')" "$(bash_call 1)" "$(say 'The rebuild is at 2 of 20.')"
check "one of two agents reported"                   pass  false "$(prompt 'fix both')" "$(spawn 1)" "$(spawn 2)" "$(handback 1)" "$(say 'One is back; waiting on the other.')"
check "4 agents, 3 reported twice, 1 still running" pass  false "$(prompt 'classify and score')" "$(spawn 1)" "$(spawn 2)" "$(spawn 3)" "$(spawn 4)" "$(handback 1)" "$(agent_notify 1)" "$(handback 2)" "$(agent_notify 2)" "$(handback 3)" "$(agent_notify 3)" "$(say 'The scorer is still running.')"
check "2 agents, both reported twice, nothing asked" block false "$(prompt 'classify')" "$(spawn 1)" "$(spawn 2)" "$(handback 1)" "$(agent_notify 1)" "$(handback 2)" "$(agent_notify 2)" "$(say 'Both batches are classified.')"
check "agent reported by notification only"          block false "$(prompt 'classify')" "$(spawn 1)" "$(agent_notify 1)" "$(say 'Classified.')"
check "resumed agent still running"                 pass  false "$(prompt 'vet it')" "$(spawn 1)" "$(handback 1)" "$(resume 1)" "$(say 'Waiting on its critique.')"
check "resumed agent reported, nothing asked"        block false "$(prompt 'vet it')" "$(spawn 1)" "$(handback 1)" "$(resume 1)" "$(handback 1)" "$(say 'Both rounds are in.')"
check "foreground shell moved to the background"     pass  false "$(prompt 'run the tests')" "$(bash_call 1)" "$(result toolu_b1 'Command did not complete within its 120s timeout and was moved to the background (ID: bx1). You will be notified when it completes.')" "$(say 'The suite still runs.')"
check "moved shell finished, nothing asked"          block false "$(prompt 'run the tests')" "$(bash_call 1)" "$(result toolu_b1 'Command did not complete within its 120s timeout and was moved to the background (ID: bx1).')" "$(notify 1)" "$(say 'All pass.')"
check "finished asset, user's own steps listed"     block false "$(prompt 'make the banner black')" "$(bash_call 1)" "$(say $ASSET_STEPS)"
check "finished asset, steps plus unasked offer"     block false "$(prompt 'make the banner black')" "$(bash_call 1)" "$(say $ASSET_STEPS_OFFER)"
check "finished asset, nothing left"                 pass  false "$(prompt 'make the banner black')" "$(bash_call 1)" "$(say $ASSET_DONE)"
check "background shell still running"              pass  false "$(prompt 'run the suites')" "$(bash_call 1 bg)" "$(say 'The suites run for about 10 minutes; I will read them when they finish.')"
check "background shell finished, nothing asked"     block false "$(prompt 'run the suites')" "$(bash_call 1 bg)" "$(notify 1)" "$(say 'All suites pass.')"
wf_launch() { print -r -- "$(call toolu_f$1 Workflow '{"script":"export const meta = {name: \"x\", description: \"x\"}"}')"$'\n'"$(result toolu_f$1 "Workflow launched in background. Task ID: wf$1
Summary: x")"; }
wf_notify() { row user "$(jq -cn --arg x "<task-notification>\n<task-id>wf$1</task-id>\n<tool-use-id>toolu_f$1</tool-use-id>\n<status>completed</status>\n</task-notification>" '$x')" task-notification; }
check "earlier-turn workflow still running"          pass  false "$(prompt 'run the loop')" "$(wf_launch 1)" "$(say 'It runs.')" "$(prompt 'how is it going?')" "$(say 'Round 2 of the loop is building.')"
check "earlier-turn workflow reported, nothing asked" block false "$(prompt 'run the loop')" "$(wf_launch 1)" "$(say 'It runs.')" "$(wf_notify 1)" "$(prompt 'how is it going?')" "$(bash_call 1)" "$(say 'The loop finished.')"
check "wakeup armed"                                pass  false "$(prompt 'check at 9')" "$(call toolu_w ScheduleWakeup '{"delaySeconds":600,"prompt":"check the job"}')" "$(say 'I will check at 09:00.')"
check "nothing left line"                            pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $DONE)"
OPEN_DONE=$'Committed and pushed (ab12cd3).\n\nDone: the fix is in. Open: the old importer still reads cents as euros; the release waits on Dana.'
check "Done and Open line"                           pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $OPEN_DONE)"
check "Done and Open line, bold and in a list"       pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $'- **Done:** the fix is in. **Open:** the release is blocked on Dana.')"
check_last "Done and Open in payload, transcript behind" pass "$OPEN_DONE" "$(prompt 'commit it')" "$(bash_call 1)"
# What follows "Open:" is read like the rest of the reply: an offer there is an offer.
check "your call after Open"                          block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: whether to ship today is your call, asked of Dana.')"
check "another person's call after Open"              pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say "Done: the fix is in. Open: whether to ship today is Dana's call.")"
check "want me to after Open"                         block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: the deploy; want me to run it now?')"
check "should I after Open"                           block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: should I deploy to prod or staging? your call.')"
check "own work promised after Open"                  block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: the changelog; I will write it next.')"
check "own work not yet done after Open"              block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: the paging test, which I have not run yet.')"
check "an unpushed commit with its reason is open"    pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open: the commit is not pushed, the remote is down.')"
check_last "Done and Open on two lines"              pass  $'Committed.\n\nDone: the fix is in.\nOpen: the release waits on Dana.' "$(prompt 'commit it')" "$(bash_call 1)"
check_last "Done and Open in two paragraphs, bold"   pass  $'**Done:** the fix is in.\n\n**Open:** the release waits on Dana.' "$(prompt 'commit it')" "$(bash_call 1)"
check_last "an offer on a separate Open line"        block $'Done: the fix is in.\nOpen: the deploy; want me to run it?' "$(prompt 'commit it')" "$(bash_call 1)"
check_last "Open line with no Done line"             block $'The fix is in.\nOpen: the release waits on Dana.' "$(prompt 'commit it')" "$(bash_call 1)"
check "Open items"                                    pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in. Open items: the release waits on Dana.')"
check "Done line without Open"                       block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say 'Done: the fix is in.')"
check "Done and Open above a report"                 block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $'Done: the fix. Open: the release.\n\nThe tests pass.')"
check "Done and Open under a prose offer"            block false "$(prompt 'commit it')" "$(say $'Want me to also add a test?\n\nDone: the fix. Open: the release.')"
check "nothing left line under a prose offer"        block false "$(prompt 'commit it')" "$(say $DONE_OFFER)"
check "trigger phrase in double quotes"              pass  false "$(prompt 'why did the hook fire?')" "$(say $'It matched "tell me to" in my last answer.\n\nNothing left: that was all you asked.')"
check "trigger phrase in backticks"                  pass  false "$(prompt 'why did the hook fire?')" "$(say $'It matched `want me to` in my last answer.\n\nNothing left: that was all you asked.')"
check "offer beside a quoted phrase"                 block false "$(prompt 'why did the hook fire?')" "$(say $'It matched "tell me to". Want me to fix it?')"
FENCED_MSG=$'Paste this into the new session:\n\n```\nCheck the hooks and tell me which of them fired so far. If you want more detail, say so.\n```'
check "offer phrases inside a fenced block"          pass  false "$(prompt 'write the first message for the new session')" "$(say $FENCED_MSG)"
check "offer phrases inside a tilde fence"           pass  false "$(prompt 'write the first message for the new session')" "$(say "${FENCED_MSG//\`\`\`/~~~}")"
FENCED_UNCLOSED=$'Paste this:\n\n```\nTell me which of them fired so far.'
check "offer phrases in an unclosed fence"           pass  false "$(prompt 'write the first message for the new session')" "$(say $FENCED_UNCLOSED)"
check "the same words outside a fence"               block false "$(prompt 'write the first message for the new session')" "$(say 'Check the hooks and tell me which of them fired so far. If you want more detail, say so.')"
check "fenced block, then an offer after it"         block false "$(prompt 'write the first message for the new session')" "$(say "$FENCED_MSG"$'\n\nWant me to send it?')"
check "an offer before a fenced block"               block false "$(prompt 'write the first message for the new session')" "$(say $'If you want, I can adjust it.\n\n```\nhello\n```\n\nDone.')"
check_last "nothing left in payload, transcript behind" pass "$DONE" "$(prompt 'commit it')" "$(bash_call 1)"
check_last "offer in payload, transcript behind"        block "$DONE_OFFER" "$(prompt 'commit it')" "$(bash_call 1)" "$(say $DONE)"
check "user said stop"                              pass  false "$(prompt 'stop')" "$(say 'Stopped. The branch is left as it was.')"
check "user said that's all"                         pass  false "$(prompt "that's all for today")" "$(say 'Done.')"
check "already continuing (stop_hook_active)"        pass  true  "$(prompt 'build it')" "$(say $REPORT)"
check "missing transcript"                           pass  false

# Content the user asked to see is delivered as the last text of a turn with no tool call; no proceed question.
NAMES=$'Here are the names you were given, oldest first: Aster, Birch, Cedar, Dune, Ember, Fable.'
check "asked to see content, text-only turn"          pass  false "$(prompt 'list me all the names you suggested chronologically')" "$(say $NAMES)"
check "asked to see content, after work"              pass  false "$(prompt 'give me the text already')" "$(bash_call 1)" "$(say $NAMES)"
check "asked to see content, table prompt"            pass  false "$(prompt 'claude why do you ignore my table request')" "$(say $NAMES)"
check "asked to see content, slash args"              pass  false "$(prompt $'<command-message>x</command-message>\n<command-name>/x</command-name>\n<command-args>show me them</command-args>')" "$(say $NAMES)"
check "asked to see content, but a prose offer ends it" block false "$(prompt 'list me all the names')" "$(say "$NAMES"$'\n\nWant me to rename one?')"
check "asked to see content, only a short line"       block false "$(prompt 'list me all the names')" "$(say 'Done.')"
check "no request for content, same text after work"  block false "$(prompt 'rename the project')" "$(bash_call 1)" "$(say $NAMES)"
check "why question answered after reads"             pass  false "$(prompt 'why would web-fetch get an exemption')" "$(bash_call 1)" "$(say $NAMES)"
check "explain prompt answered after reads"           pass  false "$(prompt 'explain the third item')" "$(bash_call 1)" "$(say $NAMES)"
check "why after pasted images, answered after reads" pass  false "$(prompt $'[Image #5] [Image #6]\nwhy is that window red')" "$(bash_call 1)" "$(say $NAMES)"
check "why mid-prompt is no explain request"          block false "$(prompt 'rename the project, why not')" "$(bash_call 1)" "$(say $NAMES)"

# "Show X and continue": the content is delivered, but the work to continue needs something armed.
SC=$'Outstanding items, oldest first: rebuild the index, push the docs, rotate the key, archive the notes.'
check "show and continue, text only (incident shape)"  block false "$(prompt 'ok, list me /outstanding and continue')" "$(bash_call 1)" "$(say $SC)"
check "show and continue, ScheduleWakeup armed"        pass  false "$(prompt 'ok, list me /outstanding and continue')" "$(say $SC)" "$(call toolu_w ScheduleWakeup '{"delaySeconds":60,"reason":"resume","prompt":"continue"}')"
check "show and continue, background Bash started"     pass  false "$(prompt 'list me the names, then continue')" "$(say $SC)" "$(bash_call 1 bg)"
check "show and continue, background Agent started"    pass  false "$(prompt 'show me the plan and proceed')" "$(say $SC)" "$(spawn 1)"
check "show and continue, foreground Agent is not armed" block false "$(prompt 'show me the plan and proceed')" "$(say $SC)" "$(fg_spawn 1)"
check "show and continue, foreground Bash is not armed" block false "$(prompt 'show me the plan and continue')" "$(bash_call 1)" "$(say $SC)"
check "show and continue, content reply also offers"   block false "$(prompt 'list me the names and continue')" "$(say "$SC"$'\n\nWant me to rename one?')"
check "show request alone still passes"                pass  false "$(prompt 'ok, list me /outstanding')" "$(say $SC)"
check "continue alone, text only, still idle"          block false "$(prompt 'ok, continue')" "$(bash_call 1)" "$(say $SC)"

# A plain question answered after reads ends with the answer (hooks/plain-question-pattern.txt), unless the reply names
# work of its own still undone (hooks/own-pending-work-pattern.txt). Survey 2026-12-02: of 51 idle refusals on question
# turns with tool calls, most ended in a hollow "Nothing left" or a restatement.
LEFT=$'What is left:\n1. Vanta: policies, trainings, handbook\n2. 1:1s with the team\n3. Onboarding reading'
DELETE_YES=$'Yes, delete it. Nothing depends on it: no repos, no followers, and git no longer uses it.'
TIPS=$'Go to System Settings, then Notifications, then Tips, and switch off Allow notifications.'
check "plain question, wh-clause at the end, after reads" pass  false "$(prompt 'okay now that those are gone whats left')" "$(bash_call 1)" "$(say $LEFT)"
check "plain question opening with should, after reads" pass  false "$(prompt 'should I delete the old account i created')" "$(bash_call 1)" "$(say $DELETE_YES)"
check "plain question after a statement, after reads"  pass  false "$(prompt 'macos27 tips app. how do i disable its notifs')" "$(bash_call 1)" "$(say $TIPS)"
check "plain question ending in ?, over two lines"     pass  false "$(prompt $'role: member\nwe sure of this?')" "$(bash_call 1)" "$(say $'Yes, Member is right: it is the lowest organization role, and invites default to it.')"
check "plain question after a pasted image"             pass  false "$(prompt $'[Image #3] who deploys the backend')" "$(bash_call 1)" "$(say $'Not written down anywhere I have: review is in one channel, deploys in another.')"
check "plain question, answer states a limit"           pass  false "$(prompt 'how do i gift credits to someone')" "$(bash_call 1)" "$(say $'The admin page has a Gift credits dialog under Users. I didn\'t check whether your account has the role it needs.')"
check "plain question, answer states a limit, couldn't"  pass  false "$(prompt 'does this capture the links too?')" "$(bash_call 1)" "$(say $'Yes, capture and ingest are one step now. I couldn\'t check which add-on version your browser has.')"
check "plain question, answer names a push not made"     block false "$(prompt 'is the fix in?')" "$(bash_call 1)" "$(say $'The fix is committed on the branch. I haven\'t pushed it.')"
check "plain question, answer names a search not made" block false "$(prompt 'do you have the org chart?')" "$(bash_call 1)" "$(say $'No chart in the repo. It may be a page in Notion that I have not searched yet.')"
check "plain question, answer names its pending step"  block false "$(prompt 'what other stuff could be asked about')" "$(bash_call 1)" "$(say $'Three things could come up: the remote desktop, the file sync and the certificate.\n\nStill pending: logging the reply in status.md.')"
check "plain question, own commit waits behind others" block false "$(prompt 'where was this line from?')" "$(bash_call 1)" "$(say $'It was never requested. The plan is corrected, and my commit waits behind two unpushed ones.')"
check "plain question, answer offers more"             block false "$(prompt 'does this tool grow its data forever?')" "$(bash_call 1)" "$(say $'Yes: nothing prunes the log, about 21 MB a year, which I can offer to fix next.')"
check "plain question, prose offer still blocks"       block false "$(prompt 'should I delete the old account i created')" "$(bash_call 1)" "$(say "$DELETE_YES"$'\n\nWant me to remove its denylist entry too?')"
check "plain question, answer under 40 characters"     block false "$(prompt 'should I delete the old account i created')" "$(bash_call 1)" "$(say 'Yes, delete it.')"
check "question followed by an order"                  block false "$(prompt 'is that option also in the right click menu? check it.')" "$(bash_call 1)" "$(say $TIPS)"
check "order phrased as a question (can you)"          block false "$(prompt 'can you open the correct link?')" "$(bash_call 1)" "$(say $TIPS)"
check "order phrased as a question (please)"           block false "$(prompt 'can the name contain no spaces please?')" "$(bash_call 1)" "$(say $TIPS)"
check "order phrased as a question (find)"             block false "$(prompt 'find videos with known ground truths?')" "$(bash_call 1)" "$(say $TIPS)"
check "question asking for more work"                  block false "$(prompt 'okay what else can we look into')" "$(bash_call 1)" "$(say $TIPS)"
check "question carrying a slash command"              block false "$(prompt 'how do we fix it /fix-it-at-its-source')" "$(bash_call 1)" "$(say $TIPS)"
check "plain statement, not a question"                block false "$(prompt 'the m2 should be done with the instructions you sent over')" "$(bash_call 1)" "$(say $TIPS)"
check "walk-through of a plan after reads"             pass  false "$(prompt 'walk me thru')" "$(bash_call 1)" "$(say $TIPS)"
check "walk-through, answer names its pending step"    block false "$(prompt 'walk me through')" "$(bash_call 1)" "$(say $'Three things could come up: the remote desktop, the file sync and the certificate.\n\nStill pending: logging the reply in status.md.')"
check "walk-through, prose offer still blocks"         block false "$(prompt 'walk me through')" "$(bash_call 1)" "$(say "$TIPS"$'\n\nWant me to run it?')"
check "walk me through or do it yourself"              block false "$(prompt 'walk me thru or do it yourself')" "$(bash_call 1)" "$(say $TIPS)"
edit_call() { call toolu_e1 ${1:-Edit} '{"file_path":"x"}'; }
check "fix and then walk me through, after an edit"    block false "$(prompt 'fix the login redirect and then walk me through what you changed')" "$(edit_call)" "$(say $TIPS)"
check "dont walk me through it, after a write"         block false "$(prompt 'dont walk me through it, just fix it')" "$(edit_call Write)" "$(say $TIPS)"
check "walk phrase only inside a paste"                block false "$(prompt '<pasted_content id="a">they said walk me through it</pasted_content id="a"> carry on')" "$(bash_call 1)" "$(say $TIPS)"
check "walk phrase after a paste"                      pass  false "$(prompt '<pasted_content id="a">log</pasted_content id="a"> walk me through the rest')" "$(bash_call 1)" "$(say $TIPS)"

# Message drafts for the user (2026-12-06): with the drafting skill loaded, a turn may end on the drafts themselves, and a
# closing line that names drafts must show them in the same message.
skill_call() { call toolu_sk Skill '{"skill":"draft-message-for-user"}'; }
D_ALEX=$'```\nHi Alex,\n\nThursday works for the review.\n```'
D_SAM=$'```\nSounds good, Tuesday morning works better for me.\n```'
D_ALL="$D_ALEX"$'\n\n'"$D_SAM"
reason_of() {  # transcript-lines... : the block reason, empty when the hook passes
  local t=$work/reason-$total.jsonl; print -rl -- "$@" > $t; total=$(( total + 1 ))
  slot_take
  jq -cn --arg p $t '{session_id: "s", transcript_path: $p, stop_hook_active: false}' | $HOOK | jq -r '.reason // empty'
  slot_give
}
reason_has() {  # name phrase transcript-lines...
  local name=$1 phrase=$2; shift 2
  if reason_of "$@" | grep -qF -- "$phrase"; then (( verbose )) && print "ok    $name"
  else fail=$(( fail + 1 )); print "FAIL  $name: reason lacks \"$phrase\""; fi
}
check "drafts as the last text after tool calls, skill loaded"    pass  false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say "Both are ready."$'\n\n'"$D_ALL")"
style_call() { call toolu_ss Skill '{"skill":"message-style-example"}'; }
check "draft ending on a greeting block, a style skill loaded alone" pass  false "$(prompt 'draft the reply')" "$(style_call)" "$(bash_call 1)" "$(say "$D_ALEX")"
check "draft ending on a greeting block, skill loaded"            pass  false "$(prompt 'draft the reply')" "$(skill_call)" "$(bash_call 1)" "$(say "$D_ALEX")"
check "prose draft as the last text, no skill, still idle"        block false "$(prompt 'draft the reply')" "$(bash_call 1)" "$(say "$D_SAM")"
check "last block a shell command, skill loaded: refused as before" block false "$(prompt 'build it')" "$(skill_call)" "$(bash_call 1)" "$(say $'Run this:\n\n```\ncd /x && make\n```')"
check "last block a git command, skill loaded: refused as before"  block false "$(prompt 'build it')" "$(skill_call)" "$(bash_call 1)" "$(say $'Run this:\n\n```\ngit log --oneline --decorate\n```')"
# 2026-12-19: a draft in the final reply is on screen whatever follows it; a repeat is asked only for a draft above a tool call.
check "drafts, then a status line, skill loaded: on screen, passes" pass  false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say "$D_ALL"$'\n\nBoth drafts are written.')"
check "draft, then a short note, no tool call in the turn"        pass  false "$(prompt 'draft the reply')" "$(skill_call)" "$(say "$D_ALEX"$'\n\nI kept it to two lines.')"
check "draft, then a Nothing left line, skill loaded"             pass  false "$(prompt 'draft the reply')" "$(skill_call)" "$(bash_call 1)" "$(say "$D_ALEX"$'\n\nNothing left: the reply is drafted above.')"
check "draft above a tool call, final text without it"            block false "$(prompt 'draft the reply')" "$(skill_call)" "$(say "$D_ALEX")" "$(bash_call 1)" "$(say 'Filed.')"
check "draft above a tool call, repeated in the final reply"      pass  false "$(prompt 'draft the reply')" "$(skill_call)" "$(say "$D_ALEX")" "$(bash_call 1)" "$(say "Filed."$'\n\n'"$D_ALEX")"
if reason_of "$(prompt 'draft the reply')" "$(skill_call)" "$(say "$D_ALEX")" "$(bash_call 1)" "$(say "$D_ALEX")" "$(say 'Want me to also file it?')" | grep -qF "sits above a tool call"
then fail=$(( fail + 1 )); print "FAIL  a draft repeated after the last call, then an offer, asks for no repeat"; fi
check "offer before the drafts, skill loaded"                     block false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say $'Want me to also file them?\n\n'"$D_ALL")"
check "nothing left naming drafts, none shown, skill loaded"      block false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: all three drafts are written.')"
check "same, no tool call after the skill"                        block false "$(prompt 'draft the replies')" "$(skill_call)" "$(say 'Nothing left: all three drafts are written.')"
check "nothing left naming replies, none shown, skill loaded"     block false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: the replies are written.')"
check "nothing left naming drafts, drafts fenced above it"        pass  false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say "$D_ALL"$'\n\nNothing left: both drafts are written.')"
check "Done line naming drafts, none shown, skill loaded" block false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Done: both drafts are written. Open: the invoice.')"
check "drafts named only after Open, skill loaded"       pass  false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Done: the notes are filed. Open: the reply from Dana.')"
check "nothing left naming other work, skill loaded"              pass  false "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: the messages are filed.')"
check "nothing left naming drafts already sent"                  pass  false "$(prompt 'record what I sent')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: the three drafts are sent and recorded.')"
check "nothing left naming document drafts committed and opened" pass  false "$(prompt 'draft the pages')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: the four page drafts are committed, and the review page is open in Firefox.')"
check "nothing left naming a pull request in draft state"    pass  false "$(prompt 'why is 12 a draft')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: #12 is a draft because it waits on #11.')"
check "nothing left naming replies others owe"               pass  false "$(prompt 'recap')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: no open decisions, and all seven items wait on reviews, replies or merges.')"
check "nothing left naming a draft reply about a pull request" block false "$(prompt 'draft the reply')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: the draft reply on #12 is written.')"
check "nothing left naming drafts, skill not loaded"              pass  false "$(prompt 'write the replies')" "$(bash_call 1)" "$(say 'Nothing left: all three drafts are written.')"
# A pick refused once is not refused again. The picks carry distinct times: the refusal row names its pick's time.
at() { jq -c --arg t "$1" '.timestamp = $t'; }
ask2() { call toolu_q2 AskUserQuestion '{"questions":[{"question":"More?","header":"More","options":[{"label":"Ship it"},{"label":"Stop here"}],"multiSelect":true}]}'; }
answered2() { result toolu_q2 'Your questions have been answered: "More?"="Ship it"'; }
PICK1=( "$(prompt 'what next?' | at 2026-12-10T10:00:00.000Z)" "$(ask | at 2026-12-10T10:00:01.000Z)" "$(answered 'Build it' | at 2026-12-10T10:00:02.000Z)" "$(say $DONE_LINE | at 2026-12-10T10:00:06.000Z)" )
REFUSAL=$(reason_of $PICK1)
FEEDBACK="$(hookfb "$REFUSAL" | at 2026-12-10T10:00:07.000Z)"
reason_has "two picks, one named: the reason names the other" 'the user picked "Run the test suite (Recommended)" and this reply does not say' $BOTH "$(say $'Write the changelog: done.\n\n'$DONE_LINE)"
check "the pick is refused before any refusal row"          block false $PICK1
check "pick refused once, the stop after it passes"         pass  false $PICK1 $FEEDBACK "$(say $DONE_LINE | at 2026-12-10T10:00:08.000Z)"
check "a second, different pick after the refusal is refused" block false $PICK1 $FEEDBACK "$(say 'Understood.' | at 2026-12-10T10:00:08.000Z)" "$(prompt 'and more' | at 2026-12-10T10:01:00.000Z)" "$(ask2 | at 2026-12-10T10:01:01.000Z)" "$(answered2 | at 2026-12-10T10:01:02.000Z)" "$(say $DONE_LINE | at 2026-12-10T10:01:03.000Z)"
reason_has "drafts closing line: reason says to show them"  "Your closing line names drafts, but this message does not show them" "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say 'Nothing left: all three drafts are written.')"
DRAFT_PREFIX="A message draft you wrote earlier in this turn sits above a tool call, where the user's screen collapses it."
reason_has "draft above a tool call: idle reason asks for the repeat" "$DRAFT_PREFIX" "$(prompt 'draft the replies')" "$(skill_call)" "$(say "$D_ALL")" "$(bash_call 1)" "$(say 'Both drafts are written.')"
reason_has "draft above a tool call: offer reason asks for the repeat" "$DRAFT_PREFIX" "$(prompt 'draft the replies')" "$(skill_call)" "$(say "$D_ALL")" "$(bash_call 1)" "$(say 'Filed. Want me to also send the summary?')"
if reason_of "$(prompt 'draft the replies')" "$(skill_call)" "$(bash_call 1)" "$(say $'Want me to also file them?\n\n'"$D_ALL")" | grep -qF "$DRAFT_PREFIX"
then fail=$(( fail + 1 )); print "FAIL  an offer with the drafts in the final reply asks for no repeat"; fi
reason_has "idle reason gives both closing lines" "'Done: <what was delivered>. Open: <item>; <item>.' when something is." "$(prompt 'build it')" "$(bash_call 1)" "$(say 'Built and installed.')"
reason_has "plain idle reason says not to send the reply again" "Your reply stays on screen as written: do not send it again." "$(prompt 'build it')" "$(bash_call 1)" "$(say 'Built and installed.')"
if reason_of "$(prompt 'draft the replies')" "$(skill_call)" "$(say "$D_ALL")" "$(bash_call 1)" "$(say 'Both drafts are written.')" | grep -qF "do not send it again"
then fail=$(( fail + 1 )); print "FAIL  an idle reason that asks for a repeat does not also say not to send again"; fi
if reason_of "$(prompt 'build it')" "$(skill_call)" "$(bash_call 1)" "$(say 'Built, want me to run it?')" | grep -qF "message drafts"
then fail=$(( fail + 1 )); print "FAIL  a reply with no draft block gets no drafts prefix"; fi

AWAY_OBLIGATION=$work/away-open check "away stretch open"  pass  false "$(prompt 'build it')" "$(say $REPORT)"

# A draft that holds a link or a commit title is still a draft, a long step list hides no offer under it, and a
# walk-through may end on "Nothing for you now".
LINKED=$'Redrafted:\n\n```\n[the invite fix](https://example.com/pull/12) is ready, could you take a look (no rush)\n```'
TITLED=$'For the channel:\n\n```\nfix(web): show the invite limit on the invite page @Dana\n```'
SCRIPT=$'The change:\n\n```\nconst total = items.reduce((a, b) => a + b);\nif (total > limit) return refuse(total);\n```'
LONG_STEPS=$'Your steps:\n\n1. Open the app.\n'"$(for i in 2 3 4 5 6 7 8; do print -r -- "$i. Open the settings page, choose the tab named Limits and check that row $i shows the new value, then go on."; done)"$'\n9. Read both names on that page and tell me which one is right.'
NONE_NOW=$'Both fixes are in review.\n\nNothing for you now: the review waits on Dana, and the checks are green.'
WALK=$'<command-message>walk-me-through</command-message>\n<command-name>/walk-me-through</command-name>'
check "draft whose only prose line holds a markdown link"   pass  false "$(prompt 'redraft it')" "$(skill_call)" "$(bash_call 1)" "$(say $LINKED)"
check "draft that opens with a commit title"                pass  false "$(prompt 'post it')" "$(skill_call)" "$(bash_call 1)" "$(say $TITLED)"
check "code in a fence is still no draft, skill loaded"     block false "$(prompt 'change it')" "$(skill_call)" "$(bash_call 1)" "$(say $SCRIPT)"
check "a linked draft without the drafting skill"           block false "$(prompt 'change it')" "$(bash_call 1)" "$(say $LINKED)"
check "a step far above the end that says tell me which"    pass  false "$(prompt 'walk me through it')" "$(bash_call 1)" "$(say $LONG_STEPS)"
check "an offer after a long step list is still refused"    block false "$(prompt 'walk me through it')" "$(bash_call 1)" "$(say "$LONG_STEPS"$'\n\nWant me to do step 2?')"
check "walk-through with nothing for the user"              pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $NONE_NOW)"
check "the same line with no walk-through asked"            block false "$(prompt 'fix it')" "$(bash_call 1)" "$(say $NONE_NOW)"
check "nothing for the user, own work still undone"         block false "$(prompt $WALK)" "$(bash_call 1)" "$(say $'Nothing for you now: the fix is built, not yet pushed.')"
check "per your call is no offer"                           pass  false "$(prompt 'state it')" "$(say 'The column is required, per your call to settle it first.')"

# A greeting line is a message even with " -- " in it, a link in parentheses is prose, and only a real step list or a
# walk-through's Later list is left out of the offer scan.
DASH=$'For Dana:\n\n```\nHi Dana -- the fix is in\n```'
PAREN=$'For the thread:\n\n```\nthe invite fix is ready for a look (https://example.com/pull/12)\n```'
NUMBERED=$'Your steps so far were all done.\n\nTwo ways forward:\n1. Want me to rebuild it?\n2. Leave it as it is.'
LATER=$'Your steps:\n\n1. **Log in.** The page shows your name.\n\nLater:\n- After the login: let me know when the page loads.'
LATER_BOLD=$'Your steps:\n\n1. **Log in.** The page shows your name.\n\n**Later:**\n\n'"$(for i in 2 3 4 5 6 7; do print -r -- "- After step $i of the review: open the settings page and check that row $i shows the new value there."; done)"$'\n- After the login: let me know when the page loads.'
LATER_ONLY=$'The review is open.\n\nLater:\n- After Dana answers: let me know if she wants changes.\n\nNothing for you now: the review waits on Dana.'
check "greeting draft with a double dash, skill loaded"      pass  false "$(prompt 'draft it')" "$(skill_call)" "$(bash_call 1)" "$(say $DASH)"
if reason_of "$(prompt 'draft it')" "$(skill_call)" "$(say $DASH)" "$(bash_call 1)" "$(say 'Filed.')" | grep -qF "$DRAFT_PREFIX"
then (( verbose )) && print "ok    greeting draft with a double dash above a call is asked again"
else fail=$(( fail + 1 )); print "FAIL  greeting draft with a double dash above a call is asked again"; fi
total=$(( total + 1 ))
check "draft with a link in parentheses"                     pass  false "$(prompt 'post it')" "$(skill_call)" "$(bash_call 1)" "$(say $PAREN)"
check "offers numbered under no step list"                   block false "$(prompt 'fix it')" "$(say $NUMBERED)"
check "walk-through, a Later bullet says let me know when"   pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $LATER)"
check "walk-through, a long bold Later list"                 pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $LATER_BOLD)"
check "walk-through, only a Later list and nothing now"      pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $LATER_ONLY)"
check "an offer after a Later list is still refused"         block false "$(prompt $WALK)" "$(bash_call 1)" "$(say "$LATER"$'\n\nWant me to do step 2?')"
check "a Later list with no walk-through and no steps"       block false "$(prompt 'fix it')" "$(bash_call 1)" "$(say $'Later:\n- let me know if you want the other one too.')"
walk_skill() { call toolu_w Skill '{"skill":"walk-me-through"}'; }
BOLD_NOW=$'Both fixes are in review.\n\n**Nothing for you now:** the review waits on Dana.'
BOLD_NOW2=$'Both fixes are in review.\n\n**Nothing for you now**: the review waits on Dana.'
SHORT_NOW=$'Both fixes are in review.\n\nNothing for you now: Dana\'s review.'
check "walk-through, bold nothing-for-you line"              pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $BOLD_NOW)"
check "walk-through, bold words with the colon outside"      pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $BOLD_NOW2)"
check "walk-through, two words after the colon"              pass  false "$(prompt $WALK)" "$(bash_call 1)" "$(say $SHORT_NOW)"
check "follow-up after the walk-me-through command"          pass  false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'and now')" "$(bash_call 1)" "$(say $NONE_NOW)"
check "follow-up after the walk-me-through skill call"       pass  false "$(prompt 'what now')" "$(walk_skill)" "$(say $NONE_NOW)" "$(prompt 'and now')" "$(bash_call 1)" "$(say $NONE_NOW)"

# say-it-simpler restates an answer: the turn that loaded it ends on the restatement.
simpler_skill() { call toolu_s Skill '{"skill":"say-it-simpler"}'; }
SIMPLE=$'Yes, the import is on plan. Nothing for you to do: it waits on Dana.\n\nLeft out: how the retry is built.'
check "simpler by skill call, ending on Left out"            pass  false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say $SIMPLE)"
SIMPLER_CMD=$'<command-message>say-it-simpler</command-message>\n<command-name>/say-it-simpler</command-name>'
read_call() { call toolu_r$1 $1 '{"file_path":"/tmp/x"}'; }
check "simpler typed as a command, after a read"             pass  false "$(prompt $SIMPLER_CMD)" "$(read_call Read)" "$(say $SIMPLE)"
check "the same reply with no simpler skill"                 block false "$(prompt 'SIMPLER')" "$(bash_call 1)" "$(say $SIMPLE)"
check "simpler with a prose offer is still refused"          block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say "$SIMPLE"$'\n\nWant me to run it?')"
check "simpler, then an edit, is not a restatement"          block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(call toolu_e Edit '{"file_path":"/tmp/x"}')" "$(say $SIMPLE)"
check "simpler after reads and searches"                     pass  false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(read_call Read)" "$(read_call Grep)" "$(read_call Glob)" "$(say $SIMPLE)"
check "simpler restating a status with something still open" pass  false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say 'On plan. Two imports are still open, both waiting on Dana.')"
check "simpler after shell work that left a push undone"     block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(bash_call 1)" "$(say 'Committed. The push is left for later.')"
check "a build turn that loads the simpler skill itself"     block false "$(prompt 'build it')" "$(bash_call 1)" "$(simpler_skill)" "$(say $SIMPLE)"
check "simpler that promises the next piece of work"         block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say 'The parser is in. Next, I will split the file.')"
check "simpler typed as a command, then shell work"          block false "$(prompt $SIMPLER_CMD)" "$(bash_call 1)" "$(say $SIMPLE)"
LATER_OFFER=$'The branch is ready.\n\nLater:\n- Want me to merge it now?'
check "follow-up of a walk-through, an offer under Later"    block false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'and the merge')" "$(say $LATER_OFFER)"
check "follow-up of a walk-through, an edit then nothing now" block false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'fix it')" "$(call toolu_e Edit '{"file_path":"/tmp/x"}')" "$(say $NONE_NOW)"
check "follow-up of a walk-through, a write then nothing now" block false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'fix it')" "$(call toolu_e Write '{"file_path":"/tmp/x"}')" "$(say $NONE_NOW)"
check "follow-up of a walk-through, a read then nothing now" pass  false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'and now')" "$(call toolu_r Read '{"file_path":"/tmp/x"}')" "$(say $NONE_NOW)"
check "follow-up of a walk-through, a Later list, nothing now" pass false "$(prompt $WALK)" "$(say $NONE_NOW)" "$(prompt 'and later')" "$(say $LATER_ONLY)"
# A long Later list must not take the hook past the 15 s settings.json gives it: a killed hook passes unchecked.
LATER_HUGE=$'Your steps:\n\n1. **Log in.** The page shows your name.\n\nLater:\n'"$(for i in {1..1500}; do print -r -- "- After step $i of the review: open the settings page and check that row $i shows the new value."; done)"
long_list() {  # name want reply
  local t=$work/$total.jsonl got=pass from=$SECONDS out
  print -rl -- "$(prompt $WALK)" "$(bash_call 1)" > $t; total=$(( total + 1 ))
  out=$(jq -cn --arg p $t --arg l "$3" '{session_id: "s", transcript_path: $p, stop_hook_active: false, last_assistant_message: $l}' \
    | HOOK_STATE_DIR=$work NOTIFY_CMD=/usr/bin/true $HOOK)
  [[ $(print -r -- "$out" | jq -r '.decision // empty' 2>/dev/null) == block ]] && got=block
  if [[ $got == $2 ]] && (( SECONDS - from < 15 )); then (( verbose )) && print "ok    $1"
  else fail=$(( fail + 1 )); print "FAIL  $1: want $2 got $got in $(( SECONDS - from )) s"; fi
}
long_list "1500 Later bullets are blanked in time"            pass  "$LATER_HUGE"
long_list "an offer after 1500 Later bullets is still seen"   block "$LATER_HUGE"$'\n\nWant me to do step 2?'

# A close checked against exact facts: real repositories, the real facts script. Each case has its own log.
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
G=(git -c user.name=t -c user.email=t@t -c init.defaultBranch=main -c commit.gpgsign=false)
mkrepo() {  # name [remote-url]: a repository with one committed file
  local r=$work/repos/$1; mkdir -p $r; $G -C $r init -q; print a > $r/base.txt
  $G -C $r add base.txt; $G -C $r commit -qm base; [[ -n ${2:-} ]] && $G -C $r remote add origin $2; print -r -- ${r:A}
}
wrote() {  # id path: the Write call that made the file, and the file
  print -r -- hi > $2
  print -r -- "$(call toolu_w$1 Write "$(jq -cn --arg p $2 '{file_path: $p, content: "hi"}')")"$'\n'"$(result toolu_w$1 'File created')"
}
check_last_close() {  # name want log-name reply transcript-lines...: the closing line is read from the payload
  local name=$1 want=$2 log=$work/close-$3.jsonl reply=$4; shift 4
  SESSION_FACTS=$HERE/../../scripts/collect-session-facts.py CLOSE_CHECK_LOG=$log check_last "$name" $want $reply "$@"
}
logged() {  # name log-name count
  wait
  total=$(( total + 1 ))
  local n=0; [[ -r $work/close-$2.jsonl ]] && n=$(wc -l < $work/close-$2.jsonl)
  if (( n == $3 )); then (( verbose )) && print "ok    $1"
  else fail=$(( fail + 1 )); print "FAIL  $1: $n records in the log, want $3"; fi
}
CLOSE='Nothing left: the file is written.'
export CLOSE_CHECK_ACCOUNT=Own-Account
ask_close=( "$(prompt 'write it')" )

R=$(mkrepo local); DIRTY=( $ask_close "$(wrote 1 $R/new.txt)" )
check_last_close "log only: own uncommitted file passes"       pass  log "$CLOSE" $DIRTY
logged "log only: and is recorded" log 1
CLOSE_CHECK=refuse check_last_close "own uncommitted file, no remote: refused" block once "$CLOSE" $DIRTY
wait  # the second run reads what the first one logged
CLOSE_CHECK=refuse check_last_close "the same paths a second time pass"       pass  once "$CLOSE" $DIRTY
logged "and are recorded once" once 1
CLOSE_CHECK=refuse check_last_close "a Done and Open close is checked too"    block done 'Done: the file is written. Open: the release.' $DIRTY
CLOSE_CHECK=refuse check_last_close "a Done and Open close on two lines too"  block done-two $'Done: the file is written.\nOpen items: the release.' $DIRTY
CLOSE_CHECK=refuse check_last_close "the reply says it is uncommitted"        pass  said $'new.txt stays uncommitted until Dana has read it.\n\n'"$CLOSE" $DIRTY
CLOSE_CHECK=refuse check_last_close "the closing line names the file"         pass  named 'Nothing left: the file is written; new.txt stays as a scratch copy.' $DIRTY
CLOSE_CHECK=refuse check_last_close "a name in the body alone excuses nothing" block body $'new.txt is written.\n\n'"$CLOSE" $DIRTY
CLOSE_CHECK=refuse check_last_close "a close with steps under it is checked"   block steps "$CLOSE"$'\n\nYour steps:\n1. Open the app.' $DIRTY
CLOSE_CHECK=refuse check_last_close "a step names the file"                    pass  step-named "$CLOSE"$'\n\nYour steps:\n1. Read new.txt.' $DIRTY
CLOSE_CHECK=refuse check_last_close "\"nothing uncommitted\" excuses nothing"  block claim $'There is nothing uncommitted.\n\n'"$CLOSE" $DIRTY
CLOSE_CHECK=refuse check_last_close "no closing line: not checked"            pass  none 'ok' "$(prompt 'write it')" "$(wrote 1 $R/new.txt)" "$(prompt 'say ok')"
logged "and nothing recorded" none 0
R=$(mkrepo stranger); MINE=$(wrote 4 $R/mine.txt); $G -C $R add mine.txt; $G -C $R commit -qm mine; print hi > $R/theirs.txt
CLOSE_CHECK=refuse check_last_close "a file this session did not write"       pass  stranger "$CLOSE" $ask_close "$MINE"
R=$(mkrepo foreign https://github.com/someone-else/x.git)
CLOSE_CHECK=refuse check_last_close "another account's repository"            pass  foreign "$CLOSE" $ask_close "$(wrote 2 $R/new.txt)"
R=$(mkrepo owned git@github.com:own-account/x.git)
CLOSE_CHECK=refuse check_last_close "the owner's repository, by account"      block owned "$CLOSE" $ask_close "$(wrote 3 $R/new.txt)"
wait  # the case above reads this repository
print more >> $R/base.txt; $G -C $R commit -qam more; H=$($G -C $R rev-parse --short=7 HEAD); $G -C $R status --porcelain >/dev/null
COMMITTED=( $ask_close "$(call toolu_c Bash "{\"command\":\"git -C $R commit -am more\"}")" "$(result toolu_c "[main $H] more")" )
CLOSE_CHECK=refuse check_last_close "own commit not pushed"                   block unpushed "$CLOSE" $COMMITTED
CLOSE_CHECK=refuse check_last_close "the reply says it is not pushed"         pass  unpushed-said $'The commit is not pushed, the remote is down.\n\n'"$CLOSE" $COMMITTED
print -r -- $'#!/bin/zsh\nexit 1' > $work/broken-facts && chmod +x $work/broken-facts
SESSION_FACTS=$work/broken-facts CLOSE_CHECK=refuse check_last "the facts script fails: passes" pass "$CLOSE" $DIRTY

# The two closing forms together: steps may follow a "Done: ... Open: ..." line, a walk-through has no closing line, and a
# restatement is held to the same rules for what follows "Open:".
DONE_STEPS=$'Done: the fix is in. Open: the release waits on Dana.\n\nYour steps:\n\n1. **Log in.** Tell me which name the page shows.'
check "steps under a Done and Open line"                     pass  false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $DONE_STEPS)"
check "an offer after Open with steps below"                 block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $'Done: the fix is in. Open: the deploy; want me to run it now?\n\nYour steps:\n\n1. **Log in.** The page shows your name.')"
CLOSE_CHECK=refuse check_last_close "walk-through, nothing now: no closing line to check" pass walk "$NONE_NOW" "$(prompt 'write it')" "$(wrote 9 $work/repos/local/walk.txt)" "$(prompt $WALK)" "$(bash_call 1)"
logged "and nothing recorded for the walk-through" walk 0
check "simpler, an offer after Open is refused"              block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say 'Done: the fix is in. Open: the deploy; want me to run it now?')"
check "simpler restating a Done and Open line"               pass  false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say 'Done: the fix is in. Open: two imports are still open, both waiting on Dana.')"
check "simpler, own work promised after Open"                block false "$(prompt 'SIMPLER')" "$(simpler_skill)" "$(say 'Done: the fix is in. Open: the changelog; I will write it next.')"

# An Open item that names what it waits on, or speaks of another person's decision or reply, is no offer and no parked work.
open_case() {  # name want what-follows-Open
  check "Open: $1" $2 false "$(prompt 'commit it')" "$(bash_call 1)" "$(say "Done: the fix is in. Open: $3")"
}
open_case "another person's decision"       pass "the rename; the decision is Dana's."
open_case "a reply expected from others"    pass "the sign-off, expected in the next reply from legal."
open_case "another person has to say which" pass "Dana should tell me which region the importer serves."
open_case "my work once someone confirms"   pass "the migration, which I will do once Dana confirms."
open_case "my work waiting on someone"      pass "the importer, which I have not tested yet, waiting on Dana's sample file."
open_case "my work after a named event"     pass "the changelog; I will write it after the release is tagged."
open_case "one item waits, the next does not" block "the release waits on Dana; I will write the note next."
open_case "when I get to it is no wait"     block "the changelog; I will write it when I can."
open_case "a promise of my next message"    block "the two questions, which come in my next message."
check "the decision posed above the closing line" block false "$(prompt 'commit it')" "$(bash_call 1)" "$(say $'The decision is whether to ship today.\n\nDone: the fix is in. Open: the release.')"
CLOSE_CHECK=refuse check_last_close "\"Uncommitted: none\" excuses nothing"  block none-colon $'Uncommitted: none.\n\n'"$CLOSE" $ask_close "$(wrote 11 $work/repos/local/none.txt)"
CLOSE_CHECK=refuse check_last_close "a bold \"Not pushed:\" none excuses nothing" block none-bold $'**Not pushed:** nothing\n\n'"$CLOSE" $ask_close "$(wrote 12 $work/repos/local/bold.txt)"
CLOSE_CHECK=refuse check_last_close "not pushed, with its reason, is said"      pass none-reason $'Not pushed: no remote answers.\n\n'"$CLOSE" $ask_close "$(wrote 13 $work/repos/local/reason.txt)"

# Real tails: cut the recorded transcript at the last line of the turn and run the hook on it.
if [[ -r $REAL ]]; then
  while IFS=$'\t' read -r sid last want name; do
    [[ -z $sid || $sid == \#* ]] && continue
    src=( ${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects/*/$sid.jsonl(N) )
    if (( ! $#src )); then skipped=$(( skipped + 1 )); continue; fi
    t=$work/real-$total.jsonl
    head -n $last $src[1] > $t
    run_case "real: $name" $want false $t
  done < $REAL
fi

wait
for n in $judged; do
  verdict="FAIL  case $n left no verdict"
  [[ -s $work/verdicts/$n ]] && verdict=$(<$work/verdicts/$n)
  if [[ $verdict == ok* ]]; then (( verbose )) && print -r -- "$verdict"
  else fail=$(( fail + 1 )); print -r -- "$verdict"; fi
done

(( verbose || fail )) && print
print "$(( total - fail ))/$total passed$( (( skipped )) && print ", $skipped real cases skipped (transcript not on this machine)")"
(( fail == 0 ))
