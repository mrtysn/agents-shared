#!/bin/zsh
# Stop hook: when a reply re-drafts a message the user sends, after the user answered the previous draft, ask once
# that the correction be recorded as a lesson before the turn ends; and refuse, once, a turn whose message draft was
# buried under tool calls that a Stop hook sent it on to make.
#
# Text written before a tool call is collapsed on the user's screen; text with no tool call after it is not. So neither
# check asks for a draft to be repeated unless a tool call follows it. Provenance, 2026-12-19: both checks asked for the
# repeat whenever the final text was not the draft's closing fence; over 32 firings (with refuse-idle-end-of-turn.sh's
# draft prefix) in 11 sessions the draft was always already in the final reply with no tool call after it, and about 22
# of them put a second copy of it on the user's screen for nothing.
#
# The failure the lesson check prevents: the user corrects a drafted message, the agent fixes that draft, and the
# lesson is lost; the next draft in another session makes the same mistake. A shell hook cannot tell whether a
# prompt is a correction, but a revision has a shape: a message draft, then a typed prompt, then another message draft.
#
# It stays quiet when this turn already edited or committed the file that holds lessons, and when the drafts are the
# previous ones word for word (2026-12-16: most needless refusals in two weeks were one or the other).
#
# The lesson check fires when all of these hold:
#   - stop_hook_active is false (the session is not already continuing because of a Stop hook),
#   - the last assistant text since the user's last typed prompt holds a message-shaped fenced block,
#   - the assistant text just before that prompt (after the prompt before it) also held one.
# Its reason asks for the draft to be repeated only if recording the lesson took tool calls, which collapse the draft
# above them; with no lesson recorded the draft is still on screen and is not sent again.
#
# The same test of "the last reply held a draft" runs when the user types: "--prompt", called by
# nudge-named-skills-and-stale-shells.sh with the UserPromptSubmit payload, prints one line asking that a correction be
# recorded before the new draft is shown (recording takes tool calls, which collapse a draft shown before them). A turn
# that carries that line is not asked again at its end. Provenance, 2026-12-29: of 5 lesson refusals since 12-19, 2 were
# corrections and printed the draft twice, 3 were not and added a line for nothing.
#
# The buried-draft check runs whatever stop_hook_active says, since it exists to catch the end of a turn a Stop hook
# continued. It fires when, since the user's last typed prompt, an assistant text held a message-shaped fenced block,
# a "Stop hook feedback:" row followed it, a tool call sits between that draft and the turn's final text, and the final
# text does not hold every draft that has a tool call after it (or comes before that call). It blocks once per turn: a
# feedback row carrying its own reason after the draft lets the stop through.
# Incident (2026-11-16): asked to finish a sentence in a message, the agent wrote the finished message as the last
# text; the lesson check then blocked the stop, the agent recorded the lesson with Read, Edit and a commit, and
# closed on a one-line report. The user: "I asked you to finish the sentence and you did not send the finished
# sentence to me in chat". refuse-requested-content-before-tool-call.sh exempts a draft followed by Stop-hook
# feedback, so nothing caught it.
#
# A fenced block is message-shaped when its first non-empty line opens like a message: a greeting (Hi, Hello,
# Hey, Dear, Thanks, Merhaba, Selam, "<Name> selamlar"…) or an @-mention followed by words, and the line holds no
# code punctuation (= ( { or a closing ;), once links, addresses, code spans, spaced parentheses and commit-title
# prefixes are taken out. A second recognizer applies only when the session loaded the drafting skill (a Skill
# call whose skill name contains "draft-message" or "message-style", anywhere in the transcript): a block with no language tag (or text,
# markdown, md) is a draft when it holds a line of 4+ words with none of = ( { && || " | " " --" $( or a closing ; and its first
# non-empty line does not start with / ~ $ "cd " "open " "git ". Any read failure lets the stop through. No network,
# no model call.
#
# Buried-draft details (2026-12-06):
#   - A queued row counts as the user having read the screen only when it is a message they typed: an empty row, an
#     agent message, a task notification or a "[SYSTEM NOTIFICATION" row (a sub-agent's completion) does not reset it.
#   - A draft followed by a Stop-hook feedback row is buried only when a tool call comes after the draft and before the
#     turn's final text; a status line or note after the drafts with no tool call between does not hide them
#     (2026-12-19). The final text is the payload's last_assistant_message when present (the transcript lags), else the
#     last assistant row. It passes when it holds the body of every draft block written since the user last read the
#     screen that has a tool call after it (whitespace-normalized), whatever text follows the fences.
#   - The reason says to repeat every such draft, each in its own fenced block, in the final reply.
# Provenance, 2026-12-06: three message drafts written across turns ended up above a Stop-hook status line and behind
# closing lines that named them; the user: "well when i will see the drafts?".
#
# Covers claude/rules/drafting-messages-for-the-user.md and the delivery line of
# claude/rules/end-every-turn-with-a-next-step.md. Cases: hooks/tests/run-note-lesson-on-revised-draft.sh.

HERE=${0:A:h}
READER=${TRANSCRIPT_READER:-$HERE/../scripts/extract-session-text.py}
BURIED_MARK="now sits above tool calls"
# "--prompt": called by nudge-named-skills-and-stale-shells.sh when the user types, before the reply is written. Prints
# one line when the last reply held a message draft, so a correction is recorded before the new draft is shown.
NOTE_MARK="Your last reply held a message draft."
MODE=stop
[[ ${1:-} == --prompt ]] && MODE=prompt

INPUT=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
ACTIVE=$(print -rn -- "$INPUT" | jq -r '.stop_hook_active // false' 2>/dev/null)
TRANSCRIPT=$(print -rn -- "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
[[ -r $TRANSCRIPT && -r $READER ]] || exit 0

# The transcript lags the turn's last reply; the payload carries it (see refuse-idle-end-of-turn.sh).
FINAL=$(print -rn -- "$INPUT" | jq -r '.last_assistant_message // empty' 2>/dev/null)
ROWS=$(python3 "$READER" "$TRANSCRIPT" --kinds user,assistant,calls,attachments --json --max-chars 0 2>/dev/null) || exit 0

VERDICT=$(print -r -- "$ROWS" | python3 -I -c '
import json, re, sys
active, mark, final_msg = sys.argv[1] == "true", sys.argv[2], sys.argv[3]
mode, note = sys.argv[4], sys.argv[5]
rows = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        r = json.loads(line)
    except ValueError:
        continue
    if not r.get("sidechain"):
        rows.append(r)
prompts = [i for i, r in enumerate(rows)
           if r.get("group") == "user" and r.get("origin") == "human" and not r.get("meta")]
if not prompts:
    print("pass"); sys.exit()
skill = any(r.get("group") == "calls" and r.get("tool") == "Skill"
            and re.search("draft-message|message-style", str((r.get("input") or {}).get("skill", ""))) for r in rows)
OPEN = re.compile(r"^(hi|hello|hey|dear|thanks|thank you|merhaba|selam|selamlar|good (morning|afternoon|evening))\b"
                  r"|^[^\W\d_]+ (selamlar|merhaba)\b|^@[^\W\d_][\w.]*[ ,]+[^\W\d_]", re.I)
NOT_PROSE = re.compile(r"[=({]|;\s*$|&&|\|\||\s\|\s|\s--|\$\(")
SHELLISH = re.compile(r"^(/|~|\$|cd |open |git )")
NOTHING_LEFT = re.compile(r"^[\s*_>#-]*nothing (else |more )?(is )?left\b", re.I)
COMMIT = re.compile(r"^(\W*)(feat|fix|chore|refactor|docs|test|perf|build|ci|style|revert)(\([^()]*\))?!?:\s*")
def plainwords(line):
    """The line as chat prose: a markdown link, a bare address, a code span, a parenthesis after a space and a
    commit-title prefix are not code. Same steps as plainwords in refuse-idle-end-of-turn.sh; change both."""
    line = re.sub(r"\[([^\]\n]*)\]\([^()\s]*\)", r"\1", line)
    line = re.sub(r"https?://[^\s)]+", "link", line)
    line = re.sub(r"`[^`\n]*`", "code", line)
    line = re.sub(r"(^|\s)\([^()\n]*\)", r"\1", line)
    return COMMIT.sub(r"\1", line)
def codelike(line):
    return bool(NOT_PROSE.search(plainwords(line)))
# A greeting line is chat already: only = ( { and a closing ; mark code there.
GREETING_CODE = re.compile(r"[=({]|;\s*$")
def blocks(text):
    """Closed fenced blocks as (tag, body lines), and whether the last non-empty line closes one.
    A Nothing left line after the last block, which refuse-idle-end-of-turn.sh asks for, keeps it closed."""
    out, inblock, tag, body, closed = [], False, "", [], False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            if inblock:
                out.append((tag, body)); inblock, closed = False, True
            else:
                inblock, tag, body = True, s[3:].strip().lower(), []
            continue
        if s and not (closed and not inblock and NOTHING_LEFT.search(s)):
            closed = False
        if inblock:
            body.append(line)
    return out, closed
def is_draft(tag, body, skill):
    first = next((l.strip() for l in body if l.strip()), None)
    if first is None:
        return False
    if OPEN.search(first) and not GREETING_CODE.search(plainwords(first)):
        return True
    if skill and tag in ("", "text", "markdown", "md") and not SHELLISH.search(first):
        return any(len(plainwords(l).split()) >= 4 and not codelike(l) for l in body)
    return False
def norm(body):
    return " ".join("\n".join(body).split())
def drafts_in(text):
    return [norm(b) for t, b in blocks(text)[0] if is_draft(t, b, skill)]
def drafted(text):
    return bool(drafts_in(text))
if mode == "prompt":
    # The prompt just typed may or may not be in the transcript yet; the reply before it is what counts.
    said = [i for i, r in enumerate(rows) if r.get("group") == "assistant"]
    calls = [i for i, r in enumerate(rows) if r.get("group") == "calls"]
    since = max([c for c in calls if said and c < said[-1]] + [p for p in prompts if said and p < said[-1]], default=-1)
    print("note" if skill and any(drafted(rows[i].get("text") or "") for i in said if i > since) else "pass"); sys.exit()
last = prompts[-1]
turn = list(enumerate(rows))[last + 1:]
said = [(i, r.get("text") or "") for i, r in turn if r.get("group") == "assistant"]
feedback = [(i, r.get("text") or "") for i, r in turn
            if r.get("group") == "user" and (r.get("text") or "").lstrip().startswith("Stop hook feedback:")]
calls = [i for i, r in turn if r.get("group") == "calls"]
# A message the user typed mid-turn means they read the screen up to there, so only a draft after the latest such
# message can be buried. A user row counts when it has text of its own: an empty row, an agent message, a task or
# system notification, a meta row (a skill expansion) and a Stop hook feedback row do not.
def typed(r):
    t = (r.get("text") or "").lstrip()
    return (r.get("group") == "user" and r.get("label") in ("USER", "USER(queued)") and not r.get("meta")
            and bool(t) and not t.startswith("<") and not t.startswith("[SYSTEM NOTIFICATION")
            and not t.startswith("Stop hook feedback:"))
seen = max([i for i, r in turn if typed(r)], default=last)
since = [(i, t) for i, t in said if i > seen]
draft = next((i for i, t in since if drafted(t)), None)
if draft is not None:
    fed = next((i for i, _ in feedback if i > draft), None)
    blocked = any(i > draft and mark in t for i, t in feedback)
    if fed is not None and not blocked:
        if final_msg:
            final_i, final_t = len(rows), final_msg
        elif said:
            final_i, final_t = said[-1]
        else:
            final_i, final_t = -1, ""
        # Only a tool call between a draft and the final text hides the draft; text after it with no call between does not.
        before_final = [i for i in calls if draft < i < final_i]
        if any(i > draft for i in calls) and not before_final:
            print("buried"); sys.exit()
        if before_final:
            # The final reply is every assistant text after the last tool call, the payload text included.
            after = [t for i, t in said if i > before_final[-1]] + ([final_msg] if final_msg else [])
            have = {norm(b) for t in after for _, b in blocks(t)[0]}
            need = [d for i, t in since if i < before_final[-1] for d in drafts_in(t)]
            if not all(d in have for d in need):
                print("buried"); sys.exit()
if active or len(prompts) < 2:
    print("pass"); sys.exit()
# The lesson was written in this turn already: an edit of, or a commit to, the file that holds lessons.
STORE = re.compile(r"message-style|draft-message-for-user|lessons", re.I)
def records(r):
    if r.get("group") != "calls":
        return False
    given = r.get("input") or {}
    if r.get("tool") in ("Edit", "Write"):
        return bool(STORE.search(str(given.get("file_path", ""))))
    command = str(given.get("command", ""))
    return r.get("tool") == "Bash" and bool(STORE.search(command)) and bool(re.search(r"\bcommit\b", command))
# The note shown with this prompt already asked for the record before the draft: nothing is asked again after it.
if any(r.get("group") == "attachments" and note in (r.get("text") or "") for _, r in turn):
    print("pass"); sys.exit()
if any(records(r) for _, r in turn):
    print("pass"); sys.exit()
before = prompts[-2]
was = [r.get("text") or "" for r in rows[before + 1:last] if r.get("group") == "assistant"]
now = drafts_in(said[-1][1]) if said else []
earlier = {d for t in was for d in drafts_in(t)}
# Drafts shown again word for word are no revision.
print("lesson" if now and earlier and not all(d in earlier for d in now) else "pass")
' "$ACTIVE" "$BURIED_MARK" "$FINAL" "$MODE" "$NOTE_MARK" 2>/dev/null) || exit 0
if [[ $MODE == prompt ]]; then
  [[ $VERDICT == note ]] && print -r -- "$NOTE_MARK If this prompt corrects it (its wording, an ask, a tag, the tone, what it reveals), record the correction first, where the message-style-* skill that covers this reader says corrections go, and commit it; then show the revised draft in a fenced block as the last text, with no tool call after it. If it corrects nothing, record nothing and do not mention it."
  exit 0
fi

case $VERDICT in
  buried) REASON="A message draft you wrote earlier in this turn $BURIED_MARK, where the user's screen collapses it. Repeat every draft that has a tool call after it, in full, each in its own fenced block, in your final reply, with no tool call after them. If work the user approved is still open (an option they picked, a step you said comes next), first start it in the background or arm a ScheduleWakeup so it resumes, then write the final reply. Close with a Nothing left line after the drafts only when nothing else is open." ;;
  lesson) REASON="This reply revises a message the user sends, after they answered the previous draft. If that answer corrected the draft (its wording, an ask, a tag, the tone, what it reveals), record the lesson before ending: if a message-style-* skill that covers this reader is listed, write it where that skill says corrections go (its Lessons table, or the note it names), sharpening the row or rule that covers this correction or adding one, with the user's words verbatim and today's date; commit it. The user's words never go into a file of agents-shared or of any other public repo: draft-message-for-user there records only a mistake in the procedure, in your own words. A draft stays on screen until a tool call follows it. If recording the lesson took tool calls, the draft is now collapsed above them: end the turn by repeating the revised draft in full, in a fenced block, in your final reply, with no tool call after it. If you recorded no lesson (the answer was not a correction, or nothing listed holds lessons for this reader), end the turn with one line saying which: no tool call followed the draft, so it is still on screen; do not send it again." ;;
  *) exit 0 ;;
esac
jq -cn --arg r "$REASON" '{decision: "block", reason: $r}'
