#!/bin/bash
# DESC: Run the refuse-requested-content-before-tool-call PreToolUse hook against fake transcripts
#
# Each case writes a small transcript, feeds the hook a PreToolUse payload that names it, and compares the exit
# code (0 = allowed, 2 = refused). The once-per-turn marker lives in a temp XDG_CACHE_HOME; nothing in ~/.claude
# or ~/.cache is touched.
#
# Bash, not zsh, to match the hook under test.

set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../refuse-requested-content-before-tool-call.sh"

VERBOSE=0
while [ $# -gt 0 ]; do
    case "$1" in
        -v|--verbose) VERBOSE=1; shift ;;
        -h|--help) echo "usage: run-refuse-requested-content-before-tool-call.sh [-v]"; exit 0 ;;
        *) echo "unknown argument '$1'" >&2; exit 1 ;;
    esac
done

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export XDG_CACHE_HOME="$TMP/cache"
export REFUSE_REREAD_SLEEP=0.2   # the re-read pause before a refusal; 1 second in use
export REFUSE_RETRY_SLEEP=0      # the pause before reading again for text still being written; 1 second in use

row() {  # type json-content [origin-kind] [time]
    jq -cn --arg t "$1" --argjson c "$2" --arg o "${3:-human}" --arg ts "${4:-2026-11-10T10:00:00.000Z}" \
        '{parentUuid: null, isSidechain: false, uuid: "u", timestamp: $ts, userType: "external", entrypoint: "cli",
          cwd: "/tmp/fixture", sessionId: "00000000-0000-4000-8000-000000000009", version: "2.1.299", type: $t}
         + (if $t == "user" then {origin: {kind: $o}} else {} end) + {message: {role: $t, content: $c}}'
}
prompt() { row user "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')" human "${2:-2026-11-10T10:00:00.000Z}"; }
say()    { row assistant "$(jq -cn --arg x "$1" '[{type: "text", text: $x}]')"; }
think()  { row assistant "$(jq -cn --arg x "$1" '[{type: "thinking", thinking: $x, signature: "CAQS8xMKEQgTGAI4AUIJbmFycmF0aW9uEgxhRS89"}]')"; }
reason() { row assistant "$(jq -cn --arg x "$1" '[{type: "thinking", thinking: $x, signature: "CAQSzAkKEAgTGAI4AUIIdGhpbmtpbmcSDJ7Uli9e"}]')"; }
call()   { row assistant "$(jq -cn --arg i "$1" --arg n "$2" --argjson in "$3" '[{type: "tool_use", id: $i, name: $n, input: $in}]')"; }
result() { row user "$(jq -cn --arg i "$1" --arg x "$2" '[{type: "tool_result", tool_use_id: $i, content: $x}]')"; }
ask()    { call "$1" AskUserQuestion '{"questions":[{"question":"Next?","header":"Next","options":[{"label":"Go"},{"label":"Stop here"}]}]}'; }

CONTENT=$'Here are the names I suggested, oldest first: Aster, Birch, Cedar, Dune, Ember, Fable.'
LIST=$'- Aster\n- Birch'

total=0
failed=0

mk() { local f="$TMP/$1.jsonl"; shift; { for line in "$@"; do printf '%s\n' "$line"; done; } > "$f"; printf '%s' "$f"; }

# check NAME WANT TOOL TRANSCRIPT [SESSION] [KIND] [COMMAND]: each case gets its own session id so markers never collide.
# KIND (show, draft, work, question, either or impatient) says which refusal message a refusal must carry; COMMAND is a Bash call's command.
check() {
    local name=$1 want=$2 tool=$3 file=$4 session=${5:-case-$total} kind=${6:-show} cmd=${7:-} payload got=0 err remedy
    payload=$(jq -cn --arg t "$tool" --arg f "$file" --arg s "$session" --arg c "$cmd" --arg id "${TID:-}" '{tool_name:$t, session_id:$s, transcript_path:$f, tool_input:(if $c == "" then {} else {command:$c} end)} + (if $id == "" then {} else {tool_use_id:$id} end)')
    err=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    if [ "$got" = "$want" ]; then
        [ "$VERBOSE" = 1 ] && printf 'ok    %s\n' "$name"
        remedy='End this turn with the content as plain text and no tool call'
        [ "$kind" = draft ] && remedy='End this turn with the draft as the last text and no tool call'
        [ "$kind" = draft ] && [ "$tool" = AskUserQuestion ] && remedy='move it into the question'
        [ "$kind" = work ] && remedy='Deliver the requested content as text first'
        [ "$kind" = question ] && remedy='Reply to it in text first'
        [ "$kind" = impatient ] && remedy='the user asked a question. Answer it in text and end the turn'
        [ "$kind" = either ] && remedy='End this turn with your answer as plain text and no tool call'
        if [ "$want" = 2 ] && ! printf '%s' "$err" | grep -q "$remedy"; then
            failed=$((failed + 1)); printf 'FAIL  %s: refusal gives no remedy\n' "$name"
        fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: want exit %s, got %s\n' "$name" "$want" "$got"
    fi
}

f=$(mk list-ask "$(prompt 'list me all the names you suggested chronologically')" "$(say "$CONTENT")" "$(ask q1)")
check 'list prompt + text + AskUserQuestion refuses' 2 AskUserQuestion "$f" s-once
check 'second attempt in the same turn allows' 0 AskUserQuestion "$f" s-once
check 'another session, same transcript, refuses again' 2 AskUserQuestion "$f" s-other

f=$(mk skill "$(prompt 'give me the text already')" "$(say "$CONTENT")" "$(call t1 Skill '{"skill":"outstanding"}')")
check 'text + Skill refuses' 2 Skill "$f"
f=$(mk agent "$(prompt 'show me the plan')" "$(say "$CONTENT")" "$(call t1 Agent '{"description":"d","prompt":"p"}')")
check 'text + Agent refuses' 2 Agent "$f"
f=$(mk sendmsg "$(prompt 'repeat it for us')" "$(say "$CONTENT")" "$(call t1 SendMessage '{"to":"a","message":"m"}')")
check 'text + SendMessage refuses' 2 SendMessage "$f"
f=$(mk bash "$(prompt 'list me the names')" "$(say "$CONTENT")" "$(call t1 Bash '{"command":"ls"}')")
check 'text + Bash is not this hook'"'"'s tool' 0 Bash "$f"
check 'Read is not this hook'"'"'s tool' 0 Read "$f"

f=$(mk no-text "$(prompt 'list me all the names')" "$(ask q1)")
check 'no text before the call allows' 0 AskUserQuestion "$f"
f=$(mk short-text "$(prompt 'list me all the names')" "$(say 'Looking.')" "$(ask q1)")
check 'a short note before the call allows' 0 AskUserQuestion "$f"
f=$(mk short-list "$(prompt 'list me all the names')" "$(say "$LIST")" "$(ask q1)")
check 'a short list before the call refuses' 2 AskUserQuestion "$f"
f=$(mk table "$(prompt 'what is in the table?')" "$(say $'| a | b |\n|---|---|')" "$(ask q1)")
check 'a table before the call refuses' 2 AskUserQuestion "$f"

f=$(mk capability "$(prompt $'can the sessions app show a list of these and allow me to edit/add/remove?\nor maybe the other app\neither or?')" "$(say "$CONTENT")" "$(ask q1)")
check 'a capability question that says "show a list of these and allow me" allows' 0 AskUserQuestion "$f"
f=$(mk plain "$(prompt 'fix the build')" "$(say "$CONTENT")" "$(ask q1)")
check 'prompt that asks for no content allows' 0 AskUserQuestion "$f"
f=$(mk where "$(prompt 'where is the config file?')" "$(say "$CONTENT")" "$(ask q1)")
check '"where is" prompt refuses' 2 AskUserQuestion "$f"
f=$(mk why "$(prompt 'why would web-fetch get an exemption')" "$(say "$CONTENT")" "$(ask q1)")
check '"why" prompt refuses a question after the answer' 2 AskUserQuestion "$f"
f=$(mk explain "$(prompt 'explain the third item')" "$(say "$CONTENT")" "$(ask q1)")
check '"explain" prompt refuses a question after the answer' 2 AskUserQuestion "$f"
f=$(mk imagewhy "$(prompt $'[Image #5] [Image #6]\nwhy is that window red')" "$(say "$CONTENT")" "$(ask q1)")
check '"why" after pasted images refuses a question after the answer' 2 AskUserQuestion "$f"
f=$(mk midwhy "$(prompt 'fix the build, and why not')" "$(say "$CONTENT")" "$(ask q1)")
check '"why" mid-prompt allows' 0 AskUserQuestion "$f"
f=$(mk allthe "$(prompt 'check all the logs')" "$(say "$CONTENT")" "$(ask q1)")
check '"all the" prompt refuses' 2 AskUserQuestion "$f"
f=$(mk word-boundary "$(prompt 'the playlist is listed in a spreadsheet')" "$(say "$CONTENT")" "$(ask q1)")
check 'word boundaries: "playlist", "listed", "spreadsheet" allow' 0 AskUserQuestion "$f"
f=$(mk slash "$(prompt $'<command-message>be-literal</command-message>\n<command-name>/be-literal</command-name>\n<command-args>list me them in a table</command-args>')" "$(say "$CONTENT")" "$(ask q1)")
check 'slash-command args count' 2 AskUserQuestion "$f"

f=$(mk interrupted "$(prompt 'list me all the names' 2026-11-10T10:00:00.000Z)" "$(say "$CONTENT")" "$(prompt '[Request interrupted by user]' 2026-11-10T10:01:00.000Z)" "$(say "$CONTENT")" "$(ask q1)")
check 'interrupted-request marker as last prompt allows' 0 AskUserQuestion "$f"

# Content delivered, then a question that was answered, then another call: the first call already had its turn.
f=$(mk second-call "$(prompt 'list me all the names')" "$(say "$CONTENT")" "$(ask q1)" "$(result q1 'Your questions have been answered: "Next?"="Go"')" "$(call t2 Skill '{"skill":"x"}')")
check 'a later call after an answered earlier one allows' 0 Skill "$f"
f=$(mk text-after-answer "$(prompt 'list me all the names')" "$(ask q1)" "$(result q1 'answered')" "$(say "$CONTENT")" "$(call t2 Skill '{"skill":"x"}')")
check 'text written after an answered call refuses' 2 Skill "$f"
f=$(mk earlier-turn "$(prompt 'list me all the names' 2026-11-10T09:00:00.000Z)" "$(say "$CONTENT")" "$(prompt 'fix the build' 2026-11-10T10:00:00.000Z)" "$(ask q1)")
check 'content from an earlier turn does not count' 0 AskUserQuestion "$f"

# A copy-ready draft (fenced block) written ahead of a tool call, whatever the prompt asked for.
DRAFT=$'Here is the reply:\n\n```\nHi Alex,\nthanks for the update.\n```'
f=$(mk draft-bash "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(call t1 Bash '{"command":"git commit"}')")
check 'draft + Bash refuses' 2 Bash "$f" s-draft-bash draft
check 'draft + Bash, second attempt in the same turn allows' 0 Bash "$f" s-draft-bash draft
f=$(mk draft-edit "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'draft + Edit refuses' 2 Edit "$f" s-draft-edit draft
f=$(mk draft-write "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(call t1 Write '{"file_path":"/x"}')")
check 'draft + Write refuses' 2 Write "$f" s-draft-write draft
f=$(mk draft-ask "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(ask q1)")
check 'draft + AskUserQuestion refuses with the draft message' 2 AskUserQuestion "$f" s-draft-ask draft
f=$(mk draft-skill "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(call t1 Skill '{"skill":"x"}')")
check 'draft + Skill refuses' 2 Skill "$f" s-draft-skill draft
f=$(mk draft-agent "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(call t1 Agent '{"description":"d","prompt":"p"}')")
check 'draft + Agent refuses' 2 Agent "$f" s-draft-agent draft
f=$(mk draft-sendmsg "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(call t1 SendMessage '{"to":"a","message":"m"}')")
check 'draft + SendMessage refuses' 2 SendMessage "$f" s-draft-sendmsg draft
f=$(mk draft-read "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(call t1 Read '{"file_path":"/x"}')")
check 'draft + Read is not in the matcher list' 0 Read "$f" s-draft-read
f=$(mk plain-bash "$(prompt 'not a good way to put it i think')" "$(say 'Fixing the wording now, then committing it.')" "$(call t1 Bash '{"command":"git commit"}')")
check 'plain prose + Bash allows' 0 Bash "$f" s-plain-bash
f=$(mk draft-earlier "$(prompt 'draft the email' 2026-11-10T09:00:00.000Z)" "$(say "$DRAFT")" "$(prompt 'fix the build' 2026-11-10T10:00:00.000Z)" "$(call t1 Bash '{"command":"ls"}')")
check 'a fenced block from an earlier turn does not count' 0 Bash "$f" s-draft-earlier
f=$(mk draft-answered "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(call t1 Bash '{"command":"ls"}')" "$(result t1 'ok')" "$(call t2 Bash '{"command":"git commit"}')")
check 'a later Bash after an answered call allows' 0 Bash "$f" s-draft-answered
f=$(mk draft-after-answer "$(prompt 'not a good way to put it i think')" "$(call t1 Bash '{"command":"ls"}')" "$(result t1 'ok')" "$(say "$DRAFT")" "$(call t2 Bash '{"command":"git commit"}')")
check 'a draft written after an answered call refuses' 2 Bash "$f" s-draft-after-answer draft

# Work before content (trigger 3): the incident shape. "list me X and continue", then state-changing calls and a short
# announcement, with the list not yet written.
ANNOUNCE='Finishing the repo sync first, then the list.'
LONGLIST=$'Outstanding items:\n- Rebuild the index\n- Push the docs\n- Rotate the key'
f=$(mk work-incident-bash "$(prompt 'ok, list me /outstanding and continue')" "$(say "$ANNOUNCE")" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'show request + short announcement + git commit refuses' 2 Bash "$f" s-work-bash work 'git commit -m x'
check 'second state-changing call in the same turn allows' 0 Bash "$f" s-work-bash work 'git commit -m x'
f=$(mk work-incident-edit "$(prompt 'ok, list me /outstanding and continue')" "$(say "$ANNOUNCE")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'show request + short announcement + Edit refuses' 2 Edit "$f" s-work-edit work
f=$(mk work-write "$(prompt 'show me the plan')" "$(call t1 Write '{"file_path":"/x"}')")
check 'show request + no text + Write refuses' 2 Write "$f" s-work-write work
f=$(mk where-send "$(prompt 'where is your response to the session i wanna send it?')" "$(call t1 Write '{"file_path":"/x"}')")
check '"where is" + send it: a file to hand over, Write allows' 0 Write "$f" s-where-send work
f=$(mk where-show "$(prompt 'where is your response to the session?')" "$(call t1 Write '{"file_path":"/x"}')")
check '"where is" alone still asks to see it, Write refuses' 2 Write "$f" s-where-show work
f=$(mk work-readonly "$(prompt 'ok, list me /outstanding and continue')" "$(say "$ANNOUNCE")" "$(call t1 Bash '{"command":"git status"}')")
check 'show request + read-only Bash (git status) allows' 0 Bash "$f" s-work-ro1 work 'git status --short'
check 'read-only pipeline (git log | head, grep with a quoted pipe) allows' 0 Bash "$f" s-work-ro2 work "cd /tmp/x && git log --oneline | head -5; grep -n 'a|b' notes.md"
check 'sed without -i, 2>/dev/null and 2>&1 allow' 0 Bash "$f" s-work-ro3 work 'sed -n 1,5p f.md 2>/dev/null | cat 2>&1'
mkdir -p "$TMP/conf/agents-shared"; printf '# wrappers\nrun-offline\n' > "$TMP/conf/agents-shared/command-wrappers.local"
export XDG_CONFIG_HOME="$TMP/conf"
check 'a read behind a listed wrapper allows' 0 Bash "$f" s-work-wrap1 work 'cd /x && tools/run-offline git log --oneline | run-offline head -3'
check 'a change behind a listed wrapper refuses' 2 Bash "$f" s-work-wrap2 work 'tools/run-offline git add -A'
check 'a program that is not listed refuses' 2 Bash "$f" s-work-wrap3 work 'tools/run-other git log'
unset XDG_CONFIG_HOME
check 'a read behind an unlisted wrapper refuses' 2 Bash "$f" s-work-wrap4 work 'tools/run-offline git log'
check 'redirection to a file refuses' 2 Bash "$f" s-work-redir work 'ls > out.txt'
check 'unknown command refuses' 2 Bash "$f" s-work-unk work 'project-lifecycle install'
check 'chained git write refuses' 2 Bash "$f" s-work-push work 'git status && git add -A'
check 'sed -i refuses' 2 Bash "$f" s-work-sedi work 'sed -i s/a/b/ f.md'
f=$(mk work-delivered "$(prompt 'ok, list me /outstanding and continue')" "$(say "$LONGLIST")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'content delivered first (a list), then Edit allows' 0 Edit "$f" s-work-delivered work
f=$(mk work-delivered-long "$(prompt 'show me the plan')" "$(say "$CONTENT$CONTENT$CONTENT")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'content delivered first (long text), then Edit allows' 0 Edit "$f" s-work-delivered2 work
f=$(mk work-no-show "$(prompt 'fix the build and continue')" "$(say "$ANNOUNCE")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'continue alone (no show request) + Edit allows' 0 Edit "$f" s-work-noshow work
f=$(mk work-plain "$(prompt 'fix the build')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'plain work prompt + Edit allows' 0 Edit "$f" s-work-plain work
f=$(mk work-earlier "$(prompt 'list me all the names' 2026-11-10T09:00:00.000Z)" "$(prompt 'fix the build' 2026-11-10T10:00:00.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
check 'show request from an earlier turn does not count' 0 Edit "$f" s-work-earlier work

# A sub-agent's call (agent_id in the input) is never refused, whoever wrote the draft in the parent's turn.
f=$(mk draft-subagent "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(call t1 Agent '{"description":"d","prompt":"p"}')")
got=0; jq -cn --arg f "$f" '{tool_name:"Bash", session_id:"s-subagent", agent_id:"a1", transcript_path:$f, tool_input:{}}' | "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    sub-agent call allows'; else failed=$((failed + 1)); echo "FAIL  sub-agent call: got $got"; fi

# A draft that ended a finished reply was shown: what resumes the session afterwards closes it.
meta() { row user "$(jq -cn --arg x "$1" '$x')" "" "${2:-2026-11-10T10:00:30.000Z}" | jq -c '. + {isMeta: true} | del(.origin)'; }
f=$(mk draft-stophook "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(meta $'Stop hook feedback:\nYou are ending the turn idle')" "$(call t1 Bash '{"command":"git commit"}')")
check 'draft, Stop-hook feedback, then Bash allows' 0 Bash "$f" s-draft-stophook
f=$(mk draft-notify "$(prompt 'not a good way to put it i think')" "$(say "$DRAFT")" "$(row user "$(jq -cn '"<task-notification>\n<task-id>x</task-id>\n</task-notification>"')" "" | jq -c 'del(.origin)')" "$(call t1 Bash '{"command":"ls"}')")
check 'draft, task notification, then Bash allows' 0 Bash "$f" s-draft-notify
f=$(mk draft-stophook-newdraft "$(prompt 'tidy that')" "$(say "$DRAFT")" "$(meta 'Stop hook feedback: x')" "$(say "$DRAFT")" "$(call t1 Bash '{"command":"ls"}')")
check 'a new draft after the Stop-hook feedback refuses' 2 Bash "$f" s-draft-stophook-new draft

f=$(mk work-askpick "$(prompt 'when I am on local, give me a toggle button')" "$(ask q1)" "$(result q1 'Your questions have been answered: "Next?"="Build it"')" "$(call t1 Write '{"file_path":"/x"}')")
check 'a show-like order, then a question form the user answered, then Write allows' 0 Write "$f" s-work-askpick
f=$(mk work-askno "$(prompt 'list me all the names')" "$(ask q1)" "$(result q1 "The user doesn't want to proceed with this tool use.")" "$(call t1 Write '{"file_path":"/x"}')")
check 'a show request, then a dismissed question form, then Write refuses' 2 Write "$f" s-work-askno work

# Trigger 4: a message the user sent mid-turn gets a reply before the next change.
# waiting: the message is queued and Claude Code has not shown it to the model yet. queued: it was folded into the turn
# (an enqueue record, then the remove record that follows it within seconds), which is when the model has seen it.
waiting() { jq -cn --arg x "$1" --arg ts "${2:-2026-11-10T10:00:10.000Z}" '{type: "queue-operation", operation: "enqueue", content: $x, timestamp: $ts, sessionId: "00000000-0000-4000-8000-000000000009"}'; }
folded()  { jq -cn --arg x "$1" --arg ts "${2:-2026-11-10T10:00:11.000Z}" '{type: "queue-operation", operation: "remove", content: $x, timestamp: $ts, sessionId: "00000000-0000-4000-8000-000000000009"}'; }
queued()  { waiting "$@"; folded "$1" "${2:-2026-11-10T10:00:10.000Z}"; }
# says NAME WANT TOOL TRANSCRIPT SESSION TEXT: the refusal message must (WANT=has) or must not (WANT=lacks) contain TEXT.
says() {
    local name=$1 want=$2 tool=$3 file=$4 session=$5 text=$6 payload err found=no
    payload=$(jq -cn --arg t "$tool" --arg f "$file" --arg s "$session" '{tool_name:$t, session_id:$s, transcript_path:$f, tool_input:{}}')
    err=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || true
    total=$((total + 1))
    printf '%s' "$err" | grep -qF -- "$text" && found=yes
    if { [ "$want" = has ] && [ "$found" = yes ]; } || { [ "$want" = lacks ] && [ "$found" = no ]; }; then
        [ "$VERBOSE" = 1 ] && printf 'ok    %s\n' "$name"
    else
        failed=$((failed + 1)); printf 'FAIL  %s: refusal %s %s\n' "$name" "$([ "$found" = yes ] && echo has || echo lacks)" "$text"
    fi
}
# A hand-back or cross-session message: Claude Code records its enqueue with no text, dequeues it at once, and then
# writes it as a user entry (a string, framed "Another Claude session sent a message:", origin peer). Not the user's.
bare_enqueue() { jq -cn '{type: "queue-operation", operation: "enqueue", timestamp: "2026-11-10T10:00:10.000Z", sessionId: "00000000-0000-4000-8000-000000000009"}'; }
bare_dequeue() { jq -cn '{type: "queue-operation", operation: "dequeue", timestamp: "2026-11-10T10:00:10.100Z", sessionId: "00000000-0000-4000-8000-000000000009"}'; }
handback()     { row user "$(jq -cn '"Another Claude session sent a message:\n<agent-message from=\"a1\">\n[Subagent hand-back] The report follows:\n  Done."')" peer; }
f=$(mk q-handback "$(prompt 'tidy that')" "$(say 'Tidying now.')" "$(bare_enqueue)" "$(bare_dequeue)" "$(handback)" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'a hand-back delivered mid-turn then a commit allows' 0 Bash "$f" s-q-handback
# Claude Code may write its own bookkeeping entries between the dequeue and the user entry that holds the text. Read
# as a message with no text, the refusal quoted the list of the session's own calls (2026-12-22).
books() { jq -cn '{type: "last-prompt", lastPrompt: "tidy that", leafUuid: "u"}, {type: "mode", mode: "normal"}, {type: "api-request-route", provider: "anthropic"}'; }
f=$(mk q-handback-books "$(prompt 'tidy that')" "$(say 'Tidying now.')" "$(bare_enqueue)" "$(bare_dequeue)" "$(books)" "$(handback)" "$(call t1 Bash '{"command":"make widgets"}')" "$(result t1 ok)")
TID=t9 check 'a hand-back after bookkeeping entries, then a commit allows' 0 Bash "$f" s-q-books question "git commit -m x"
f=$(mk q-meta "$(prompt 'tidy that')" "$(bare_enqueue)" "$(bare_dequeue)" "$(books)" "$(row user '"Check the widget build."' | jq -c '. + {isMeta: true}')" "$(call t1 Bash '{"command":"make widgets"}')" "$(result t1 ok)")
TID=t9 check 'a scheduled prompt (isMeta) queued with no text allows' 0 Bash "$f" s-q-meta question "git commit -m x"
f=$(mk q-lost "$(prompt 'tidy that')" "$(bare_enqueue)" "$(bare_dequeue)" "$(call t1 Bash '{"command":"make widgets"}')" "$(result t1 ok)")
TID=t9 check 'a queued entry whose text is nowhere allows' 0 Bash "$f" s-q-lost question "git commit -m x"
f=$(mk q-real-after "$(prompt 'tidy that')" "$(bare_enqueue)" "$(bare_dequeue)" "$(books)" "$(handback)" "$(queued 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a message typed mid-turn after such a hand-back still refuses' 2 Edit "$f" s-q-real question
says 'and the refusal quotes it' has Edit "$f" s-q-real-q 'why is the page empty?'
f=$(mk q-bash "$(prompt 'tidy that')" "$(say 'Tidying now.')" "$(queued 'what do you mean?')" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'a queued question then a commit refuses' 2 Bash "$f" s-q-bash question "git commit -m x"
f=$(mk q-think "$(prompt 'tidy that')" "$(queued 'what do you mean?')" "$(think 'The tidy step only renames the two helper files; nothing is deleted.')" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'a queued question, a reply stored as thinking, then a commit allows' 0 Bash "$f" s-q-think question "git commit -m x"
f=$(mk q-reason "$(prompt 'tidy that')" "$(queued 'what do you mean?')" "$(reason 'The user seems confused about the tidy step; I will just commit.')" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'a queued question, reasoning only, then a commit refuses' 2 Bash "$f" s-q-reason question "git commit -m x"
f=$(mk show-reason "$(prompt 'list me all the names')" "$(reason 'I should gather the names first, then decide how to present them in order.')" "$(ask q1)")
check 'list prompt + reasoning only + AskUserQuestion allows' 0 AskUserQuestion "$f" s-show-reason
f=$(mk show-think "$(prompt 'list me all the names')" "$(think 'Here are the five names I suggested, in order: alpha, beta, gamma, delta, epsilon.')" "$(ask q1)")
check 'list prompt + reply stored as thinking + AskUserQuestion refuses' 2 AskUserQuestion "$f" s-show-think
f=$(mk show-think-work "$(prompt 'list me all the names')" "$(think 'Here are the five names I suggested, in order: alpha, beta, gamma, delta, epsilon. Each one was proposed for the folder tool, and the list is chronological, oldest first, with the reason given beside every name in the table.')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'list prompt + content only stored as thinking + Edit still refuses' 2 Edit "$f" s-show-think-work work
f=$(mk q-iam "$(prompt 'tidy that')" "$(queued 'I am not alex claude.')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued correction then Edit refuses' 2 Edit "$f" s-q-iam question
f=$(mk q-remark "$(prompt 'tidy that')" "$(queued 'the title is still at the left')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued remark with no "?" then Edit refuses' 2 Edit "$f" s-q-remark question
f=$(mk q-replied "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(say 'Yes.')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued question, any reply, then Edit allows' 0 Edit "$f" s-q-replied
f=$(mk q-askpick "$(prompt 'tidy that')" "$(queued 'which one is better?')" "$(ask q1)" "$(result q1 'Your questions have been answered: "Next?"="Go"')" "$(call t1 Write '{"file_path":"/x"}')")
check 'a queued question, then a question form the user answered, then Write allows' 0 Write "$f" s-q-askpick
f=$(mk q-askno "$(prompt 'tidy that')" "$(queued 'which one is better?')" "$(ask q1)" "$(result q1 "The user doesn't want to proceed with this tool use.")" "$(call t1 Write '{"file_path":"/x"}')")
check 'a queued question, then a dismissed question form, then Write refuses' 2 Write "$f" s-q-askno question
f=$(mk q-typed "$(prompt 'when I am on local, add a toggle. what do you think?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a typed prompt, question or not, does not trigger' 0 Edit "$f" s-q-typed
f=$(mk q-later "$(prompt 'tidy that')" "$(queued 'why is it empty?' 2026-11-10T10:00:10.000Z)" "$(say 'It is empty because nothing is listed yet.')" "$(queued 'and the title?' 2026-11-10T10:00:20.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a reply covers only the messages before it' 2 Edit "$f" s-q-later question
f=$(mk q-read "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"grep -n title page.html"}')")
check 'a queued question then a read-only Bash allows' 0 Bash "$f" s-q-read question "grep -n title page.html"
check 'a queued question then git submodule status allows' 0 Bash "$f" s-q-sub question "cd /x && git submodule status; cat .gitmodules"
check 'a queued question then a transcript reader allows' 0 Bash "$f" s-q-reader question "python3 /a/scripts/extract-session-text.py S --json | jq ."
check 'a queued question then the prompt counter allows' 0 Bash "$f" s-q-counter question "python3 scripts/find-repeated-user-prompts.py --days 60 | head"
check 'a queued question then a reader writing a file refuses' 2 Bash "$f" s-q-readerout question "python3 scripts/extract-session-text.py S --out x.txt"
check 'a queued question then another python script refuses' 2 Bash "$f" s-q-otherpy question "python3 scripts/other.py"
check 'a queued question then a python heredoc refuses' 2 Bash "$f" s-q-heredoc question $'python3 - <<E\nprint(1)\nE'
check 'a queued question then git submodule update refuses' 2 Bash "$f" s-q-subup question "git submodule update --remote"
check 'a queued question then a GET-only curl allows' 0 Bash "$f" s-q-curl question "curl -sI https://example.com/"
check 'a queued question then a curl POST refuses' 2 Bash "$f" s-q-curlpost question "curl -X POST https://example.com/"
check 'a queued question then Read allows' 0 Read "$f" s-q-readtool
f=$(mk q-agentmsg "$(prompt 'tidy that')" "$(queued $'<agent-message from="a1">\nDid it work?\n</agent-message>')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued agent hand-back is not a message from the user' 0 Edit "$f" s-q-agentmsg
f=$(mk q-notify "$(prompt 'tidy that')" "$(meta $'Stop hook feedback:\nwhy are you idle?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'Stop-hook feedback is not a message from the user' 0 Edit "$f" s-q-notify
f=$(mk q-twice "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a refused call does not use up the refusal (first attempt)' 2 Edit "$f" s-q-twice question
check 'a refused call does not use up the refusal (second attempt)' 2 Edit "$f" s-q-twice question

# A plain message that Claude Code has not delivered yet has not been seen, so a call written before it is not refused.
f=$(mk q-wait "$(prompt 'tidy that')" "$(waiting 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued question not yet delivered, then Edit allows' 0 Edit "$f" s-q-wait
f=$(mk q-batch "$(prompt 'tidy that')" "$(waiting 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')" "$(call t2 Edit '{"file_path":"/x"}')" "$(folded 'why is the page empty?' 2026-11-10T10:00:12.000Z)" "$(call t3 Edit '{"file_path":"/x"}')")
check 'a batch of Edits written before the delivery, then one after it, refuses' 2 Edit "$f" s-q-batch question
# A queued slash command is held until the turn ends: only this refusal tells the model about it.
f=$(mk q-slash "$(prompt 'tidy that')" "$(waiting '/fix-it-at-its-source' 2026-11-10T10:00:12.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued slash command then Edit refuses' 2 Edit "$f" s-q-slash question
says 'the slash refusal says to end the turn' has Edit "$f" s-q-slash-says 'end the turn in text'
says 'the slash refusal quotes the command' has Edit "$f" s-q-slash-quote '/fix-it-at-its-source'
f=$(mk q-slash-replied "$(prompt 'tidy that')" "$(waiting '/fix-it-at-its-source')" "$(say 'Seen /fix-it-at-its-source; it runs when this turn ends.')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a queued slash command, a reply, then Edit allows' 0 Edit "$f" s-q-slash-replied
# A /name inside a sentence is delivered now, not held: the refusal says to start it with the Skill tool, never to end the turn.
f=$(mk q-inline-slash "$(prompt 'tidy that')" "$(queued 'dont make it trip more agents. weigh the need /vet-fable')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a delivered message ending in /name then Edit refuses' 2 Edit "$f" s-q-inline-slash question
says 'an inline /name is not called a slash command' lacks Edit "$f" s-q-inline-slash-not 'end the turn in text'
says 'an inline /name goes to the Skill tool' has Edit "$f" s-q-inline-slash-skill 'Skill tool'
# Two messages queued together: every one that is owed a reply is quoted, not only the latest.
f=$(mk q-two "$(prompt 'tidy that')" "$(queued 'which one is correct?' 2026-11-10T10:00:10.000Z)" "$(waiting '/fix-it-at-its-source' 2026-11-10T10:00:12.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a question and a slash command queued together refuse' 2 Edit "$f" s-q-two question
says 'the refusal quotes the question queued before the slash command' has Edit "$f" s-q-two-q 'which one is correct?'
says 'the refusal also quotes the slash command' has Edit "$f" s-q-two-s '/fix-it-at-its-source'
f=$(mk q-two-wait "$(prompt 'tidy that')" "$(waiting 'which one is correct?' 2026-11-10T10:00:10.000Z)" "$(waiting '/fix-it-at-its-source' 2026-11-10T10:00:12.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
says 'an undelivered question is quoted too once a slash command makes the call refuse' has Edit "$f" s-q-two-wait 'which one is correct?'
f=$(mk q-two-old "$(prompt 'tidy that')" "$(queued 'why is it empty?' 2026-11-10T10:00:10.000Z)" "$(say 'It is empty because nothing is listed yet.')" "$(queued 'and the title?' 2026-11-10T10:00:20.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
says 'a message already answered is not quoted again' lacks Edit "$f" s-q-two-old 'why is it empty?'

# git -C <dir> and --no-pager only pick the folder and the pager: the call still reads.
f=$(mk q-gitc "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"x"}')")
check 'a queued question then git -C <dir> log allows' 0 Bash "$f" s-q-gitc question "git -C vendored log --oneline -1"
check 'a queued question then git --no-pager -C <dir> diff allows' 0 Bash "$f" s-q-gitnp question "git --no-pager -C /x diff"
check 'a queued question then git -C <dir> submodule status allows' 0 Bash "$f" s-q-gitcsub question "git -C /x submodule status"
check 'a queued question then git -C <dir> commit refuses' 2 Bash "$f" s-q-gitccommit question "git -C /x commit -m x"
check 'a queued question then git -c <key=value> log refuses' 2 Bash "$f" s-q-gitcc question "git -c core.pager=x log"
# A quoted program path stays the first word, and a quoted pattern with a pipe splits nothing (2026-12-17).
check 'a quoted reader script path allows' 0 Bash "$f" s-q-quoted question '"$AGENTS_SHARED/scripts/extract-session-text.py" abc --kinds user --json'
check 'a quoted reader script path writing --out refuses' 2 Bash "$f" s-q-quoted-out question '"$AGENTS_SHARED/scripts/extract-session-text.py" abc --out /tmp/x'
check 'a quoted grep pattern with a pipe allows' 0 Bash "$f" s-q-pipe question 'grep -nE "explain|why" notes.md'
check 'a quoted command name is not a reader' 2 Bash "$f" s-q-quotedrm question '"rm" -f /x/y'
check 'a quoted substitution is not a reader' 2 Bash "$f" s-q-quotedsub question 'echo "$(touch /x/y)"; "$(touch /x/z)"'
check 'a quoted substitution that changes state refuses' 2 Bash "$f" s-q-qsub question 'echo "$(touch /x/y)"'
check 'an unquoted substitution that changes state refuses' 2 Bash "$f" s-q-usub question 'echo $(touch /x/y)'
check 'a backtick substitution that changes state refuses' 2 Bash "$f" s-q-btsub question 'echo "`rm /x/y`"'
check 'a quoted substitution that reads allows' 0 Bash "$f" s-q-qread question 'cd "$(git rev-parse --show-toplevel)" && git status'
check 'an unquoted substitution that reads allows' 0 Bash "$f" s-q-uread question 'ls $(pwd)'
check 'tmux capture-pane allows' 0 Bash "$f" s-q-tmuxcap question 'tmux capture-pane -p -t x | tail -5'
check 'tmux kill-server refuses' 2 Bash "$f" s-q-tmuxkill question 'tmux kill-server'
check 'defaults read allows' 0 Bash "$f" s-q-defr question 'defaults read com.apple.dock tilesize'
check 'defaults write refuses' 2 Bash "$f" s-q-defw question 'defaults write com.apple.dock tilesize -int 40'
check 'shasum and mdfind allow' 0 Bash "$f" s-q-sha question 'shasum -a 256 /x/a.pdf; mdfind -name handbook'
check 'the stop-hook survey script allows' 0 Bash "$f" s-q-survey question 'python3 scripts/survey-stop-hook-refusals.py --days 30 --episodes'

# The transcript lags the conversation: a reply written in the same message as the call reaches the file a moment after
# the hook starts, and the call is allowed. A reply that never arrives still refuses.
f=$(mk q-late "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')")
( sleep 0.3; say 'It is empty because nothing is listed yet.' >> "$f" ) &
check 'a reply that reaches the transcript a moment after the hook starts allows' 0 Edit "$f" s-q-late
wait
f=$(mk q-late-bash "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"git commit -m x"}')")
( sleep 0.3; say 'It is empty because nothing is listed yet.' >> "$f" ) &
check 'the same for a state-changing Bash call' 0 Bash "$f" s-q-late-bash question "git commit -m x"
wait
# The call's own message is in the file only once the call resolves (TID names a call not in the file): a reply written
# in it cannot be seen, so the first message after the delivery passes and the next is refused if it held none
# (2026-12-17: 52 of 88 refusals came after such a reply).
f=$(mk q-blind1 "$(prompt 'tidy that')" "$(queued 'why is the page empty?')")
TID=t9 check 'blind, first message after the delivery allows' 0 Edit "$f" s-q-blind1 question
f=$(mk q-blind2 "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"make"}')" "$(result t1 ok)")
TID=t9 check 'blind, a whole message after the delivery with no reply refuses' 2 Edit "$f" s-q-blind2 question
f=$(mk q-blind3 "$(prompt 'tidy that')" "$(waiting 'why is the page empty?')" "$(call t1 Bash '{"command":"make"}')" "$(result t1 ok)" "$(folded 'why is the page empty?' 2026-11-10T10:00:20.000Z)")
TID=t9 check 'blind, a message written before the delivery does not count' 0 Edit "$f" s-q-blind3 question
f=$(mk q-blind4 "$(prompt 'tidy that')" "$(waiting '/fix-it-at-its-source')")
TID=t9 check 'blind, a queued slash command still refuses' 2 Edit "$f" s-q-blind4 question
f=$(mk q-blind6 "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"git log --oneline -3"}')" "$(result t1 ok)" "$(call t2 Read '{"file_path":"/x"}')" "$(result t2 ok)")
TID=t9 check 'blind, only reads since the delivery allows' 0 Edit "$f" s-q-blind6 question
f=$(mk q-blind7 "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Bash '{"command":"make"}')" "$(result t1 ok)" "$(call t2 Edit '{"file_path":"/x"}')" "$(result t2 'PreToolUse:Edit hook error: BLOCKED: the user sent a message while you were working, and you have not replied to it')")
TID=t9 check 'blind, the repeat after this check refused allows' 0 Edit "$f" s-q-blind7 question
f=$(mk q-blind5 "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t9 Edit '{"file_path":"/x"}')")
TID=t9 check 'the call already in the file is not blind and refuses as before' 2 Edit "$f" s-q-blind5 question
f=$(mk q-never "$(prompt 'tidy that')" "$(queued 'why is the page empty?')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a reply that never arrives still refuses after the re-reads' 2 Edit "$f" s-q-never question
# Fail open.
check 'transcript missing allows' 0 AskUserQuestion "$TMP/nonexistent.jsonl"
printf 'not json at all\n' > "$TMP/garbage.jsonl"
check 'garbage transcript allows' 0 AskUserQuestion "$TMP/garbage.jsonl"
got=0; printf 'not json' | "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    garbage stdin allows'; else failed=$((failed + 1)); echo "FAIL  garbage stdin: got $got"; fi
got=0; jq -cn --arg f "$TMP/list-ask.jsonl" '{tool_name:"AskUserQuestion", transcript_path:$f}' | TRANSCRIPT_READER="$TMP/no-reader.py" "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    missing reader allows'; else failed=$((failed + 1)); echo "FAIL  missing reader: got $got"; fi
printf '#!/bin/sh\nexit 1\n' > "$TMP/bad-reader.py"; chmod +x "$TMP/bad-reader.py"
got=0; jq -cn --arg f "$TMP/list-ask.jsonl" '{tool_name:"AskUserQuestion", session_id:"s-badreader", transcript_path:$f}' | TRANSCRIPT_READER="$TMP/bad-reader.py" "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    failing reader allows'; else failed=$((failed + 1)); echo "FAIL  failing reader: got $got"; fi

# A choice question ("do we keep X or swap to Y") is answered as text; only an AskUserQuestion after the answer is refused.
EITHER_Q=$'now that the footer text has no left and right side\ndo we keep this text left aligned or swap to right aligned'
VERDICT=$'Keep it left-aligned: rule 13 puts the footer on the content\'s left edge, like the nav and the text above it.'
f=$(mk either-ask "$(prompt "$EITHER_Q")" "$(say "$VERDICT")" "$(ask q1)")
check 'either/or question answered, then AskUserQuestion refuses' 2 AskUserQuestion "$f" s-either either
f=$(mk either-narr "$(prompt "$EITHER_Q")" "$(think "$VERDICT")" "$(ask q1)")
check 'either/or answer stored as narration, then AskUserQuestion refuses' 2 AskUserQuestion "$f" s-either-n either
f=$(mk either-skill "$(prompt "$EITHER_Q")" "$(say "$VERDICT")" "$(call k1 Skill '{"skill":"x"}')")
check 'either/or question answered, then a Skill call allows' 0 Skill "$f"
f=$(mk either-edit "$(prompt "$EITHER_Q")" "$(call e1 Edit '{"file_path":"/x"}')")
check 'either/or question, Edit before any answer allows' 0 Edit "$f"
f=$(mk either-order "$(prompt 'fix the lint. should we also bump the version or is that automatic')" "$(say "$VERDICT")" "$(ask q1)")
check 'either/or after an order allows AskUserQuestion' 0 AskUserQuestion "$f"
f=$(mk either-then "$(prompt 'should we bump X or not, then deploy')" "$(say "$VERDICT")" "$(ask q1)")
check 'either/or followed by an order allows AskUserQuestion' 0 AskUserQuestion "$f"

# Trigger 5: the first change after an impatient why or when question. NAME WANT PROMPT, then an Edit call. A case
# that wants the call allowed has an answer delivered first, so trigger 3 (no content yet) stays out of it.
imp() {
    local f said=()
    [ "$2" = 0 ] && said=("$(say "$CONTENT$CONTENT$CONTENT")")
    f=$(mk "imp-$total" "$(prompt "$3")" ${said[@]+"${said[@]}"} "$(call t1 Edit '{"file_path":"/x"}')")
    check "$1" "$2" Edit "$f" "s-imp-$total" impatient
}
imp 'when will you, with a complaint, refuses' 2 'when will you ship this, you keep putting it off'
imp 'why is it still failing refuses' 2 'why is the export still failing'
imp '"claude," before why refuses' 2 'claude, why is the sidebar still empty'
imp '"ok so" before how come refuses' 2 'ok so how come the tests take this long'
imp 'why question after a pasted image refuses' 2 '[Image #2] why is the header cut off'
imp '"when I am on local" is an order' 0 'when I am on local, give me a toggle'
imp '"can you fix it?" allows' 0 'can you fix it?'
imp 'a question followed by an order allows' 0 'why is the export still failing? fix it'
imp 'an order after a comma allows' 0 'why is the export still failing, just revert that change'
imp 'an order on the next line allows' 0 $'why is the page so slow\nship the cached version'
imp '"why dont you" is an order' 0 'why dont you install it'
imp '"why not" is an order' 0 'why not add a toggle'
imp 'a restated order ("i said") allows' 0 'why are we still on the old page, i said open the new one'
imp 'why mid-prompt is not an opening' 0 'the export fails and nobody knows why?'
f=$(mk imp-answered "$(prompt 'why is the export still failing')" "$(say "$CONTENT$CONTENT$CONTENT")" "$(call t1 Bash '{"command":"git commit -m x"}')")
check 'an answer in the turn does not lift it: git commit refuses' 2 Bash "$f" s-imp-said impatient 'git commit -m x'
check 'and the repeat is allowed, once per turn' 0 Bash "$f" s-imp-said impatient 'git commit -m x'
f=$(mk imp-read "$(prompt 'when will you ship this')" "$(call t1 Bash '{"command":"git log"}')")
check 'a read-only call after the question allows' 0 Bash "$f" s-imp-read impatient 'git log --oneline | head -3'
check 'and the read did not use up the refusal' 2 Write "$f" s-imp-read impatient
f=$(mk imp-pick "$(prompt 'why is the export still failing')" "$(ask q1)" "$(result q1 'Your questions have been answered: "Next?"="Fix it"')" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a question form the user answered lifts it' 0 Edit "$f" s-imp-pick
f=$(mk imp-queued "$(prompt 'why is the export still failing')" "$(queued 'go ahead and fix it')" "$(say "$CONTENT$CONTENT$CONTENT")" "$(call t1 Edit '{"file_path":"/x"}')")
check 'an order queued mid-turn lifts it' 0 Edit "$f" s-imp-queued
f=$(mk imp-old "$(prompt 'why is the export still failing' 2026-11-10T09:00:00.000Z)" "$(prompt 'fix the build' 2026-11-10T10:00:00.000Z)" "$(call t1 Edit '{"file_path":"/x"}')")
check 'a question from an earlier turn does not count' 0 Edit "$f" s-imp-old

# Late text: the content reaches the transcript file a moment after the hook starts, and is still caught.
f=$(mk late "$(prompt 'list me all the names')")
( sleep 0.5; say "$CONTENT" >> "$f" ) &
REFUSE_RETRY_SLEEP=0.5 check 'content written a moment after the hook starts refuses' 2 AskUserQuestion "$f" s-late
wait

printf '\n%s cases, %s failed\n' "$total" "$failed"
[ "$failed" = 0 ]
