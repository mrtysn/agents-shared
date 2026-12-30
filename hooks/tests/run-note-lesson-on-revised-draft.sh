#!/bin/zsh
# DESC: Run note-lesson-on-revised-draft.sh against built transcripts and check block or pass for each case
#
# Each case writes a small transcript (typed prompts and assistant rows) and feeds the hook a Stop payload
# pointing at it. -v prints every case, not just failures.
set -uo pipefail

HERE=${0:A:h}
HOOK=$HERE/../note-lesson-on-revised-draft.sh
verbose=0
[[ ${1:-} == -v ]] && verbose=1

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
fail=0
total=0

row() {  # type json-content
  jq -cn --arg t $1 --argjson c "$2" '{parentUuid: null, isSidechain: false, uuid: "u", timestamp: "2026-11-12T05:00:00.000Z",
    userType: "external", entrypoint: "cli", cwd: "/tmp/draft-fixture", sessionId: "00000000-0000-4000-8000-000000000003",
    version: "2.1.292", type: $t} + (if $t == "user" then {origin: {kind: "human"}} else {} end)
    + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
say() { row assistant "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
feedback() {  # text: a Stop hook's feedback row, as Claude Code writes it
  row user "$(jq -cn --arg x "Stop hook feedback:"$'\n'"$1" '[{type: "text", text: $x}]')" | jq -c 'del(.origin) + {isMeta: true}'
}
call() {  # id tool
  row assistant "$(jq -cn --arg i $1 --arg n $2 '[{type: "tool_use", id: $i, name: $n, input: {}}]')"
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

DISCORD=$'Draft:\n\n```\nHello all,\n\nWe re-ordered the priorities.\n```'
DISCORD2=$'Revised:\n\n```\nHello all,\n\nThe image shows the new order.\n```'
MENTION=$'```\n@Ege thanks for the builds, could you add me to the repositories?\n```'
EMAIL=$'```\nHi Alex,\n\nThursday works.\n\nBest,\nSam\n```'
TURKISH=$'```\nEge selamlar nasılsın?\n\nBir şey sormak istedim.\n```'
EMAIL2=$'```\nHi Alex,\n\nThursday is fine.\n```'
MENTION2=$'```\n@Ege please add me to the repositories\n```'
TURKISH2=$'```\nEge selamlar, bir sorum olacaktı.\n```'
DECORATOR=$'```\n@app.route("/health")\ndef health(): return "ok"\n```'
JAVA=$'```\n@Override public String toString() { return name; }\n```'
CODE=$'```\nhi = 1\n```'

check "discord draft revised after a prompt"        block false "$(prompt 'reply to them')" "$(say $DISCORD)" "$(prompt 'no need to say that')" "$(say $DISCORD2)"
check "email draft revised"                         block false "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'shorter')" "$(say $EMAIL2)"
check "mention draft revised"                       block false "$(prompt 'ask ege')" "$(say $MENTION)" "$(prompt 'why tag him')" "$(say $MENTION2)"
check "turkish dm revised"                          block false "$(prompt 'draft in turkish')" "$(say $TURKISH)" "$(prompt 'no circumflex')" "$(say $TURKISH2)"
check "draft shown again unchanged"                 pass  false "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'is it ok to send')" "$(say $EMAIL)"
RECORD=$(row assistant "$(jq -cn '[{type: "tool_use", id: "r1", name: "Edit", input: {file_path: "/x/skills/message-style-personal/SKILL.md"}}]')")
check "lesson already written in this turn"         pass  false "$(prompt 'reply')" "$(say $DISCORD)" "$(prompt 'shorter')" "$RECORD" "$(say $DISCORD2)"
check "first draft only"                            pass  false "$(prompt 'reply to them')" "$(say $DISCORD)"
check "draft, then a non-draft reply"               pass  false "$(prompt 'reply')" "$(say $DISCORD)" "$(prompt 'thanks')" "$(say 'Filed.')"
check "draft two prompts back, not the last turn"   pass  false "$(prompt 'reply')" "$(say $DISCORD)" "$(prompt 'file it')" "$(say 'Filed.')" "$(prompt 'next')" "$(say $DISCORD2)"
check "decorator code blocks are not messages"      pass  false "$(prompt 'fix')" "$(say $DECORATOR)" "$(prompt 'again')" "$(say $DECORATOR)"
check "java annotation is not a message"            pass  false "$(prompt 'fix')" "$(say $JAVA)" "$(prompt 'again')" "$(say $JAVA)"
check "ordinary code is not a message"              pass  false "$(prompt 'fix')" "$(say $CODE)" "$(prompt 'again')" "$(say $CODE)"
check "already continuing (stop_hook_active)"       pass  true  "$(prompt 'reply')" "$(say $DISCORD)" "$(prompt 'shorter')" "$(say $DISCORD2)"
check "missing transcript"                          pass  false

LESSON='This reply revises a message the user sends. Record the lesson.'
BURIED='A message draft you wrote earlier in this turn now sits above tool calls, where the user does not read it.'
check "draft buried under calls a stop hook asked for"   block true  "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(call t1 Edit)" "$(say 'Lesson recorded.')"
check "buried draft, no text after the calls"            block true  "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(call t1 Edit)"
check "draft repeated as the last text"                  pass  true  "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(call t1 Edit)" "$(say $EMAIL)"
check "buried draft already refused once this turn"      pass  true  "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(call t1 Edit)" "$(feedback $BURIED)" "$(say 'Lesson recorded.')"
check "feedback with no tool call after it"              pass  true  "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(say 'Nothing left: sent.')"
check "calls before the draft, no feedback"              pass  false "$(prompt 'draft it')" "$(call t1 Bash)" "$(say $EMAIL)"
QUEUED=$(row user "$(jq -cn '[{type: "text", text: "still waiting for the message"}]')" | jq -c 'del(.origin)')
check "a typed mid-turn message, then the draft delivered last"  pass true "$(prompt 'finish it')" "$(say $EMAIL)" "$(feedback $LESSON)" "$(call t1 Edit)" "$QUEUED" "$(say $EMAIL)" "$(call t2 Bash)" "$(say 'Built.')"
check "code block buried is not a message"               pass  true  "$(prompt 'fix')" "$(say $CODE)" "$(feedback $LESSON)" "$(call t1 Edit)" "$(say 'Done.')"

# Drafting skill and queued rows (2026-12-06): a status line after drafts, a sub-agent notice that is not the user's
# message, a draft of plain prose only the skill recognizes, and a final text that repeats every draft.
skillcall() { row assistant "$(jq -cn '[{type: "tool_use", id: "tsk", name: "Skill", input: {skill: "draft-message-for-user"}}]')"; }
queued() { jq -cn --arg x "$1" '{type: "queue-operation", operation: "enqueue", timestamp: "2026-11-12T05:01:00.000Z",
    sessionId: "00000000-0000-4000-8000-000000000003", content: $x}'; }
OFFER=$'Your reply ends by offering work or posing a choice in prose ("want me to"). Call AskUserQuestion now.'
PROSE=$'```\nSounds good, Tuesday morning works better for me.\n```'
ALEX=$'```\nHi Alex,\n\nThursday works.\n```'
SAM=$'```\nHi Sam,\n\nFriday is better for the review.\n```'
BOTH="$ALEX"$'\n\n'"$SAM"
check "draft, offer-style feedback, status text after, no call" pass  true  "$(prompt 'draft two replies')" "$(say $EMAIL)" "$(feedback $OFFER)" "$(say 'Both drafts are written.')"
check "drafts, feedback, empty queued row, calls, one of two"   block true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(queued '')" "$(call t1 Bash)" "$(say "Here is the first:"$'\n\n'"$ALEX"$'\n\nThe second waits.')"
check "drafts, feedback, task notice row, calls, status only"   block true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(feedback $OFFER)" "$(queued '<task-notification>done</task-notification>')" "$(call t1 Bash)" "$(say 'Filed.')"
check "typed queued row after the draft resets what was seen"   pass  true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(feedback $OFFER)" "$(queued 'where is it?')" "$(call t1 Bash)" "$(say 'Filed.')"
check "prose draft, skill loaded, buried"                       block true  "$(prompt 'draft it')" "$(skillcall)" "$(say $PROSE)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
styleskill() { row assistant "$(jq -cn '[{type: "tool_use", id: "tss", name: "Skill", input: {skill: "message-style-example"}}]')"; }
check "prose draft, a style skill loaded alone, buried"         block true  "$(prompt 'draft it')" "$(styleskill)" "$(say $PROSE)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
check "prose draft, no skill, not a draft"                      pass  true  "$(prompt 'draft it')" "$(say $PROSE)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
check "shell command block is not a draft, skill loaded"        pass  true  "$(prompt 'run it')" "$(skillcall)" "$(say $'```\ncd /x && make all the tests now\n```')" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Built.')"
check "all drafts repeated together as the last text, after calls" pass true "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say "Both:"$'\n\n'"$BOTH")"
check "all drafts as the last text, no call between"            pass  true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(say "Both:"$'\n\n'"$BOTH")"
check "all drafts last, then a Nothing left line"               pass  true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(say "$BOTH"$'\n\nNothing left: both replies are drafted above.')"
check "all drafts last, then a Nothing left line and a status"  pass  true  "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(say "$BOTH"$'\n\nNothing left: both drafted.\n\nThe price check is still running.')"
check "final holds all drafts but ends on a status line"        pass  true "$(prompt 'draft two replies')" "$(say $ALEX)" "$(say $SAM)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say "$BOTH"$'\n\nFiled.')"
# The payload's last_assistant_message is the final text when the transcript lags.
payload_case() {  # name want last-assistant-message transcript-lines...
  local name=$1 want=$2 last=$3; shift 3
  local t=$work/$total.jsonl got=pass
  print -rl -- "$@" > $t
  total=$(( total + 1 ))
  [[ $(jq -cn --arg p $t --arg l "$last" '{transcript_path: $p, stop_hook_active: true, last_assistant_message: $l}' | $HOOK | jq -r '.decision // empty') == block ]] && got=block
  if [[ $got == $want ]]; then (( verbose )) && print "ok    $name"
  else fail=$(( fail + 1 )); print "FAIL  $name: want $want got $got"; fi
}
payload_case "payload final: status line after the drafts"  block "Filed." "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)"
payload_case "payload final: the draft repeated last"       pass  "$ALEX" "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)"

reason_has() {  # name phrase transcript-lines...
  local name=$1 phrase=$2; shift 2
  local t=$work/$total.jsonl
  print -rl -- "$@" > $t
  total=$(( total + 1 ))
  if jq -cn --arg p $t '{transcript_path: $p, stop_hook_active: false}' | $HOOK | jq -r '.reason // empty' | grep -qF -- "$phrase"
  then (( verbose )) && print "ok    $name"
  else fail=$(( fail + 1 )); print "FAIL  $name: reason lacks \"$phrase\""; fi
}
reason_has "lesson reason ties the repeat to tool calls"  "If recording the lesson took tool calls, the draft is now collapsed above them: end the turn by repeating the revised draft in full" "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'shorter')" "$(say $EMAIL2)"
reason_has "lesson reason says not to re-send when no lesson" "it is still on screen; do not send it again" "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'shorter')" "$(say $EMAIL2)"
reason_has "lesson reason covers a correction with nowhere to record it" "nothing listed holds lessons for this reader" "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'shorter')" "$(say $EMAIL2)"
check "no lesson: one line after the lesson refusal"     pass  true  "$(prompt 'draft it')" "$(say $EMAIL)" "$(prompt 'add a wave')" "$(say $EMAIL2)" "$(feedback $LESSON)" "$(say 'No lesson applies: that was a style choice for this message.')"
reason_has "buried reason says to repeat the drafts above calls" "Repeat every draft that has a tool call after it, in full, each in its own fenced block, in your final reply" "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
reason_has "buried reason says open work resumes before the drafts" "first start it in the background or arm a ScheduleWakeup so it resumes, then write the final reply" "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
# 2026-12-19: a draft is hidden only by a tool call after it; text after it with no call between leaves it on screen.
check "draft, feedback, a short note, no tool call"             pass  true  "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(say 'I kept it to two lines.')"
check "draft, feedback, a tool call, final text without it"     block true  "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'I kept it to two lines.')"
check "draft as the last block after feedback, no call"         pass  true  "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(say $ALEX)"
check "draft repeated after the last call, then a note"         pass  true  "$(prompt 'draft it')" "$(say $ALEX)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say $ALEX)" "$(say 'That is the reply.')"

# A linked draft is a draft, a turn that carried the prompt note is not asked again, and "--prompt" prints the note
# only after a reply that held a draft, in a session with a drafting skill.
LINKED=$'```\n[the invite fix](https://example.com/pull/12) is ready, could you take a look\n```'
LINKED2=$'```\n[the invite fix](https://example.com/pull/12) is ready for a look when you have time\n```'
NOTE=$(jq -cn '{type: "attachment", uuid: "h", timestamp: "2026-11-12T05:00:01.000Z", sessionId: "00000000-0000-4000-8000-000000000003", attachment: {type: "hook_additional_context", hookEvent: "UserPromptSubmit", content: ["Your last reply held a message draft. If this prompt corrects it, record it first."]}}')
check "linked draft revised, no note shown"              block false "$(prompt 'draft it')" "$(skillcall)" "$(say $LINKED)" "$(prompt 'softer')" "$(say $LINKED2)"
check "linked draft revised after the note was shown"    pass  false "$(prompt 'draft it')" "$(skillcall)" "$(say $LINKED)" "$(prompt 'softer')" "$NOTE" "$(say $LINKED2)"
prompt_mode() {  # name want(note|none) transcript-lines...
  local name=$1 want=$2 got=none t=$work/$total.jsonl; shift 2
  print -rl -- "$@" > $t; total=$(( total + 1 ))
  [[ $(jq -cn --arg p $t '{transcript_path: $p, prompt: "softer"}' | $HOOK --prompt) == "Your last reply held a message draft."* ]] && got=note
  if [[ $got == $want ]]; then (( verbose )) && print "ok    $name"; else fail=$(( fail + 1 )); print "FAIL  $name: want $want got $got"; fi
}
prompt_mode "prompt after a draft"                       note "$(prompt 'draft it')" "$(skillcall)" "$(say $LINKED)"
prompt_mode "prompt after a draft, prompt already saved" note "$(prompt 'draft it')" "$(skillcall)" "$(say $LINKED)" "$(prompt 'softer')"
prompt_mode "prompt after a reply with no draft"         none "$(prompt 'draft it')" "$(skillcall)" "$(say $LINKED)" "$(prompt 'file it')" "$(say 'Filed.')"
prompt_mode "a draft with no drafting skill loaded"      none "$(prompt 'draft it')" "$(say $EMAIL)"

DASH=$'```\nHi Dana -- the fix is in\n```'
DASH2=$'```\nHi Dana -- the fix landed\n```'
PAREN=$'```\nthe invite fix is ready for a look (https://example.com/pull/12)\n```'
PAREN2=$'```\nthe invite fix can be looked at now (https://example.com/pull/12)\n```'
check "greeting draft with a double dash revised"        block false "$(prompt 'draft it')" "$(say $DASH)" "$(prompt 'softer')" "$(say $DASH2)"
check "greeting draft with a double dash buried"         block true  "$(prompt 'draft it')" "$(say $DASH)" "$(feedback $OFFER)" "$(call t1 Bash)" "$(say 'Filed.')"
check "draft with a link in parentheses revised"         block false "$(prompt 'draft it')" "$(skillcall)" "$(say $PAREN)" "$(prompt 'softer')" "$(say $PAREN2)"

(( verbose || fail )) && print
print "$(( total - fail ))/$total passed"
(( fail == 0 ))
