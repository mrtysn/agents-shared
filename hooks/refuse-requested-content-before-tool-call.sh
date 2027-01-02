#!/bin/bash
# DESC: PreToolUse hook on AskUserQuestion|Skill|Agent|SendMessage|Bash|Edit|Write — refuses requested content, or a copy-ready draft, written in the same turn as a tool call, and any change made before the user's question is answered, and the first change after an impatient why or when question
#
# The failure this prevents (survey of 12 sessions since 2026-09-11, 14 instances): the user asked to see content
# ("list me all the names you suggested chronologically", "give me the text already", "claude why do you ignore my
# table request"), and the agent wrote it as text in the same turn as a following AskUserQuestion, Skill or Agent
# call. The screen collapses text written before a tool call to one summary line, so the user saw a summary where
# the content should be and asked again. The cause was upstream: claude/rules/end-every-turn-with-a-next-step.md
# pushes every turn to end in AskUserQuestion, so requested content got attached to a question.
#
# A second failure, same mechanism: the user asked for no content, but the agent wrote a copy-ready draft (an email, a
# message in a fenced code block) and then ran a Bash call (a git commit) in the same turn. The draft was collapsed to
# one line and never seen. The prompt was a correction, not a "show me", so the first trigger did not fire.
#
# Refused (exit 2), once per turn, when either trigger holds:
#   1. show request: the call is AskUserQuestion, Skill, Agent or SendMessage (Bash, Read and Edit gather data for the
#      answer), and
#      - the user's last typed prompt (an interrupt marker is a prompt that asks for nothing; a slash command's args count) asks to see content:
#        the pattern in hooks/show-request-pattern.txt, which refuse-idle-end-of-turn.sh reads too, so the two agree;
#        For AskUserQuestion alone, a prompt that is one question choosing between two ways counts too
#        (hooks/either-or-question-pattern.txt: "do we keep X or swap to Y"): the answer is the verdict, and a question
#        after it hands the user's own question back (2026-12-02, a website repo). Its refusal says so.
#      - the turn already holds assistant text of 40+ characters, or a list or table, since that prompt;
#      - no earlier call of those tools, answered, follows that text: this is the first call after it.
#   2. draft: the call is AskUserQuestion, Skill, Agent, SendMessage, Bash, Edit or Write, whatever the prompt says, and
#      - the turn holds assistant text with a fenced code block (a line starting with three backticks) since the last typed prompt;
#      - no earlier call of any tool, answered, follows that text: this is the first call after it;
#      - no end of turn follows that text: a Stop-hook feedback row, a task notification or an agent message after it
#        means the reply ended there, and the draft does not count. Ended is not read: a Stop hook that sends the
#        turn on to do tool work leaves the draft above those calls, collapsed. This trigger does not refuse those
#        calls, since the Stop hook asked for them; note-lesson-on-revised-draft.sh refuses the end of such a turn
#        until the draft is repeated as the last text.
#      For Bash, Edit and Write the hook exits at once when the transcript holds no fence, and reads the transcript once.
#   3. work before content: the call is Edit, Write, or a Bash call that is not obviously read-only, and
#      - the user's last typed prompt asks to see content (the same pattern as trigger 1);
#      - the turn holds no delivered content since that prompt: no assistant text of 200+ characters and no two list or
#        table lines. A short announcement ("Finishing the repo sync first, then the list.") is not content.
#      Incident (2026-11-13, session 4218922c-be05-4fef-8b66-67738a973da4): "ok, list me /outstanding and continue" was
#      followed by many Bash and Edit calls and a 45-character announcement before the list, because trigger 1 exempts
#      Bash, Edit and Write and its 40-character text test passed the announcement. A read-only Bash call (ls, cat, grep,
#      git status/log/diff/show, gh ... view/list, jq, sed without -i, no output redirection to a file) gathers the data
#      for the answer and is never refused, which is why the test is the kind of call, not a count of calls: a count would
#      refuse the reads that "list me X" needs, or let a few edits through. The reason says to deliver the content as
#      text first and then continue with the work. Reads the transcript once.
#   4. reply before work: the call is Edit, Write, or a Bash call that is not obviously read-only, and
#      - a message queued mid-turn (the reader's USER(queued) row; hand-backs from agents, task notifications,
#        cross-session messages, Stop-hook feedback, entries marked isMeta and queue records whose text is nowhere in
#        the transcript do not count) came after the last typed prompt and after the
#        last reply: no assistant text, and no AskUserQuestion the user answered, follows it;
#      - the model has been shown one of those messages: a plain message is shown once Claude Code folds it into the
#        turn (the reader's delivered flag, from the queue's `remove` record), so a call written before that moment
#        is not refused; a slash command is held until the turn ends and reaches the model only through this refusal.
#      The refusal quotes every unreplied queued message and says to reply, then repeat the call. The transcript lags
#      the conversation, so a reply written in the same message as the call may not be in the file yet: the read is
#      repeated up to 3 times, 1 second apart, before the call is refused (a read-only Bash call never reaches this).
#      Incident (2026-11-17, session febd9451-1577-4fe8-a9c6-0aac5065db7b): a question and a slash command were queued
#      two seconds apart; six Edits written before the question was delivered were refused, and every refusal quoted
#      only the slash command, the latest message, so the question was never named. `git -C <dir> log` was also read as
#      a change.
#      Incident (2026-11-15, session e19f1208-233d-48c5-96aa-041940a58196): "what do you mean?" and "I am not alex
#      claude", both queued mid-turn, were followed by a profile written, scripts edited, pages published and commits
#      pushed with no reply; the typed prompt before them had been answered. The first version of this trigger matched
#      questions by wording, in typed and queued messages, and took 80 characters of text as the answer: of its 21
#      refusals that day 14 were false, mostly orders phrased as questions ("when I am on local, give me a toggle",
#      "can you open the correct link") and read-only calls, and a note about other work passed as an answer. Whether a
#      message is a question is judged by the agent under claude/rules/question-handling.md; this trigger checks only
#      that a mid-turn message got a reply. No once-per-turn marker: it ends when the reply exists.
#   5. impatient question: the call is Edit, Write, or a Bash call that is not obviously read-only, and
#      - the last typed prompt, of 400 characters or fewer, matches hooks/plain-question-pattern.txt and opens,
#        optionally after "claude", "so" or "ok", with why, how come, or when before will, are, do, did, is, does,
#        can or would;
#      - it carries no order: not "why not" or "why don't you", no "i said" or "as i requested", and no order verb
#        after punctuation or after "and", "so", "then", "just";
#      - since the prompt, no question form was answered and no queued message that is not itself a question came in.
#      Delivered content does not lift it: the answer to the question authorizes nothing. It is judged before
#      trigger 3, whose refusal says to carry on with the work. The refusal says a call that only reads for the
#      answer can be repeated, since the read-only checker does not know every reading program.
#      Incident (2027-01-02): "why" and "when" complaints taken as permission to act, against
#      claude/rules/question-handling.md: work was started and an agreed step was dropped.
# Reply text written between tool calls can be stored in the transcript as a thinking block holding the server's short
# summary of it, with no text block (2026-11-15, session 75b44d1f-4c1d-4a8f-ad27-84c543a389e5: five of ten replies;
# the reader's NARRATION rows, told from reasoning by the block's signature). Trigger 1 counts a NARRATION row as text
# written ahead of the call, and trigger 4 as a reply to a mid-turn message, since a resumed session draws the
# summary as an ordinary reply line (Claude Code 2.1.325, read from rendered screens). Trigger 3 does not count it as delivered content: the user saw a summary at most. A THINKING row
# is reasoning and counts for nothing.
# Once per turn: a marker file keyed by session id and prompt time under
# ${XDG_CACHE_HOME:-$HOME/.cache}/agents-shared/refuse-requested-content-before-tool-call/.
# A call made by a sub-agent (the input carries agent_id) is never refused.
# Fails open: a missing transcript or reader, an unreadable pattern, a reader error or garbage stdin never block.
# The transcript lags the conversation, so for trigger 1 (the four tools), when the prompt asks for content that is not seen
# yet, the read is repeated up to 3 times, 1 second apart, before the call is allowed. Trigger 2 reads once.
#
# Cases: hooks/tests/run-refuse-requested-content-before-tool-call.sh. Bash, to match the hooks beside it.

INPUT=$(cat)
command -v jq >/dev/null 2>&1 || exit 0

TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null) || exit 0
# A sub-agent's input carries agent_id and the parent's transcript path: its calls are not the parent's turn, and no
# one reads a sub-agent's text before them.
[ -z "$(printf '%s' "$INPUT" | jq -r '.agent_id // empty' 2>/dev/null)" ] || exit 0
HERE=$(cd "$(dirname "$(readlink "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")")" && pwd)   # through a symlink in the config folder too
# True when a Bash command is obviously read-only: the shared checker, hooks/lib/bash-is-readonly.sh.
bash_is_readonly() { "$HERE/lib/bash-is-readonly.sh" "$1"; }

SHOW=false
WORK=false
case "$TOOL" in
    AskUserQuestion|Skill|Agent|SendMessage) SHOW=true ;;
    Edit|Write) WORK=true ;;
    Bash)
        CMD=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)
        bash_is_readonly "$CMD" || WORK=true ;;
    *) exit 0 ;;
esac
SESSION=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
TRANSCRIPT=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
[ -n "$TRANSCRIPT" ] && [ -r "$TRANSCRIPT" ] || exit 0
# A read-only Bash call only matters when a fenced block is in the transcript at all: skip the reader otherwise.
if [ "$SHOW" = false ] && [ "$WORK" = false ]; then grep -q '```' "$TRANSCRIPT" 2>/dev/null || exit 0; fi

READER=${TRANSCRIPT_READER:-$HERE/../scripts/extract-session-text.py}
PATTERN_FILE="$HERE/show-request-pattern.txt"
EITHER_FILE="$HERE/either-or-question-pattern.txt"
[ -r "$READER" ] || exit 0

# Trigger 4: a message the user sent mid-turn gets a reply before the next change. Prints the message when it has none.
if [ "$WORK" = true ]; then
    # The messages queued since the last typed prompt or reply, one per line (cut to 300 characters), or nothing when
    # none is owed a reply yet: a plain message counts once it is delivered, a slash command always.
    # The assistant message this call sits in reaches the transcript only once the call resolves, so a reply written
    # in it is never visible here: when this call's id is not in the file yet, the hook is blind to its own message.
    # Blind, a plain message is owed a reply only once the agent has done work since it was delivered (the reader's
    # delivered_line) or since this check last refused, whichever is later: an Edit, Write or NotebookEdit, or a Bash
    # call the read-only checker does not clear. Reads before a reply are allowed, so they do not count. The first
    # work call after the message may sit beside the reply, so it passes; the next is refused if no reply came.
    # A slash command reaches the agent only through this refusal, so it is refused as before.
    # q4_owed prints "" (pass), "B:<calls json>\n<messages>" (blind: judge the calls), or "W:<messages>" (refuse
    # after re-reads). 2026-12-17: 52 of 88 refusals in 30 days came after a reply written in the call's own message;
    # all waited the full re-read and all passed on the repeat. The owner chose to let that first call through.
    TOOL_ID=$(printf '%s' "$INPUT" | jq -r '.tool_use_id // empty' 2>/dev/null)
    q4_owed() { python3 "$READER" "$TRANSCRIPT" --kinds user,assistant,agents,thinking,calls,tools --json --max-chars 1200 2>/dev/null | jq -rs --arg tid "$TOOL_ID" '
        def system_row: ((.text // "") | test("^\\s*(<(bash-|local-command|task-notification|agent-message|cross-session-message|system-reminder)|Another Claude session sent a message:|Stop hook feedback:|Base directory for this skill|\\[Request interrupted)"));
        [ .[] | select(type == "object" and (.sidechain | not)) ] as $rows
        | ([ range(0; $rows | length) as $i | $rows[$i]
             | select((.group == "user" and .label == "USER" and (.meta | not) and (system_row | not))
                      or ((.group == "assistant" or .label == "NARRATION") and ((.text // "") | test("\\S")))
                      or (.label == "RESULT AskUserQuestion" and ((.text // "") | test("answered")))) | $i ] | max // -1) as $b
        | [ $rows[$b + 1:][] | select(.group == "user" and .label == "USER(queued)" and (.meta | not) and (system_row | not)
                                    and ((.text // "") | test("\\S"))) ] as $owed
        | ($owed | map((.text // "")[0:300]) | join("\n\n  ")) as $msg
        | ($tid != "" and ([ $rows[] | select(.tool_use_id == $tid) ] | length) == 0) as $blind
        | ([ $owed[] | .delivered_line // empty ] | min) as $dl
        | ([ $rows[] | select(((.label // "") | test("RESULT")) and ((.text // "") | test("sent a message while you were working")))
             | .line // empty ] | max) as $refused
        | ([ $dl, $refused ] | map(select(. != null)) | max) as $start
        | [ $rows[] | select($start != null and (.line // -1) > $start and .group == "calls")
            | { tool: (.tool // ""), command: ((.input // {}).command // "") } ] as $calls
        | if ($owed | any((.text // "") | test("^\\s*/"))) then "W:" + $msg
          elif ($owed | any(.delivered == true)) then
            (if $blind then "B:" + ($calls | tojson) + "\n" + $msg else "W:" + $msg end)
          else "" end' 2>/dev/null; }
    # Blind: refuse only when a work call came since the start point. Prints the messages owed, or nothing.
    q4_blind() {
        local calls=$1 msg=$2 tool cmd
        while IFS= read -r c; do
            tool=$(printf '%s' "$c" | jq -r '.tool')
            case $tool in
                Edit|Write|NotebookEdit) printf '%s' "$msg"; return ;;
                Bash) cmd=$(printf '%s' "$c" | jq -r '.command')
                      bash_is_readonly "$cmd" || { printf '%s' "$msg"; return; } ;;
            esac
        done < <(printf '%s' "$calls" | jq -c '.[]' 2>/dev/null)
    }
    # A payload without the call's id (or a call already in the file) keeps the re-reads: a reply written in the same
    # message may still arrive (the tests shorten the pause with REFUSE_REREAD_SLEEP).
    Q4_MSG=""
    for attempt in 0 1 2 3; do
        Q4_MSG=$(q4_owed)
        case $Q4_MSG in
            "") break ;;
            B:*) body=${Q4_MSG#B:}; Q4_MSG=$(q4_blind "${body%%$'\n'*}" "${body#*$'\n'}"); break ;;
        esac
        [ "$attempt" != 3 ] || break
        sleep "${REFUSE_REREAD_SLEEP:-1}"
    done
    Q4_MSG=${Q4_MSG#W:}
    if [ -n "$Q4_MSG" ]; then
        # Only a message that starts with / is held as a slash command until the turn ends. A /name inside a
        # sentence reaches the agent now: told to end the turn for it, an agent stopped mid-task (2026-11-24).
        if printf '%s\n' "$Q4_MSG" | grep -Eq '^[[:space:]]*/'; then
            SLASH_NOTE="A line above that starts with / is a slash command: Claude Code runs it only when this turn ends, so say you have seen it, finish the current step, and end the turn in text."
        else
            SLASH_NOTE="A /name inside the message is not a slash command and will not run by itself: after the reply, invoke it with the Skill tool."
        fi
        cat >&2 <<MSG
BLOCKED: the user sent a message while you were working, and you have not replied to it:

  ${Q4_MSG}

Reply to it in text first. Text written in the same message as a tool call is not seen until that call is made, so write the reply, then repeat this call. A question in it gets an answer, not an action (claude/rules/question-handling.md); an order in it, and the work already ordered, carry on after the reply. ${SLASH_NOTE}
MSG
        exit 2
    fi
fi
PATTERN=""
if { [ "$SHOW" = true ] || [ "$WORK" = true ]; } && [ -r "$PATTERN_FILE" ]; then PATTERN=$(head -n1 "$PATTERN_FILE"); fi
if [ -z "$PATTERN" ]; then SHOW=false; WORK=false; fi
# A choice question ("do we keep X or swap to Y") is answered with the verdict as text; a question after it asks back
# what the user asked. Only AskUserQuestion is refused for it, never a Skill, Agent or edit.
EITHER=""
# Trigger 5: how an impatient question opens, and what in the same prompt makes it an order after all.
PLAIN=""
[ "$WORK" = true ] && [ -r "$HERE/plain-question-pattern.txt" ] && PLAIN=$(head -n1 "$HERE/plain-question-pattern.txt")
OPENING='(?i)\A\s*(?:(?:claude|so|ok|okay)\b[\s,.:!]*){0,3}(?:why\b|how come\b|when\s+(?:will|are|do|did|is|does|can|would)\b)'
ORDER='(?i)\bwhy\s+(?:not\b|don.?t\s+(?:you|we|u)\b)|\bi\s+(?:said|told\s+(?:you|u)|asked|requested)\b|\bas\s+(?:i\s+)?(?:said|asked|requested)\b|(?:[,.!?;:\n]|\s-\s|\b(?:and|so|then|just)\b)\s*(?:(?:just|go)\s+)?(?:add|answer|apply|build|change|check|close|commit|continue|delete|deploy|do(?!\s+(?:you|we|i|they)\b)|drop|finish|fix|install|kill|make|merge|move|open|proceed|push|put|rebuild|remove|rename|restart|revert|rewrite|run|send|set|ship|spawn|start|stop|switch|try|undo|update|use|write)\b'
if [ "$SHOW" = true ] && [ "$TOOL" = AskUserQuestion ] && [ -r "$EITHER_FILE" ]; then EITHER=$(head -n1 "$EITHER_FILE"); fi
# A state-changing Bash, Edit or Write call with no pattern to test still runs the draft check, which needs the fence.
if [ "$SHOW" = false ] && [ "$WORK" = false ]; then grep -q '```' "$TRANSCRIPT" 2>/dev/null || exit 0; fi

# Prints "skip" when the call is allowed whatever is read next, "show<TAB><prompt time>" when the turn holds requested
# content ahead of this call, "draft<TAB><prompt time>" when it holds a fenced draft, "retry" when the prompt asks for
# content that is not seen (yet), "impatient<TAB><prompt time>" for a change after an impatient question. Return 3 when the transcript could not be read.
verdict() {
    local rows
    rows=$(python3 "$READER" "$TRANSCRIPT" --kinds user,assistant,agents,calls,tools,thinking --json --max-chars 400 2>/dev/null) || return 3
    printf '%s' "$rows" | jq -rs --arg pat "$PATTERN" --arg either "$EITHER" --argjson show "$SHOW" --argjson work "$WORK" \
        --arg plain "$PLAIN" --arg opening "$OPENING" --arg order "$ORDER" '
      def answered($turn; $from; $pred):
        [ range($from; $turn | length) as $i | $turn[$i]
          | select(.label | test($pred))
          | . as $c
          | select([ $turn[$i + 1:][] | select(.tool_use_id == $c.tool_use_id and (.label | test("^(TOOL-)?RESULT"))) ] | length > 0) ]
        | length;
      [ .[] | select(type == "object" and (.sidechain | not)) ] as $rows
      | ([ range(0; $rows | length) as $i | $rows[$i]
           | select(.group == "user" and .label == "USER" and .origin == "human" and (.meta | not)
                    and ((.text // "") | test("^\\s*<(bash-|local-command)") | not)) | $i ] | max // -1) as $p
      | if $p < 0 then "skip" else
        # A pasted image arrives as a leading "[Image #5]": strip it so "^why" and the like still anchor.
        ($rows[$p].text // "" | (capture("<command-args>(?<a>[\\s\\S]*)</command-args>").a // .)
         | sub("^(\\s*\\[Image #[0-9]+\\])+"; "")) as $prompt
        | ($rows[$p].time // "x") as $time
        | $rows[$p + 1:] as $turn
        | (if $work and $plain != "" and ($prompt | length) <= 400 and ($prompt | test($opening)) and ($prompt | test($plain))
              and ($prompt | test($order) | not)
              and ($turn | any((.label == "RESULT AskUserQuestion" and ((.text // "") | test("answered")))
                               or (.label == "USER(queued)" and (.meta | not)
                                   and ((.text // "") | test("^\\s*(<|Another Claude session sent|Stop hook feedback:|\\[Request interrupted)") | not)
                                   and ((.text // "") | test($plain) | not))) | not)
           then "impatient\t" + $time
           elif $work and ($prompt | test($pat)) then
            (if ([ $turn[] | select(.group == "assistant") ]
                 | any(((.text // "") | length) >= 200
                       or (((.text // "") | [ scan("(?m)^\\s*([-*•]|[0-9]+[.)])\\s+\\S|^\\s*\\|.*\\|") ] | length) >= 2)))
                # A question form the user answered is the newer instruction ("give me a toggle", then "Build it").
                or ($turn | any(.label == "RESULT AskUserQuestion" and ((.text // "") | test("answered"))))
             then "skip" else "work\t" + $time end)
          elif ($show | not) or (($prompt | test($pat) | not) and ($either == "" or ($prompt | test($either) | not))) then "skip" else
            (if ($prompt | test($pat)) then "show" else "either" end) as $k |
            ([ range(0; $turn | length) as $i | $turn[$i]
               | select((.group == "assistant" or .label == "NARRATION")
                        and (((.text // "") | length) >= 40
                             or ((.text // "") | test("(?m)^\\s*([-*•]|[0-9]+[.)])\\s+\\S|^\\s*\\|.*\\|")))) | $i ] | first // -1) as $t
            | if $t < 0 then "retry" else
              if answered($turn; $t + 1; "^(ASK|CALL Skill|SENDMSG|AGENT-SPAWN)$") > 0 then "skip" else $k + "\t" + $time end
              end
          end) as $s
        | if ($s | startswith("show") or startswith("either") or startswith("work") or startswith("impatient")) then $s else
          ([ range(0; $turn | length) as $i | $turn[$i]
             | select(.group == "user" and .origin != "human"
                      and (.label == "NOTIFY" or ((.text // "") | test("^\\s*(Stop hook feedback:|<task-notification|<agent-message)")))) | $i ] | max // -1) as $c
          | $turn[$c + 1:] as $open
          | ([ range(0; $open | length) as $i | $open[$i]
               | select(.group == "assistant" and ((.text // "") | test("(?m)^[ \\t]*```"))) | $i ] | first // -1) as $d
          | if $d >= 0 and answered($open; $d + 1; "^(CALL |ASK$|SENDMSG$|AGENT-SPAWN$)") == 0 then "draft\t" + $time else $s end
        end
      end' 2>/dev/null
}

OUT=""
for attempt in 0 1 2 3; do
    OUT=$(verdict); rc=$?
    [ "$rc" = 3 ] && exit 0
    case "$OUT" in show*|either*|draft*|work*|impatient*) break ;; esac
    # Only the four tools wait for text still being written, and only when the prompt asked for content.
    [ "$OUT" = retry ] && [ "$attempt" != 3 ] || exit 0
    sleep "${REFUSE_RETRY_SLEEP:-1}"   # the tests set it to 0
done
KIND=${OUT%%$'\t'*}
STAMP=${OUT#*$'\t'}
[ -n "$STAMP" ] || exit 0

DIR="${XDG_CACHE_HOME:-$HOME/.cache}/agents-shared/refuse-requested-content-before-tool-call"
KEY=$(printf '%s_%s' "${SESSION:-nosession}" "$STAMP" | tr -c 'A-Za-z0-9._-' '_')
[ -e "$DIR/$KEY" ] && exit 0
mkdir -p "$DIR" 2>/dev/null && : > "$DIR/$KEY" 2>/dev/null || exit 0

if [ "$KIND" = impatient ]; then
cat >&2 <<MSG
BLOCKED: the user asked a question. Answer it in text and end the turn: it authorizes no change and drops no step, however impatient it sounds (claude/rules/question-handling.md). If this call only reads to find that answer, repeat it, then answer.
MSG
elif [ "$KIND" = work ]; then
cat >&2 <<MSG
BLOCKED: you were asked to show content and have not delivered it: this call changes state before the content is in the turn. Deliver the requested content as text first (the list, table or answer itself; a short announcement does not count), then continue with the work. Content written in the same message as a tool call can be stored, and shown, as a short summary, and then it is not counted as delivered. Reading calls (ls, cat, grep, git status or log) that gather the data for the answer are fine.
MSG
elif [ "$KIND" = either ]; then
cat >&2 <<MSG
BLOCKED: the user asked which of two ways to go, and you answered: asking them to choose now hands their own question back to them. Do not offer the options, the recommended one included. End this turn with your answer as plain text and no tool call; they reply if they disagree. Anything else unfinished is one plain line in that text, with no offer.
MSG
elif [ "$KIND" = draft ] && [ "$TOOL" = AskUserQuestion ]; then
cat >&2 <<MSG
BLOCKED: you wrote a fenced block before a question. Text before a tool call can be collapsed on the user's screen to one line. If the block is what the question is about (a sketch, a layout, a wording), move it into the question, an option's preview or the question text, and re-issue the call now. If it is a message for the user to copy, end this turn on it with no tool call. Never promise the question for a later message: you write only after the user does.
MSG
elif [ "$KIND" = draft ]; then
cat >&2 <<MSG
BLOCKED: you wrote a copy-ready draft (a fenced code block) in the same turn as a tool call. Text before a tool call can be collapsed on the user's screen to one line, so the draft may never be seen. End this turn with the draft as the last text and no tool call; the work waits for the user's reply and is never announced for later.
MSG
else
cat >&2 <<MSG
BLOCKED: you were asked to show content and wrote it in the same turn as a tool call. Text before a tool call can be collapsed on the user's screen to one line. End this turn with the content as plain text and no tool call (no proceed question needed). If a decision is also open, state it in that closing text as a plain statement. Do not promise a later message or question: you write only after the user does.
MSG
fi
exit 2
