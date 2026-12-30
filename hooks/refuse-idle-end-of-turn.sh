#!/bin/zsh
# Stop hook: refuse, once per turn, an end of turn that leaves the session idle with a next step untaken and
# unasked.
#
# The failure this prevents (2026-10-28, music-playground): a feature was finished and installed, and the turn
# ended on a report whose open items were the user's hardware steps. The user asked a research question; the
# answer pointed at the obvious next work, and the turn ended. The user asked "why have you stopped?"; the reply
# named "the choice that shapes it" in prose and ended again. Mined logs: 122 typed nudges ("continue", "why did
# you stop") in 66 sessions in a month, and /ask-open-decisions typed by hand 408 times in 34 days.
#
# It blocks ({"decision":"block"}) when the last assistant text
#   - offers work or poses a choice in prose ("want me to", "say the word", "if you'd like", "the choice is"),
#     whatever else holds (text inside quotation marks or backticks is not read: a reply that quotes a phrase to
#     explain it is not making the offer), or promises the question for later ("I'll ask all three in my next
#     message": the agent writes only after the user does, so that message never comes by itself); or
#   - ends the turn idle: no AskUserQuestion answered since the user's last typed prompt with no work after it,
#     no background work launched since that prompt still unreported, no background shell of this session still
#     running (scripts/list-session-background-shells.sh: a watcher launched turns ago is pending work too; the
#     transcript alone cannot tell a live old shell from one that never reported, 2026-10-28), and no last line
#     "Nothing left …" or "Done: … Open: …" (the closing line when something of the session is still open; also
#     "Open items:", or Done: and Open: on two lines). What follows "Open:" is read for offers like any other text,
#     and for work of the agent's own still to do ("I will write it next", "which I have not run yet"). An item that
#     names what it waits on ("once Dana confirms") is open, not parked, and another person's decision or reply named
#     there ("the decision is Dana's", "the next reply from legal") offers nothing.
# It lets the stop through when
#   - the reply's last text is a fenced block holding only a /compact command, over one line or several, with no prose
#     offer above it: the user copies it, so nothing may follow it (claude/skills/compact-time),
#   - the user typed a slash command during this turn (a USER(queued) row starting with "/"): Claude Code holds
#     such a message until the turn ends, while plain text is folded in mid-turn, so a refused stop keeps the
#     user waiting on their own command (2026-11-01: a /be-literal question sat queued 20+ minutes, and a refusal
#     here turned the turn's end into another question). Claude Code writes a queued slash command as an enqueue
#     record with no text, so a USER(queued) row with no text that the reader marks undelivered counts too, wherever
#     it sits: one typed during an earlier turn still waits behind this one (2026-12-17: /vet-fable, queued during a
#     previous turn, was refused here, since the "/" check saw only this turn's rows and no text),
#   - the reply ends asking the user to type a slash command ("type `/reload-plugins`"): it runs only once the turn
#     ends, so the turn must end in text (2026-11-13, inventory: an agent asked for /reload-plugins in a question,
#     acted on the answer, and the command sat queued behind its turn),
#   - the question the user just answered is followed only by a line that says the turn waits on them ("waits for
#     your go", "on your word"): it restates their answer, and a refusal would make the agent ask the same decision
#     again (2026-11-13, clo-remote: "Leave it until you say go", then "waits for your go" was refused and the
#     question came back; any other prose choice after an answer still blocks, with feedback saying it is closed),
#   - the user rejected an AskUserQuestion between their previous prompt and this one ("doesn't want to proceed"):
#     asking again repeats what they refused. A "[Request interrupted" marker is not a prompt,
#   - stop_hook_active is true (the session already continued once because of a Stop hook),
#   - an away stretch is open (hooks/refuse-stop-while-away.sh owns those turns, and they ask nothing),
#   - the user's last prompt tells it to stop ("stop", "that's all", "pause"),
#   - the user's last prompt is one question choosing between two ways (hooks/either-or-question-pattern.txt: "do we
#     keep X or swap to Y") and the turn ends in text: the answer is the verdict, and no question follows it,
#   - the user's last prompt asks to be walked through something (hooks/walk-through-request-pattern.txt) and the turn
#     ends in 40+ characters of text with no prose offer and no work of its own named as undone. Pasted blocks are cut
#     from the prompt first, and a turn that used Edit, Write or NotebookEdit does not pass this way,
#   - the user's last prompt asked to see content (hooks/show-request-pattern.txt: "list me", "show me", "where is",
#     "table", or a prompt opening with "explain", "why" or "how come") and the turn ends in 40+ characters of text with no prose offer: content is delivered as the last text
#     of a turn with no tool call, which asks nothing: the proceed question is asked after the user's reply, never
#     announced in it (hooks/refuse-requested-content-
#     before-tool-call.sh refuses the same content written before a tool call). Unless the prompt also says to
#     continue ("list me X and continue", hooks/continue-request-pattern.txt): then the text-only end passes only
#     when the turn armed something that resumes the work (a ScheduleWakeup, a Monitor, a background Agent or Bash call
#     since the prompt, or an earlier launch still unreported); otherwise it is refused once, with a message to arm a
#     wakeup (2026-11-13, session 4218922c-be05-4fef-8b66-67738a973da4: the list was delivered, the turn ended idle,
#     and the work the user said to continue never resumed),
#   - the reply lays out steps only the user can take: a line starting "Your steps" followed by a numbered list
#     ("1."), with no prose offer after it. Such steps are text on the user's screen, never a question
#     (claude/rules/asking-for-decisions.md; 2026-11-27: a refusal here turned a walk-through into "Where are you?"
#     questions with the steps folded inside). A bulleted report under the same heading is still judged. In such a
#     list, and over a walk-through's "Nothing for you now:" line, the bullets under "Later:" are not read for offers,
#   - a walk-through was asked anywhere in the session (the walk-me-through skill or command) and the last line is
#     "Nothing for you now: <who or what it waits on>", bold or not, with no work of the agent's own named as undone and
#     no Edit or Write in the turn,
#   - say-it-simpler was loaded by a Skill call or typed this turn, the turn made no other call than Read, Grep or Glob,
#     no prose offer is made and no work of the agent's own is named as next ("still open" is read as the subject's):
#     the restatement ends the turn, also on "Left out: ...",
#   - the session loaded the drafting skill (a Skill call whose skill name contains "draft-message" or "message-style") and the final
#     reply (the text after the turn's last tool call) holds a fenced block that is a message draft for the user (a greeting
#     opening, or an untagged / text / markdown block with a line of 4+ words and no code punctuation, not starting like a
#     shell command; links, addresses, code spans, spaced parentheses and commit-title prefixes are not code punctuation,
#     and on a greeting line only = ( { and a closing ; are),
#     whatever text follows its fence: the draft is on the user's screen, so it ends the turn (an offer in
#     the prose is still refused). A refused offer or
#     idle reply gets a first sentence asking to repeat drafts only when a draft written in this turn sits above a tool call
#     and the final reply does not hold it: text before a tool call is collapsed on the user's screen, text after none is not.
#     Provenance, 2026-12-19: the repeat was asked whenever a reply held a draft and did not end on its fence; over 32
#     firings in 11 sessions the draft was always already in the final reply with no tool call after it, and about 22 of
#     them put a second copy of it on the user's screen for nothing,
#   - the turn made no tool call and the reply has text and no prose offer: a conversational answer ends with the
#     answer, even a one-word one the user asked for (survey 2026-11-12, scripts/survey-stop-hook-refusals.py: of 66 idle refusals on such turns,
#     45 ended in a bare "Nothing left" or text only, 9 forced questions were rejected, 12 were useful),
#   - the reply's only offer or choice phrase sits inside a fenced block (``` or ~~~): a copy-ready message for the user
#     to hand on ("Tell me which of the hooks fired") is quoted text, not a prose offer to the user (2026-11-17),
#   - the transcript or the reader cannot be read: it never blocks on a read it could not make.
# It refuses, before any of these passes, a "Your steps:" list whose reason is a limit on agents ("agents can't start
# it", "not open to agents"): ordered work was handed back whole because one tool was closed, and nothing ran for hours.
# It refuses one more thing: with the drafting skill loaded, a "Nothing left" closing line that names drafts or replies
# ("all three drafts are written") over a reply holding no fenced block. Earlier turns are collapsed or scrolled away on
# the user's screen, so the closing line points at drafts the user cannot see; the drafts are repeated, then the line.
# Provenance, 2026-12-06: three message drafts written across turns ended up above a Stop-hook status line and behind
# closing lines that named them; the user: "well when i will see the drafts?". A line that says the drafts were sent,
# recorded, filed, posted or logged is about messages already out of the user's hands, and passes; so does one that says
# they were committed, pushed or opened: documents handed over as files or a page, not chat drafts (2026-12-06).
# A pull request in draft state ("#12 is a draft", "the draft PR") and replies the work waits on from other people
# are not message drafts either (2026-12-28: refused twice in one session with no unshown draft).
# A reply straight after an answered question (no call between the two) is judged against what the user picked in the
# questions answered since their last prompt: it is refused when an option was picked (not "Stop here" or "Leave it"; a
# typed answer is no pick) and the reply does not name that option. Named means the option's label is in the reply, or at
# least 0.6 of the label's words, or a line of the reply is its record, "<header>: ..." (the question's header first).
# The header counts only there, since a header is often the subject the reply talks about anyway, and only when one option
# of that question was picked: with two, it does not say which was done. A pick refused once is not refused again: a
# "Stop hook feedback" row naming the pick's time is in the transcript. The answers are read a second time, uncut, since
# the main read cuts results at 400 characters. Later replies are not judged: accounting for picks there is the agent's
# duty under the rule, not this hook's.
# Provenance: 2026-12-09 to 2026-12-24 every "Nothing left" or "Your steps" close was judged too, against the picks of the
# last three prompts. Of 105 such refusals in two weeks one caught an undone pick, straight after the answer; 34 came
# from a transcript that lagged the reply, 42 asked again for a pick an earlier reply had reported, 26 missed a pick
# reported in other words. The user chose this scope on 2026-12-24, knowing the case the wider check was written for (a
# picked test run never started, "Nothing left" two turns later, 2026-12-09) passes. Telling from tool calls whether a
# pick was started was tried on 2026-12-10 and again in the 2026-12-24 review, and errs one way or the other.
# Background work is an Agent spawn not set to run in the foreground or a SendMessage that resumed a sub-agent,
# both in any turn (a reviewer spawned two prompts back is still pending work); a Bash call with
# run_in_background or one whose timeout moved it to the background, a Monitor, ScheduleWakeup or CronCreate,
# in this turn; and a Workflow launched in any turn whose task notification has not come (a workflow runs for
# many turns, and its id is the "Task ID" of its launch result). Each launch is matched to its own report by id, never counted: a later hand-back or task notification
# naming its tool_use_id, its agent id (from the launch receipt) or its background id. A finished agent reports twice
# (hand-back and notification), so a count hides an unreported one; a resumed agent reports again under its old id,
# so only reports after the launch count. A call that a PreToolUse hook refused is not a launch (2026-11-15, session
# febd9451-1577-4fe8-a9c6-0aac5065db7b: two Agent calls refused by require-subagent-sizing.sh counted as running
# agents for five days, and every idle stop of the session passed).
# A close that passes (a last line "Nothing left …" or "Done: … Open: …") is also checked against exact facts, from
# scripts/collect-session-facts.py --exact-for-close: a file this session wrote that is uncommitted, or a commit of its
# own that is not pushed, in a repository of the owner's (the account of this checkout's origin, or no remote). A live
# shell is not one: a server the user is looking at is meant to stay up. It passes a reply that already says so (the
# closing line or the "Your steps:" block names the file, or the reply says "uncommitted", "not committed",
# "not pushed"), paths it reported before in this session, and any failure of the script. LOG ONLY for now: what it would refuse is appended to close-check.jsonl (session, paths, the
# closing line) and the stop passes; CLOSE_CHECK=refuse refuses, once per set of paths. It is switched on only if every
# logged case of the trial sessions is right (git's past state cannot be replayed, so this is the only check of it).
# No network, no model call.
#
# Covers claude/rules/end-every-turn-with-a-next-step.md. Cases: hooks/tests/run-refuse-idle-end-of-turn.sh.

HERE=${0:A:h}
READER=${TRANSCRIPT_READER:-$HERE/../scripts/extract-session-text.py}
OBLIGATION=${AWAY_OBLIGATION:-$HERE/../scripts/away-obligation}

FACTS=${SESSION_FACTS:-$HERE/../scripts/collect-session-facts.py}
CLOSE_CHECK=${CLOSE_CHECK:-log}

# The account a remote URL belongs to: the folder above the repository, in any URL form.
account_of() {
  local u=${1%/}
  u=${u%.git}; u=${u%/*}
  print -r -- "${(L)u##*[/:]}"
}

# The exact-facts check of a close (see the top of this file). Prints a block decision, or nothing.
close_check() {
  local line carried facts mine kind repo item url said log record
  local -a found
  # The last closing line, wherever it sits: a "Your steps:" block may follow it.
  line=$(print -r -- "$LAST" | grep -Ei '^[[:space:]*_>#-]*(nothing (else |more )?(is )?left([^[:alnum:]_]|$)|done:.*open( items)?:)' | tail -n1)
  [[ -n $line ]] || return 0
  # An item counts as said only where the closing line or the steps carry its name: a report names what it wrote.
  carried=$line$'\n'$(print -r -- "$LAST" | awk 'tolower($0) ~ /^[[:space:]*_>#-]*your steps/ {s=1} s')
  [[ -n $SESSION && -x $FACTS ]] || return 0
  # "nothing uncommitted" and "Uncommitted: none" claim the opposite, so they are cut before looking for a reply that
  # says so.
  said=$(print -r -- "${(L)LAST}" | sed -E \
    -e 's/(nothing|no|none)( [a-z]+){0,3} (uncommitted|not committed|not pushed)//g' \
    -e 's/(uncommitted|not committed|not pushed)( files| changes| commits)?[*_ ]*[:|=-][*_ ]*(nothing|none|zero|0)([^a-z0-9]|$)/\4/g')
  print -r -- "$said" | grep -Eq 'uncommitted|not committed|not pushed' && return 0
  facts=$("$FACTS" --session "$SESSION" --transcript "$TRANSCRIPT" --exact-for-close 2>/dev/null) || return 0
  mine=${CLOSE_CHECK_ACCOUNT:-$(account_of "$(git -C $HERE/.. remote get-url origin 2>/dev/null)")}
  while IFS=$'\t' read -r kind repo item; do
    [[ -n $item ]] || continue
    if [[ -n $(git -C "$repo" remote 2>/dev/null) ]]; then
      url=$(git -C "$repo" remote get-url origin 2>/dev/null)
      [[ -n $mine && $(account_of "$url") == ${(L)mine} ]] || continue
    elif [[ $kind == unpushed ]]; then
      continue
    fi
    [[ $carried == *"${item:t}"* ]] && continue
    found+=("$repo: $kind $item")
  done < <(print -r -- "$facts" | jq -r '(.uncommitted[]? | .repo as $r | .files[] | "uncommitted\t\($r)\t\(.)"),
    (.unpushed[]? | .repo as $r | .commits[] | "unpushed\t\($r)\t\(.)")' 2>/dev/null)
  (( ${#found} )) || return 0
  log=${CLOSE_CHECK_LOG:-${HOOK_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/agents-shared}/close-check.jsonl}
  record=$(jq -cn --arg s "$SESSION" --arg at "$(date +%Y-%m-%dT%H:%M:%S%z)" --arg mode "$CLOSE_CHECK" \
    --arg line "${line[1,300]}" --args '{at: $at, session: $s, mode: $mode, items: $ARGS.positional, line: $line}' "${found[@]}")
  # Once per set: every item already reported for this session means the reply was judged on them before.
  [[ -r $log ]] && jq -se --argjson r "$record" \
    '($r.items - [ .[] | select(.session == $r.session) | .items[] ]) | length == 0' $log >/dev/null 2>&1 && return 0
  mkdir -p ${log:h} && print -r -- "$record" >> $log
  [[ $CLOSE_CHECK == refuse ]] || return 0
  jq -cn --arg r "Your closing line says the work is finished, but this session's own changes are not: ${(j:; :)found}. Commit and push them if they are finished (claude/rules/commit-atomically-as-you-build.md). If they are left on purpose, add one line saying so. Your reply stays on screen: do not send it again." \
    '{decision: "block", reason: $r}'
}

INPUT=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
[[ $(print -rn -- "$INPUT" | jq -r '.stop_hook_active // false' 2>/dev/null) == true ]] && exit 0
SESSION=$(print -rn -- "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
TRANSCRIPT=$(print -rn -- "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
# The transcript lags the conversation: when Stop fires, the turn's final reply is often not written yet, and the
# reply before it would be judged instead (2026-10-30, notebook: three "Nothing left" replies refused). The payload
# carries the final reply; the transcript's last reply is only the fallback for a payload without it.
LAST=$(print -rn -- "$INPUT" | jq -r '.last_assistant_message // empty' 2>/dev/null)
# A closing line written as two, "Done: ..." and under it "Open: ...", is read as the one line it is.
LAST=$(print -r -- "$LAST" | awk '
  { l = tolower($0) }
  held != "" && l ~ /^[[:space:]*_>#-]*$/ { next }
  held != "" && l ~ /^[[:space:]*_>#-]*open( items)?[*_]*:/ { sub(/^[[:space:]]*([>#-][[:space:]]*)*/, ""); print held " " $0; held = ""; next }
  held != "" { print held; held = "" }
  l ~ /^[[:space:]*_>#-]*done[*_]*:/ && l !~ /open( items)?[*_]*:/ { held = $0; next }
  { print }
  END { if (held != "") print held }')
[[ -r $TRANSCRIPT && -r $READER ]] || exit 0
# settings.json gives this hook 15s
source $HERE/hook-deadline.zsh && watch_hook_deadline refuse-idle-end-of-turn 12 "$SESSION" && trap 'kill $DEADLINE_PID 2>/dev/null' EXIT

if [[ -n $SESSION && -x $OBLIGATION ]]; then
  STATE=$("$OBLIGATION" status --session "$SESSION" --json 2>/dev/null)
  [[ $(print -rn -- "$STATE" | jq -r '.open // false' 2>/dev/null) == true ]] && exit 0
fi

# Ordered work handed back under "Your steps:" because a tool is closed to agents. A limit on one tool is not a limit on
# the work, and the user may walk away believing it runs. A line whose reason needs the person (a password, a login, a
# device in the hand) is not read, nor are quotes and code; a reply that already says nothing runs until they act passes.
HANDED=$(print -rn -- "$LAST" | jq -Rrs '
  gsub("```[\\s\\S]*?```|`[^`\\n]*`|\"[^\"\\n]*\"|“[^”\\n]*”"; " ")
  | select(test("(^|\\n)[ \\t*_>#-]*your steps\\b[^\\n]*\\n(\\s*\\n)*[ \\t]*1[.)][ \\t]+\\S"; "i"))
  | select(test("nothing (runs|will run|starts|will start|happens|will happen|moves)\\b[^.\\n]{0,40}\\b(until|before)\\b"; "i") | not)
  | [ split("\n")[] | select(test("password|passcode|passphrase|log(ging)? ?in\\b|login|sign(ing)? ?in\\b|\\b2fa\\b|\\bmfa\\b|touch id|fingerprint|\\bdevice\\b|\\bcable\\b|\\bplug"; "i") | not)
      | match("\\bagents? (cannot|can not|can.t|may not|must not|never|(are|is) not (allowed|permitted)|(aren|isn).t (allowed|permitted))\\b|\\b(not open|closed|off.limits) to agents\\b"; "i").string ]
  | first // empty' 2>/dev/null)
if [[ -n $HANDED ]]; then
  jq -cn --arg p "$HANDED" '{decision: "block", reason: "You are handing ordered work back to the user because of a limit on agents (\"\($p)\") (claude/rules/end-every-turn-with-a-next-step.md). A limit on one tool is not a limit on the work, and a rule against acting on your own initiative does not cover what the user ordered. Do every part another permitted route allows, now; never get round the limit itself. If no part is left, send the reply again opening with: nothing runs until you do step 1."}'
  exit 0
fi

SHOW_PATTERN=""
[[ -r $HERE/show-request-pattern.txt ]] && SHOW_PATTERN=$(head -n1 $HERE/show-request-pattern.txt)
EITHER_PATTERN=""
[[ -r $HERE/either-or-question-pattern.txt ]] && EITHER_PATTERN=$(head -n1 $HERE/either-or-question-pattern.txt)
CONTINUE_PATTERN=""
[[ -r $HERE/continue-request-pattern.txt ]] && CONTINUE_PATTERN=$(head -n1 $HERE/continue-request-pattern.txt)
QUESTION_PATTERN=""
[[ -r $HERE/plain-question-pattern.txt ]] && QUESTION_PATTERN=$(head -n1 $HERE/plain-question-pattern.txt)
WALK_PATTERN=""
[[ -r $HERE/walk-through-request-pattern.txt ]] && WALK_PATTERN=$(head -n1 $HERE/walk-through-request-pattern.txt)
OWN_WORK_PATTERN=""
[[ -r $HERE/own-pending-work-pattern.txt ]] && OWN_WORK_PATTERN=$(head -n1 $HERE/own-pending-work-pattern.txt)

ROWS=$(python3 "$READER" "$TRANSCRIPT" --kinds user,assistant,agents,calls,tools --launch-receipts --json --max-chars 400 2>/dev/null) || exit 0

VERDICT=$(print -r -- "$ROWS" | jq -rs --arg last "$LAST" --arg show "$SHOW_PATTERN" --arg either "$EITHER_PATTERN" --arg cont "$CONTINUE_PATTERN" --arg question "$QUESTION_PATTERN" --arg ownwork "$OWN_WORK_PATTERN" --arg walk "$WALK_PATTERN" '
  # "tell me when/if something happens", "your call" as a meeting or an owner ("on your call") and "which one" outside
  # a question offer nothing (2026-12-16: they made many of the needless refusals in two weeks).
  def offer: "say the word|say go ahead|(do you |would you )?want me to|would you like me to|shall i |should i (go|proceed|build|run|start|do|edit|add|make|commit|fix|wire|set)|let me know (if|when|whether|which)|(?<!will )(?<!ll )(?<!to )(?<!would )(?<!can )(?<!could )(?<!it )(?<!that )tell me (to|which)|tell me (if|when) (you want|you.d like|you.d rather|you prefer|you.re ready|i should)|ready (to (go|proceed) )?when you are|(?<!in )(?<!on )(?<!as )(?<!after )(?<!before )(?<!for )(?<!from )(?<!of )(?<!see )(?<!per )your call(?![a-z])|up to you|(waits?|waiting) (for|on) your (word|go|call|ok)|(?<!ends )(?<!ends only )on your (word|go-ahead|say-so)|(?:(?<![a-z] )|(?<=so ))the (choice|decision|question)( that [a-z ]+)? (is(?! in )|here is)|which one(?=[^.:\\n]*\\?)|which (would you|do you)|(in|with|on) (my|the|your) next (message|reply|turn|response)";
  # A message draft for the user: a fenced block opening like a message, or (with the drafting skill) an untagged,
  # text, markdown or md block holding a line of 4+ words with no code punctuation, not starting like a shell command.
  # Markdown links, bare addresses, code spans, a parenthesis after a space and a commit-title prefix ("fix(rest):") are
  # prose in a chat message, so they are taken out before the code test.
  def plainwords: gsub("\\[(?<t>[^\\]\\n]*)\\]\\([^()\\s]*\\)"; .t) | gsub("https?://[^\\s)]+"; "link") | gsub("`[^`\\n]*`"; "code")
    | gsub("(?<s>^|\\s)\\([^()\\n]*\\)"; .s) | sub("^(?<b>\\W*)(feat|fix|chore|refactor|docs|test|perf|build|ci|style|revert)(\\([^()]*\\))?!?:\\s*"; .b);
  def codelike: plainwords | test("[=({]|;\\s*$|&&|\\|\\||\\s\\|\\s|\\s--|\\$\\(");
  # A greeting line is chat already, so " -- " or a pipe in it is punctuation: only = ( { and a closing ; mark code.
  def greetingcode: plainwords | test("[=({]|;\\s*$");
  # A list of steps for the user: a "Your steps" line with a numbered 1 under it.
  def steplist: test("(^|\\n)[ \\t*_>#-]*your steps\\b[^\\n]*\\n(\\s*\\n)*[ \\t]*1[.)][ \\t]+\\S"; "i");
  # The bullets under a "Later:" line, blanked in place so the length of the reply stays the same. One pass over the
  # lines: a gsub per character took 2.4 s at 400 bullets. State 1 is the header (blank lines may follow), 2 the list.
  def blanklater:
    [ foreach split("\n")[] as $x ({s: 0};
        if ($x | test("^[ \\t*_>#-]*later[*_]*:[*_]*[ \\t]*$"; "i")) then {s: 1, line: $x}
        elif .s > 0 and ($x | test("^([ \\t]*[-*+][ \\t]|[ \\t]{2,}[^ \\t])")) then {s: 2, line: ($x | " " * length)}
        elif .s == 1 and ($x | test("^[ \\t]*$")) then {s: 1, line: $x}
        else {s: 0, line: $x} end;
        .line) ] | join("\n");
  # The last 600 characters, quoted words and code spans blanked: where an offer is looked for.
  def lastpart: .[(length - 600 | if . < 0 then 0 else . end):] | gsub("\"[^\"]*\"|`[^`]*`|“[^”]*”"; " ");
  def draftblock($skill): (.[0] | ascii_downcase | test("^\\s*(text|markdown|md)?\\s*$")) as $plain
    | (.[1] | split("\n") | map(select(test("\\S")) | sub("^\\s+"; "")) ) as $lines
    | ($lines | length) > 0
      and ( (($lines[0] | test("^(hi|hello|hey|dear|thanks|thank you|merhaba|selam|selamlar|good (morning|afternoon|evening))\\b|^[^\\W\\d_]+ (selamlar|merhaba)\\b|^@[^\\W\\d_][\\w.]*[ ,]+[^\\W\\d_]"; "i"))
              and ($lines[0] | greetingcode | not))
            or ($skill and $plain and ($lines[0] | test("^(/|~|\\$|cd |open |git )") | not)
                and any($lines[]; (plainwords | test("^\\S+(\\s+\\S+){3,}\\s*$")) and (codelike | not))) );
  def fences: [ scan("(?:^|\n)[ \\t]*```([^\n]*)\n([\\s\\S]*?)\n[ \\t]*```[ \\t]*(?=\n|$)") ];
  [ .[] | select(type == "object" and (.sidechain | not)) ] as $rows
  | any($rows[]; .group == "calls" and .tool == "Skill" and ((.input.skill // "") | tostring | test("draft-message|message-style"))) as $skill
  | ([ range(0; $rows | length) as $i | $rows[$i]
       | select(.group == "user" and .label == "USER" and .origin == "human" and (.meta | not)
                and ((.text // "") | test("^\\s*<(bash-|local-command)") | not)
                and ((.text // "") | test("^\\s*\\[Request interrupted") | not)) | $i ]) as $prompts
  | ($prompts | max // -1) as $p
  | ($prompts | if length > 1 then .[-2] else -1 end) as $prevPrompt
  # A question the user rejected between the previous prompt and this one: asking again repeats what they refused
  # (2026-11-12, notebook: three refusals in a row after two rejected questions; the interrupt marker had also been
  # read as a fresh prompt, so the rejected question fell outside the turn).
  | ([ $rows[$prevPrompt + 1:(if $p < 0 then 0 else $p end)][] | select(.label == "RESULT AskUserQuestion"
       and ((.text // "") | test("doesn.t want to proceed"))) ] | length > 0) as $rejected
  | if $p < 0 then "pass" else
    # A pasted image arrives as a leading "[Image #5]": strip it, as refuse-requested-content-before-tool-call.sh does.
    ($rows[$p].text // "" | (capture("<command-args>(?<a>[\\s\\S]*)</command-args>").a // .)
     | sub("^(\\s*\\[Image #[0-9]+\\])+"; "")) as $prompt
    | $rows[$p + 1:] as $turn
    | (if $last != "" then $last else [ $turn[] | select(.group == "assistant") | .text ] | last // "" end) as $text
    # Fenced blocks (``` or ~~~, an unclosed one runs to the end) are handed-over text, such as a first message for
    # another session, not an offer the user is asked to answer: the offer patterns never see them.
    | ($text | gsub("(^|\\n)[ \\t]*(?<m>```|~~~)[\\s\\S]*?(\\n[ \\t]*\\k<m>[^\\n]*|$)"; "\n")) as $unfenced
    # What follows "Open:" may speak of another person\u2019s decision or reply: those words offer nothing there. It is
    # blanked at the same length, so the last 600 characters stay where they were.
    | ($unfenced | gsub("(?<a>(^|\\n)[ \\t*_>#-]*done[*_]*:[^\\n]*\\bopen( items)?[*_]*:)(?<b>[^\\n]*)";
         .a + (.b | gsub("(?<w>the (choice|decision|question)( that [a-z ]+)? is|(?<!my )next (message|reply|turn|response)|tell me which)";
           " " * (.w | length); "i")); "i")) as $unfenced
    | ($unfenced | lastpart) as $tail
    # A walk-through asked anywhere in the session, by its command or a Skill call: later turns go on with it.
    | (any($rows[];
         (((.label // "") | test("^USER")) and ((.text // "") | test("<command-name>/?walk-me-through<")))
         or (.group == "calls" and .tool == "Skill" and ((.input.skill // "") | tostring | test("walk-me-through"))))) as $walked
    # "Safe to close." or "Yours by ..." set on its own line under the closing line belongs to it.
    | ([ $text | split("\n")[] | select(test("\\S")) ]
       | until(length < 2 or (.[-1] | test("^[\\s*_>#`-]*((not )?safe to close|yours by)\\b"; "i") | not); .[:-1])
       | last // "") as $lastLine
    | ($walked and ($lastLine | test("^[\\s*_>#-]*nothing for you (right )?now[*_]*:[\\s*_]*\\S"; "i"))) as $nothingNow
    # The closing "Nothing left" or "Done: … Open:" line, the numbered items of a "Your steps:" list and the bullets under
    # "Later:" in such a list, or over the "Nothing for you now:" line of a walk-through, are formats the rules ask for, never offers
    # ("Nothing left: the question is answered",
    # "3. Tell me when it is done", "- After the login: let me know when the page loads"). "If you want" offers
    # only in a sentence where the agent speaks of itself ("If you want, I can..."), not in a description ("the
    # slider is there if you want an offset"). 2026-12-06: 12 false offers made the agent re-send whole replies.
    # Of a "Done: ... Open: ..." line only what is done is cut: an offer parked after "Open:" is still an offer.
    | ((if $nothingNow or ($text | steplist) then ($unfenced | blanklater | lastpart) else $tail end)
       | gsub("(^|\\n)[ \\t*_>#-]*((nothing (else |more )?(is )?left\\b)[^\\n]*|done[*_]*:[^\\n]*\\bopen( items)?[*_]*:)"; "\n"; "i")
       | if ($text | steplist) then gsub("(^|\\n)[ \\t]*[0-9]+[.)][^\\n]*"; "") else . end) as $scan
    | ([ $scan | match(offer; "gi") | .string ] | last
       // ([ $scan | splits("(?<=[.!?])\\s+|\\n") | select(test("\\b(I|I.(ll|d|m)|me)\\b"))
             | match("if you.?d like|if you want|if you prefer"; "gi") | .string ] | last)
       // "") as $phrase
    # A question promised for later ("Next I will ask that", "I will ask whether"): the agent writes only after the user
    # does, so it never comes. First person only; judged only while nothing of the session is still running, since a
    # notification does wake it (2026-12-09: a question a hook refused was followed by such a promise).
    | ([ $scan | match("\\bi.?(ll| will) ask (you |again )?(it|them|those|that|this|both|whether|which|if|about)\\b"; "gi") | .string ]
       | last // "") as $promise
    # A question a PreToolUse hook refused never reached the user, so it does not count as asked.
    | ([ range(0; $turn | length) as $i | select($turn[$i].label == "RESULT AskUserQuestion"
           and (($turn[$i].text // "") | test("^\\s*PreToolUse:[A-Za-z_]+ hook error") | not)) | $i ] | max // -1) as $a
    | ([ $turn[$a + 1:][] | select(.group == "calls" or .label == "AGENT-SPAWN" or .label == "SENDMSG") ] | length) as $workAfterAsk
    | ([ $turn[] | select(.group == "calls" or .label == "AGENT-SPAWN" or .label == "SENDMSG" or .label == "ASK") ] | length) as $turnCalls
    # Reports and launches are indexed over the whole transcript: a sub-agent spawned, or resumed, in an earlier
    # turn is still pending work until its report comes (2026-11-05, link-keeper: a reviewer spawned two prompts
    # back was running, and three stops were refused as idle). The other kinds count only within this turn.
    # Reports, receipts and refusals are looked up by id, never rescanned per launch: a scan per launch took 48s on a
    # session with 742 spawns, past the hook timeout, so the hook was killed on every stop (2026-12-16).
    | (reduce range(0; $rows | length) as $i ({}; $rows[$i] as $r
         | if $r.group != "user" then . else
             reduce ($r.text // "" | capture("<agent-message from=\"(?<id>[^\"]+)\"").id, capture("<task-id>(?<id>[^<]+)</task-id>").id,
                     capture("<tool-use-id>(?<id>[^<]+)</tool-use-id>").id) as $id (.; .[$id] = $i) end)) as $reportedAt
    # A call a PreToolUse hook refused, or the user rejected, launched nothing and will never report: an Agent call
    # counts only once its launch receipt (the result naming its agentId) is there, and the other kinds do not count
    # when their result is a hook refusal.
    | (reduce ($rows[] | select((.label // "") | test("RESULT")) | select((.text // "") | test("^\\s*PreToolUse:[A-Za-z_]+ hook error"))
         | .tool_use_id // empty) as $id ({}; .[$id] = true)) as $refused
    | (reduce ($rows[] | select(.label == "RESULT Agent")) as $x ({};
         reduce ($x.text // "" | capture("agentId: (?<id>[A-Za-z0-9]+)").id) as $id (.; .[$x.tool_use_id // ""] += [ $id ]))) as $receipts
    | ([ range(0; $rows | length) as $i | $rows[$i] as $r
         | if $r.label == "AGENT-SPAWN" and $r.input.run_in_background != false then
             ($receipts[$r.tool_use_id // ""] // []) as $receipt
             | if ($receipt | length) == 0 then empty else { i: $i, keys: ([ $r.tool_use_id ] + $receipt) } end
           elif $r.label == "RESULT SendMessage" and (($r.text // "") | test("resumedAgentId")) then
             { i: $i, keys: ([ $r.tool_use_id ] + [ $r.text | capture("\"resumedAgentId\":\\s*\"(?<id>[^\"]+)\"").id ]) }
           elif $i <= $p then empty
           elif $r.group == "calls" and $refused[$r.tool_use_id // ""] then empty
           elif $r.group == "calls" and $r.tool == "Bash" and ($r.input.run_in_background // false) == true then { i: $i, keys: [ $r.tool_use_id ] }
           elif $r.group == "calls" and ($r.tool == "Monitor" or $r.tool == "CronCreate") then { i: $i, keys: [ $r.tool_use_id ] }
           elif $r.group == "calls" and $r.tool == "ScheduleWakeup" and (($r.input.stop // false) | not) then { i: $i, keys: [] }
           elif $r.label == "TOOL-RESULT Bash" and (($r.text // "") | test("moved to the background \\(ID:")) then
             { i: $i, keys: ([ $r.tool_use_id ] + [ $r.text | capture("background \\(ID: (?<id>[^)]+)\\)").id ]) }
           else empty end ]) as $launches
    | ([ $launches[] | . as $l
         | select(any($l.keys[] | strings; ($reportedAt[.] // -1) > $l.i) | not) ]
       | length) as $pending
    | ([ range(0; $rows | length) as $i | $rows[$i]
         | select(.label == "TOOL-RESULT Workflow" and ((.text // "") | test("Task ID: ")))
         | { i: $i, id: (.text | capture("Task ID: (?<id>[A-Za-z0-9_-]+)").id) } ]) as $workflows
    | (reduce range(0; $rows | length) as $i ({}; $rows[$i] as $r
         | if $r.group != "user" then . else
             reduce ($r.text // "" | scan("<task-id>([^<]+)</task-id>") | .[0]) as $id (.; .[$id] = $i) end)) as $taskAt
    | ([ $workflows[] | select(($taskAt[.id] // -1) <= .i) ]
       | length) as $workflowsPending
    # Work of its own named after "Open:" of the closing line, as work it will still do or has not done yet.
    | (if ($lastLine | test("^[\\s*_>#-]*done[*_]*:.*\\bopen( items)?[*_]*:"; "i")) then
         ([ $lastLine | sub("^.*?\\bopen( items)?[*_]*:"; ""; "i")
           # One item at a time: an item that names what it waits on ("once Dana confirms") is open, not parked.
           | splits("(?<=[.!?;])\\s+")
           | select(test("\\b(once|after|when|until|as soon as)\\s+(?!I\\b)\\w|\\b(waits?|waiting) (on|for)\\b|\\bpending\\b|\\bblocked (on|by)\\b|\\bdepends on\\b"; "i") | not)
           | match("\\bi(.?ll| will)( now| also| then| next)? (check|look|search|read|push|commit|fix|update|correct|write|add|run|draft|log|deploy|build|test|send|open|do|start|finish|merge|install)\\b|\\bi (have not|haven.?t|did not|didn.?t)\\b[^.;]{0,60}\\byet\\b"; "gi")
           | .string ] | last // "")
       else "" end) as $mine
    | (([ $turn[] | select(.label == "USER(queued)" and ((.text // "") | test("^\\s*/[A-Za-z]"))) ] | length > 0)
       or ([ $rows[] | select(.label == "USER(queued)" and (.text // "") == "" and .delivered == false) ] | length > 0)) as $slashQueued
    | if $slashQueued then "pass"
      elif ($text | .[(length - 600 | if . < 0 then 0 else . end):] | test("\\b(type|run|enter)s?\\s+`?/[a-z][\\w:-]*(?![\\w:-]|[/.][\\w~])"; "i")) then "pass"
      elif $phrase == "" and $promise != "" and $pending == 0 and $workflowsPending == 0 then "offer\t\($promise)"
      elif $phrase != "" then
        # An answered question with no work after it: a line that only says the turn waits on the user ("waits for
        # your go") restates the answer and passes; any other prose choice reopens a decision the user just made.
        if $a >= 0 and $workAfterAsk == 0 then
          if ($phrase | test("^(waits?|waiting) (for|on) your|^on your (word|go-ahead|say-so)"; "i")) then "pass"
          else "closed\t\($phrase)" end
        elif $rejected then "offerRejected\t\($phrase)"
        else "offer\t\($phrase)" end
      # A reply whose last text is a ready /compact command ends the turn: nothing may follow the block the user copies.
      elif ($text | test("(^|\\n)[ \\t]*```[^\\n]*\\n[ \\t]*/compact\\b(?:(?!\\n[ \\t]*```)[\\s\\S])*\\n[ \\t]*```\\s*$")) then "pass"
      elif ($prompt | length) < 60 and ($prompt | test("^\\s*(stop|stop here|that.?s (all|it)|enough|nothing else|pause|hold on|wait|no more|done for (now|today))\\b"; "i")) then "pass"
      elif $rejected then "pass"
      # A reply straight after an answered question has to account for what was just picked.
      elif $a >= 0 and $workAfterAsk == 0 then
        # The "Nothing left" line is cut from $scan, so a waiting line written as that line is read here.
        if ($lastLine | test("(waits?|waiting) (for|on) your (word|go|call|ok)|on your (word|go-ahead|say-so)"; "i")) then "pass"
        else "pickcheck" end
      # Steps for the user end the turn.
      elif ($text | steplist) then "pass"
      # "Walk me through" with no step of theirs: the reply says so and what it waits on ("Nothing for you now: ...").
      elif $nothingNow and $ownwork != "" and ($tail | test($ownwork) | not)
           and ([ $turn[] | select(.group == "calls" and (.tool == "Edit" or .tool == "Write" or .tool == "NotebookEdit")) ] | length) == 0 then "pass"
      # say-it-simpler restates an earlier answer: the turn that loaded it, or was typed as it, ends on the restatement,
      # which may close on "Left out: ...". Only when the turn did nothing but load it and read: after shell work, an
      # edit or a launch it is an ordinary ending. Work of its own that the reply names as next still counts; "still
      # open" does not, since a restated status says that about its subject.
      elif (($rows[$p].text // "" | test("<command-name>/?say-it-simpler<"))
            or any($turn[]; .group == "calls" and .tool == "Skill" and ((.input.skill // "") | tostring | test("say-it-simpler"))))
           and all($turn[] | select(.group == "calls" or .label == "AGENT-SPAWN" or .label == "SENDMSG" or .label == "ASK");
                   .group == "calls" and (.tool == "Read" or .tool == "Grep" or .tool == "Glob"
                     or (.tool == "Skill" and ((.input.skill // "") | tostring | test("say-it-simpler")))))
           and $mine == ""
           and $ownwork != "" and ($tail | gsub("still (open|pending|undecided|unchecked|untested)"; ""; "i") | test($ownwork) | not)
           and ($text | test("\\S")) then "pass"
      # Drafts for the user in the final reply are on screen: the turn ends on them, whatever note follows the fence.
      elif $skill and ($text | fences | any(.[]; draftblock($skill))) then "pass"
      # A closing line that names drafts over a reply with no fenced block points at text the user cannot see.
      elif $skill and ($lastLine | test("^[\\s*_>#-]*(nothing (else |more )?(is )?left\\b|done[*_]*:.*\\bopen( items)?[*_]*:)"; "i"))
           # What follows "Open:" is not delivered, so it names no draft the user should see here.
           and ($lastLine | sub("\\bopen( items)?[*_]*:.*$"; ""; "i") | gsub("\\bdraft (pr|pull request)s?\\b|#[0-9]+ (is|stays|remains) (still )?(a|in) draft\\b|\\bwait(s|ing)? (on|for) [^.;:]*"; ""; "i")
                | test("\\bdrafts?\\b|\\brepl(y|ies)\\b"; "i"))
           and ($lastLine | test("\\b(sent|recorded|filed|posted|logged|committed|opened|pushed)\\b"; "i") | not) and ($text | contains("```") | not) then "draftsNamed"
      elif $show != "" and ($prompt | test($show)) and ($text | length) >= 40 then
        # "list me X and continue": the content is delivered, but the work the user said to continue needs something
        # armed that resumes it, or the session sits idle with authorized work left.
        if $cont != "" and ($prompt | test($cont))
           and ([ $turn[] | select((.group == "calls" and (.tool == "ScheduleWakeup" or .tool == "Monitor"
                                                           or (.tool == "Bash" and (.input.run_in_background // false) == true)))
                                   or (.label == "AGENT-SPAWN" and .input.run_in_background != false)) ] | length) == 0
           and $pending == 0 and $workflowsPending == 0
        then "continue" else "pass" end
      # "do we keep X or swap to Y": the answer is the verdict, and it ends the turn as text with no question.
      elif $either != "" and ($prompt | test($either)) and ($text | test("\\S")) then "pass"
      # A plain question ("whats left", "should I delete it", "how do i disable its notifs"), answered in 40+ characters
      # after reads, ends with the answer, unless the reply names work of its own still undone ("I have not searched
      # Notion yet", "Still pending: ..."): that one is still refused, since the refusal is what gets it done or asked.
      elif $question != "" and $ownwork != "" and ($prompt | length) <= 400 and ($prompt | test($question))
           and ($text | length) >= 40 and ($tail | test($ownwork) | not) then "pass"
      # "walk me through": the explanation or the steps end the turn, even after the skill call and reads.
      elif $walk != "" and $ownwork != ""
           and ($prompt | gsub("<pasted_content[^>]*>[\\s\\S]*?(</pasted_content[^>]*>|\\z)"; " ") | test($walk))
           and ([ $turn[] | select(.group == "calls" and (.tool == "Edit" or .tool == "Write" or .tool == "NotebookEdit")) ] | length) == 0
           and ($text | length) >= 40 and ($tail | test($ownwork) | not) then "pass"
      elif $turnCalls == 0 and ($text | length) > 0 and ($show == "" or ($prompt | test($show) | not)) then "pass"
      elif $pending > 0 or $workflowsPending > 0 then "pass"
      elif ($lastLine | test("^[\\s*_>#-]*nothing (else |more )?(is )?left\\b"; "i")) then
        # A "Nothing left" line that itself says something is undone, blocked or refused is not that: 2026-11-15,
        # "Nothing left ... Only the opening of the browser is undone" passed while the link the user asked for was never opened.
        if ($lastLine | test("\\b(undone|not (yet )?(done|opened|deployed|built|delivered|shown)|blocked|refused|could not|couldn.t)\\b"; "i")) then "undone" else "pass" end
      # "Done: … Open: …" names what is left, so a blocked or refused item on it is stated, not hidden.
      # Work of its own that it says it will still do, or has not done yet, is no open item: it is done now.
      elif ($lastLine | test("^[\\s*_>#-]*done[*_]*:.*\\bopen( items)?[*_]*:"; "i")) then
        if $mine != "" then "parked\t\($mine)" else "pass" end
      else "idle" end
    # A draft written in this turn and followed by a tool call is collapsed on the screen of the user; unless the final reply
    # holds it again, the refusal asks for it to be repeated.
    | ([ range(0; $turn | length) as $i | select($turn[$i].group == "calls" or $turn[$i].label == "AGENT-SPAWN"
           or $turn[$i].label == "SENDMSG" or $turn[$i].label == "ASK") | $i ] | max // -1) as $lastCall
    | (([ $turn[$lastCall + 1:][] | select(.group == "assistant") | .text // "" ] + [ $text ]) | join("\n")) as $final
    | if . != "pass" and $skill
         and any(range(0; $turn | length) as $i | $turn[$i]
                 | select(.group == "assistant") | (.text // "") | fences[] | select(draftblock($skill))
                 | select(.[1] as $body | $final | contains($body) | not)
                 | $i;
                 . as $d | any($turn[$d + 1:][]; .group == "calls" or .label == "AGENT-SPAWN" or .label == "SENDMSG" or .label == "ASK"))
      then . + "\u0001drafts" else . end
    end' 2>/dev/null) || exit 0
DRAFTS=0
if [[ $VERDICT == *$'\001drafts' ]]; then DRAFTS=1; VERDICT=${VERDICT%$'\001drafts'}; fi
[[ $VERDICT == pass ]] && { close_check; exit 0 }
[[ -n $VERDICT ]] || exit 0
# Every option picked since the last typed prompt has to be named in a reply that follows the answer with no work done, so
# the reply says what became of it (2026-12-21: picked fixes stalled behind a second question). Named means the option's
# label is in the reply, or at least 0.6 of the label's words of three letters or more are, or a line is the question's
# "<header>: ..." record (see the top of this file). Read here, uncut: the verdict
# pass above cuts results to 400 characters, past which an answer is lost.
if [[ $VERDICT == pickcheck ]]; then
  VERDICT=$(python3 "$READER" "$TRANSCRIPT" --kinds user,assistant,agents,calls,tools --json --max-chars 0 2>/dev/null | jq -rs --arg last "$LAST" '
    [ .[] | select(type == "object" and (.sidechain | not)) ] as $rows
    | ($rows | length) as $n
    | ([ range(0; $n) as $i | $rows[$i]
         | select(.group == "user" and .label == "USER" and .origin == "human" and (.meta | not)
                  and ((.text // "") | test("^\\s*(<(bash-|local-command)|\\[Request interrupted)") | not)) | $i ]) as $prompts
    | ($prompts | last // 0) as $from
    | ([ range(0; $n) as $i | $rows[$i] | select(.label != "ASSISTANT") | $i ] | last // -1) as $lastOther
    # The payload has the final reply when the transcript does not yet (2026-12-24: two closes that named the pick refused).
    | ([ $rows[$lastOther + 1:][] | select(.label == "ASSISTANT") | .text // "" ] + [ $last ] | join("\n") | ascii_downcase) as $close
    | ([ $close | scan("[a-z0-9]{3,}") ] | unique) as $closeWords
    | [ $close | split("\n")[] | sub("^[\\s>#|*_`-]*([0-9]+[.)]\\s*)?"; "") | gsub("[*_`]"; "") ] as $closeLines
    | def named: (ascii_downcase | gsub("\\s*\\(recommended\\)\\s*"; "")) as $x
        | ($close | contains($x))
          or (([ $x | scan("[a-z0-9]{3,}") ] | unique) as $w
              | ($w | length) > 0 and ((($w - ($w - $closeWords)) | length) / ($w | length)) >= 0.6);
      def headed: (ascii_downcase | gsub("[*_`]"; "")) as $h | $h != "" and any($closeLines[]; startswith($h + ":"));
      [ range($from; $n) as $i | $rows[$i] | select(.label == "RESULT AskUserQuestion") as $r
        | select(($r.text // "") | test("doesn.t want to proceed") | not)
        | ([ $r.text | scan("\"=\"([^\"]*)\"") | .[0] ]) as $answers
        # Each pick with the header of its question, when it was the only pick of that question.
        | [ $rows[] | select(.label == "ASK" and .tool_use_id == $r.tool_use_id) | .input.questions[]?
            | (.header // "") as $h
            | [ .options[]?.label | select(. as $l | ($l | test("^(stop here|leave it)\\b"; "i") | not)
                                  and any($answers[]; (", " + . + ", ") | contains(", " + $l + ", "))) ] as $mine
            | $mine[] | { label: ., header: (if ($mine | length) == 1 then $h else "" end) } ] as $picked
        | select($picked | length > 0)
        | ($r.time // "") as $t
        # A pick refused once is not refused again: a "Stop hook feedback" row naming its time is in the transcript.
        | select(($t != "" and any($rows[$i + 1:][]; .group == "user" and .meta == true
                                   and ((.text // "") | startswith("Stop hook feedback")) and ((.text // "") | contains($t)))) | not)
        | [ $picked[] | select(((.label | named) or (.header | headed)) | not) | .label ] as $missing
        | select($missing | length > 0)
        | "picked\t\($t)\t\($missing | join("\", \""))" ] | last // "pass"' 2>/dev/null)
  [[ $VERDICT == pass ]] && { close_check; exit 0 }
  [[ -n $VERDICT ]] || exit 0
fi
# A background shell launched in an earlier turn and still alive is pending work; only the process table knows.
SHELLS=${SESSION_SHELLS_LISTER:-$HERE/../scripts/list-session-background-shells.sh}
if [[ $VERDICT == idle && -n $SESSION && -x $SHELLS ]]; then
  [[ -n $("$SHELLS" --session "$SESSION" 2>/dev/null) ]] && exit 0
fi

ASK="If this turn handed over a page or other output for the user to read, ask nothing about it: drop the offer and end with the closing line, which names <what, the link, opened> ('Nothing left: ...', or 'Done: ... Open: ...' when something of the session is still open). Work the user already ordered, picked or agreed to is never an option: do it now. Otherwise: Call AskUserQuestion now: first any open decision, then the proceed question (multiSelect): one option per unfinished part of what the user asked for that still waits for their word, recommended first and marked (Recommended), and last \"Stop here\"; a single item is a plain question with 'Do it' and 'Leave it'. A step only the user can take is never an option and is never asked about: when your own remaining work waits on such steps (a login, a reboot before a test), write all of them, numbered from 1, under a line 'Your steps:' as the last text, and end the turn there with no question. What the user does with a finished deliverable (upload, paste, send, deploy) is never an option, and neither is work nobody asked for. A step of the user's with a later date is never an option: record it and name it on the closing line. The ask-open-decisions skill, \"Collect\" step 3, has the format. Answering a question still authorizes no edits: offering the follow-up in the question is what replaces stopping."
if [[ $VERDICT == continue ]]; then
  REASON="The content is delivered, but the user also told you to continue, and nothing is armed that resumes that work (claude/rules/end-every-turn-with-a-next-step.md). Arm a ScheduleWakeup (or start the remaining work in the background: a background Agent or Bash call) so the work the user said to continue resumes; then end the turn."
elif [[ $VERDICT == draftsNamed ]]; then
  REASON="Your closing line names drafts, but this message does not show them: earlier turns are collapsed or scrolled away on the user's screen. Repeat every draft the line names, in full, each in its own fenced block, together as the last text, then the closing line."
elif [[ $VERDICT == closed* ]]; then
  PHRASE=${VERDICT#closed$'\t'}
  REASON="The user just answered a question, and your reply poses another choice in prose (\"$PHRASE\"). That decision is closed: do not ask it again, reworded or not. Reword the line as a plain statement and end the turn in text, or, if something different is genuinely open, ask only that with AskUserQuestion (claude/rules/end-every-turn-with-a-next-step.md)."
elif [[ $VERDICT == picked* ]]; then
  IFS=$'\t' read -r _ WHEN LABELS <<< "$VERDICT"
  REASON="Your reply ends the turn, but at ${WHEN:-an earlier point} the user picked \"$LABELS\" and this reply does not say what became of it (claude/rules/end-every-turn-with-a-next-step.md). A pick is an instruction: start it now, in this turn or in the background. If it was already done, or waits on something, say so for each pick by its label; a pick not done stays open, never under a 'Nothing left' line. This pick is not refused again."
elif [[ $VERDICT == undone ]]; then
  REASON="Your closing 'Nothing left' line itself names something undone, blocked or refused, so it is not a closing line (claude/rules/end-every-turn-with-a-next-step.md). Do the undone part now if you can; if a hook or the user's own step blocks it, close with 'Done: <what was delivered>. Open: <item>.' naming it, and ask with AskUserQuestion only if a decision is open."
elif [[ $VERDICT == parked* ]]; then
  PHRASE=${VERDICT#parked$'\t'}
  REASON="What follows 'Open:' in your closing line is work of your own still to do (\"$PHRASE\") (claude/rules/end-every-turn-with-a-next-step.md). Open is for what cannot go on now: do it now, or name what it waits on. Your reply stays on screen as written: do not send it again."
elif [[ $VERDICT == offerRejected* ]]; then
  PHRASE=${VERDICT#offerRejected$'\t'}
  REASON="The user rejected your last question, so do not ask it again, reworded or not, and do not offer it in prose (\"$PHRASE\") (claude/rules/end-every-turn-with-a-next-step.md). Do the authorized work now; otherwise say in one line what is unfinished, with no offer and no question, and end the turn in text: that turn passes."
elif [[ $VERDICT == offer* ]]; then
  PHRASE=${VERDICT#offer$'\t'}
  REASON="Your reply ends by offering work or posing a choice in prose (\"$PHRASE\"), which leaves the user to re-type it (claude/rules/end-every-turn-with-a-next-step.md). Your reply stays on screen as written: do not send it again. Add only what is missing (the question, or one closing line). If the phrase offers nothing (it describes something, or is a step under 'Your steps:'), end with one line saying so. A question promised for a later message never arrives: you write only after the user does. If it is work already authorized or plainly in scope, do it now instead of asking. Otherwise: $ASK"
else
  KEEP=""
  (( DRAFTS )) || KEEP=" Your reply stays on screen as written: do not send it again."
  REASON="You are ending the turn idle: nothing was asked since the user's last prompt (or work followed the answer), no background work is pending, and the reply does not end with a closing line (claude/rules/end-every-turn-with-a-next-step.md).$KEEP The user does not want turns that stop for no reason. Do one of these: (1) if authorized work remains that you can do, including anything you said you would do next, do it now; (2) otherwise $ASK (3) if nothing the user asked for is left, end with one line: 'Nothing left: <what was delivered>.' when nothing at all is open in this session, or 'Done: <what was delivered>. Open: <item>; <item>.' when something is. Do not list the user's own use of the deliverable before it."
fi
if (( DRAFTS )) && [[ $VERDICT == idle || $VERDICT == offer* ]]; then
  REASON="A message draft you wrote earlier in this turn sits above a tool call, where the user's screen collapses it. Whatever else you do, repeat every such draft, each in its own fenced block, in your final reply, with no tool call after them. $REASON"
fi
jq -cn --arg r "$REASON" '{decision: "block", reason: $r}'
