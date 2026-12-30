#!/bin/bash
# DESC: PreToolUse hook on AskUserQuestion — refuses a question that points at facts never sent
#
# Covers docs/on-demand/asking-for-decisions.md ("each question must stand alone"). A
# question that says "the table above" or "as listed" relies on text the user has seen. If the
# assistant sent no visible text since the user last spoke (its table or findings were only in
# thinking), the pointer leads nowhere and the user answers blind.
#
# Refused (exit 2) when both hold:
#   - some question's text contains pointer wording: "above", "the table", "as listed",
#     "listed above", "shown above", "see above" (case-insensitive, whole words)
#   - the assistant has written no text block since the last user reply, a typed prompt or the
#     answer to an earlier AskUserQuestion (read with scripts/extract-session-text.py
#     --since-last-user, never a parser of this hook's own)
# Allowed otherwise, and always when the transcript cannot be read (fails open: a missing
# path, a missing reader or a reader error never blocks a question).
#
# A second, independent trigger covers a file the question rests on. Refused (exit 2) when a
# question's text contains a file path (a token with a "/" ending in html, htm, png, jpg, jpeg,
# gif, svg, mp4, mov, webm, pdf, md, csv, json, txt or zip; URLs with "://" and glob patterns
# with "*" or "?" are not file paths)
# unless that path is ABSOLUTE and appears in a visible assistant text block since the user last
# spoke. A relative path to a file the user opens outside the terminal (html, htm, png, jpg, jpeg,
# gif, svg, mp4, mov, webm, pdf, zip) is refused even when prose had it: the question must stand
# alone, so it names the absolute path too. A relative md, csv, json or txt path is a code or config
# reference, read in the terminal, and stays relative. Same reader call, same fail-open behaviour.
# A path with spaces is one path: a piece after a space is joined back to the nearest word that
# starts with "/" or "~/" on its line, and the join counts when it exists on disk or was sent word
# for word in visible text; otherwise the piece is judged alone, as before.
#
# A third trigger needs no transcript: a label coined in the session. Refused (exit 2) when the
# questions or their options name a letter label (capitals A to H) as "option B", "pair A",
# "direction C" (after option, direction, pair, plan, variant, version, choice, route, design,
# palette, approach or layout), "B or C", "A vs B" or "A/B", and that letter is not defined in
# the same call's text as "B: …", "B = …", "B — …" or "B (…)". Letters next to the word "key" are keyboard keys, not labels. The letters were named on a form
# or in earlier prose; the user deciding from the prompt alone does not know what they stand for.
#
# A fourth trigger only nudges and never refuses: when the hook ends with exit 0 and a question text is over
# 300 characters with no blank line, or an option description holds a line break (the terminal renders it as
# a replacement character) or is over 240 characters, the agent gets a PreToolUse additionalContext with the
# layout template (survey 2026-11-12: 51% of 4,572 questions had no blank line in a long text). It reads the
# call alone, so it waits for nothing. To measure adoption, rerun the count over questions asked in sessions
# started after 2026-11-12 (extract-session-text.py --all --kinds calls --json --grep AskUserQuestion) and
# compare the share of long texts with no blank line against that 51%.
# It also nudges when a question holds more than the choice needs: a text over 110 words, more than four codes
# (#123, ABC-123, a path, a backticked name), or a preview, which some clients reject (2026-12-29: half of typed
# answers, themselves 37 to 39% of all, asked what the question meant or for a second opinion).
#
# A fifth trigger refuses, once, a choice between things the user has to see: a question with two or more
# options that asks "which …?" or "what should … be / look like?", while a picture or page file (html, png,
# jpg, gif, svg, webp) is named in it or in visible text since the user last spoke. Options that are seen go
# numbered on one page and are picked in the chat. Once: a marker per transcript under
# ${XDG_CACHE_HOME:-$HOME/.cache}/agents-shared/require-question-facts-in-question/ lets the next
# question through for ten minutes, since a "which" beside a page can be about something else.
#
# Bash, not zsh, to match the hooks beside it.

INPUT=$(cat)

# A nudge that never blocks: when the hook ends with exit 0 and the question breaks the layout, the agent
# gets a note (PreToolUse additionalContext) with the template. Read from the call alone, no transcript.
LAYOUT=$(printf '%s' "$INPUT" | jq -r '
  def codes: ([ scan("`[^`\n]+`") ] | length)
    + ([ gsub("`[^`\n]+`"; " ")
         | scan("#[0-9]+|\\b[A-Z]{2,}-[0-9]+\\b|(?<![\\w./])(?:~|\\.{1,2})?/[\\w.-]+(?:/[\\w.-]+)*|\\b[\\w.-]+(?:/[\\w.-]+)*/[\\w-]+\\.[A-Za-z0-9]{1,5}\\b") ]
       | length);
  [ .tool_input.questions[]? |
    (if ([ (.question // "") | splits("\\s+") | select(. != "") ] | length) > 110 then "words" else empty end),
    (if ((.question // "") | codes) > 4 then "codes" else empty end),
    (if has("preview") or any(.options[]?; has("preview")) then "preview" else empty end),
    (if ((.question // "") | length) > 300 and (((.question // "") | test("\n[ \t]*\n")) | not) then "paragraph" else empty end),
    (if any(.options[]?; ((.description // "") | test("[\r\n]"))) then "break" else empty end),
    (if any(.options[]?; ((.description // "") | length) > 240) then "long" else empty end)
  ] | unique | join(",")' 2>/dev/null) || LAYOUT=""
emit_layout_nudge() {
    local msg="Question layout (docs/on-demand/asking-for-decisions.md):"
    case ",$LAYOUT," in *,paragraph,*) msg="$msg a question text over 300 characters is one paragraph and renders as one bold block." ;; esac
    case ",$LAYOUT," in *,break,*) msg="$msg a line break inside an option description renders as a replacement character." ;; esac
    case ",$LAYOUT," in *,long,*) msg="$msg an option description over 240 characters crowds the options." ;; esac
    case ",$LAYOUT," in *,words,*) msg="$msg a question text is over 110 words." ;; esac
    case ",$LAYOUT," in *,codes,*) msg="$msg a question text holds more than four codes (a number, an ID, a path or a backticked name)." ;; esac
    case ",$LAYOUT," in *,preview,*) msg="$msg the call carries preview, which some clients reject." ;; esac
    case ",$LAYOUT," in *,words,*|*,codes,*|*,preview,*) msg="$msg Keep what would change the pick: what it is in plain words, at most three facts, what happens if it is left alone, then the question." ;; esac
    case ",$LAYOUT," in *,paragraph,*|*,break,*|*,long,*) msg="$msg Next time: the topic on line 1, a blank line, one fact per line (numbered when they are items), a blank line, the question alone on the last line; describe each item once, in its option or in a fact line; keep each option description to one line." ;; esac
    jq -cn --arg c "$msg" '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $c}}'
}
trap 'rc=$?; [ "$rc" -eq 0 ] && [ -n "$LAYOUT" ] && emit_layout_nudge' EXIT

ALLTEXT=$(printf '%s' "$INPUT" | jq -r '[.tool_input.questions[]? | .question, (.options[]? | .label, .description)] | map(select(type == "string")) | join("\n")' 2>/dev/null) || ALLTEXT=""
NOUNS='option|direction|pair|plan|variant|version|choice|route|design|palette|approach|layout'
LETTERREF="\\b(($NOUNS)s? [A-H]|[A-H] (or|and|vs\\.?) [A-H]|[A-H]/[A-H])\\b"
# A letter next to the word "key" is a key on the keyboard, not a label: "the A and D keys",
# "keys A and D", "the E key". Those phrases are taken out before looking for labels.
KEYLIST='[A-H](( ?(,|/|or|and) ?)[A-Z])*'
LABELTEXT=$(printf '%s' "$ALLTEXT" | sed -E "s#(^|[^[:alnum:]])($KEYLIST)[ -]keys?([^[:alnum:]]|$)#\1\6#g; s#(^|[^[:alnum:]])[Kk]eys? $KEYLIST([^[:alnum:]]|$)#\1\5#g")
REFS=$(printf '%s' "$LABELTEXT" | grep -Eo "$LETTERREF" | grep -Eo '\b[A-H]\b' | sort -u)
for L in $REFS; do
    printf '%s' "$ALLTEXT" | grep -Eq "\\b$L( ?[:=—–]| \\()" && continue
    REF=$(printf '%s' "$LABELTEXT" | grep -Eo "$LETTERREF" | grep -E "\\b$L\\b" | head -n1)
    cat >&2 <<MSG
BLOCKED: this question names "$REF", but the letter $L is never defined in the question or its options. A label coined on a form or in earlier prose means nothing to a user deciding from the prompt alone.

Each question stands alone (docs/on-demand/asking-for-decisions.md): put the facts inside the question. Name the thing itself ("the bear and bunny pair", not "B"), or define the letter where it is used ("B (bear and bunny)"), then re-issue the call.
MSG
    exit 2
done

TRANSCRIPT=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null) || exit 0
[ -n "$TRANSCRIPT" ] && [ -r "$TRANSCRIPT" ] || exit 0

QUESTIONS=$(printf '%s' "$INPUT" | jq -r '[.tool_input.questions[]?.question // empty] | join("\n")' 2>/dev/null) || exit 0
[ -n "$QUESTIONS" ] || exit 0

HERE=$(cd "$(dirname "$(readlink "${BASH_SOURCE[0]}" 2>/dev/null || printf '%s' "${BASH_SOURCE[0]}")")" && pwd)   # through a symlink in the config folder too
READER="$HERE/../scripts/extract-session-text.py"

# The fifth trigger: a choice between things seen. A text block sent in the same message as the question can
# reach the file a moment late, so the turn is read up to three times before the question is let through.
SEEN='\.(html?|png|jpe?g|gif|svg|webp)\b'
CHOICES=$(printf '%s' "$INPUT" | jq -r '.tool_input.questions[]? | select((.options // []) | length >= 2) | .question // empty' 2>/dev/null) || CHOICES=""
if printf '%s' "$CHOICES" | grep -Eqi '\bwhich\b[^?]*\?|\bwhat should [^?]*\b(be|look like)\?'; then
    MARKER="${XDG_CACHE_HOME:-$HOME/.cache}/agents-shared/require-question-facts-in-question/$(printf '%s' "$TRANSCRIPT" | cksum | cut -d' ' -f1)"
    if [ -z "$(find "$MARKER" -mmin -10 2>/dev/null)" ]; then
        NAMED=0
        printf '%s' "$CHOICES" | grep -Eqi "$SEEN" && NAMED=1
        for _ in 1 2 3; do
            [ "$NAMED" = 1 ] && break
            [ -r "$READER" ] || break
            python3 "$READER" "$TRANSCRIPT" --kinds assistant --since-last-user --json 2>/dev/null \
                | jq -r -s '.[] | .text // empty' 2>/dev/null | grep -Eqi "$SEEN" && NAMED=1 && break
            sleep "${QUESTION_FACTS_REREAD_SLEEP:-1}"
        done
        if [ "$NAMED" = 1 ] && mkdir -p "$(dirname "$MARKER")" 2>/dev/null && touch "$MARKER" 2>/dev/null; then
            cat >&2 <<'MSG'
BLOCKED: this question asks the user to choose while a picture or page is in play. Options the user has to see are never described in a question, even when they are ready to choose (claude/rules/asking-for-decisions.md). Put them numbered on one page, open it, and end the turn in text: the user picks in the chat.

If the choice is not about how something looks, re-issue the same call; it goes through.
MSG
            exit 2
        fi
    fi
fi

POINTER='\b(above|the table|as listed|listed above|shown above|see above)\b'
EXT='html|htm|png|jpg|jpeg|gif|svg|mp4|mov|webm|pdf|md|csv|json|txt|zip'
PATHRE='[^[:space:]"'"'"'`()<>,;]*/[^[:space:]"'"'"'`()<>,;]*\.('"$EXT"')\b'

HAS_POINTER=0
printf '%s' "$QUESTIONS" | grep -Eqi "$POINTER" && HAS_POINTER=1
PATHS=$(printf '%s' "$QUESTIONS" | grep -Eoi "$PATHRE" | grep -v -e '://' -e '[*?]')

# A path with spaces reaches PATHRE only as its last piece ("Page_files/_t.html" out of
# "/Users/x/Saved Web Page_files/_t.html"), and a last piece with no slash is missed.
# Each piece after a space is printed with the run back to the nearest word starting with / or ~/,
# as "piece<TAB>joined". Words with a "/" in the middle ("2/Web") are walked past, since a
# spaced path can hold several such folders; resolve_paths decides whether the join is real.
SPACED=$(printf '%s' "$QUESTIONS" | python3 -I -c '
import re, sys
ext = sys.argv[1]
for line in sys.stdin.read().split("\n"):
    for m in re.finditer(r"(?<= )[^\s\"\x27`()<>,;]+\.(?:%s)\b" % ext, line, re.I):
        piece = m.group(0)
        if piece.startswith(("/", "~/")) or "://" in piece or "*" in piece or "?" in piece:
            continue
        words = line[:m.start() - 1].split(" ")
        for i in range(len(words) - 1, -1, -1):
            word = words[i].lstrip("\"\x27`(<")
            if word.startswith(("/", "~/")):
                print(piece + "\t" + " ".join([word] + words[i + 1:] + [piece]))
                break
' "$EXT" 2>/dev/null) || SPACED=""
[ "$HAS_POINTER" = 1 ] || [ -n "$PATHS" ] || [ -n "$SPACED" ] || exit 0

[ -r "$READER" ] || exit 0

read_visible() {
    ROWS=$(python3 "$READER" "$TRANSCRIPT" --kinds assistant --since-last-user --json 2>/dev/null) || exit 0
    # jq failing on the reader's output is not proof the turn was silent.
    printf '%s' "$ROWS" | jq -e -s 'type == "array"' >/dev/null 2>&1 || exit 0
    VISIBLE=$(printf '%s' "$ROWS" | jq -r -s '.[] | .text // empty' 2>/dev/null) || exit 0
    resolve_paths
}

# RESOLVED is PATHS with each joined path swapped in for its piece. A join counts only when it
# is a real file or was sent word for word in visible text, so prose that merely starts with a
# directory ("/tmp holds games/b.html") is never read as one path. UNSENT holds the joins that
# did not count, as "piece<TAB>joined", for the refusal message.
resolve_paths() {
    local PIECE JOIN FULL P JOINED=""
    RESOLVED=""; UNSENT=""
    while IFS=$'\t' read -r PIECE JOIN; do
        [ -n "$PIECE" ] || continue
        case "$JOIN" in "~/"*) FULL="$HOME/${JOIN#"~/"}" ;; *) FULL=$JOIN ;; esac
        if [ -e "$FULL" ] || printf '%s' "$VISIBLE" | grep -Fq -- "$JOIN"; then
            RESOLVED="$RESOLVED$JOIN"$'\n'; JOINED="$JOINED$PIECE"$'\n'
        else
            UNSENT="$UNSENT$PIECE"$'\t'"$JOIN"$'\n'
        fi
    done <<< "$SPACED"
    while IFS= read -r P; do
        [ -n "$P" ] || continue
        printf '%s' "$JOINED" | grep -Fxq -- "$P" && continue
        RESOLVED="$RESOLVED$P"$'\n'
    done <<< "$PATHS"
}

# True while the evidence a refusal would rest on is missing: an absolute path not yet in
# visible text, a path with spaces not yet sent, or a pointer with no visible text at all.
visible_evidence_missing() {
    local P
    [ -n "$UNSENT" ] && return 0
    while IFS= read -r P; do
        case "$P" in /*) printf '%s' "$VISIBLE" | grep -Fq -- "$P" || return 0 ;; esac
    done <<PATHLIST
$RESOLVED
PATHLIST
    [ "$HAS_POINTER" = 1 ] && ! printf '%s' "$VISIBLE" | grep -q '[^[:space:]]' && return 0
    return 1
}

read_visible
# The text sent in the same message as this question can reach the transcript file a moment
# after the hook runs (a refusal came back though the path sat in a text block written three
# seconds earlier; another, in a 59MB transcript, was still missing after 3s though the entry
# was timestamped 4s before the question). Read again before refusing, so a lagging write is
# not read as a silent turn. Waits only while evidence is missing, so a true refusal costs 12s.
# QUESTION_FACTS_REREAD_SLEEP is the pause in seconds; the tests set it to 0.
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
    visible_evidence_missing || break
    sleep "${QUESTION_FACTS_REREAD_SLEEP:-1}"
    read_visible
done

if [ -n "$RESOLVED" ]; then
    while IFS= read -r P; do
        [ -n "$P" ] || continue
        case "$P" in
            /*)
                printf '%s' "$VISIBLE" | grep -Fq -- "$P" && continue
                WHY="the absolute path $P never appeared in visible text since the user last spoke" ;;
            *)
                # A relative code or config reference (a .md, .csv, .json or .txt file) is read, not opened.
                case "$(printf '%s' "$P" | tr 'A-Z' 'a-z')" in *.md|*.csv|*.json|*.txt) continue ;; esac
                JOIN=$(printf '%s' "$UNSENT" | awk -F'\t' -v p="$P" '$1 == p { print $2; exit }')
                HINT=""
                [ -n "$JOIN" ] && HINT=" If it is the end of the absolute path \"$JOIN\", send that path in a visible reply before the question: a path with spaces counts as one path only when it exists on disk or was sent word for word."
                cat >&2 <<MSG
BLOCKED: this question names a relative path ($P). A question stands alone, and the user opens this kind of file outside the terminal, where a relative path leads nowhere. Use the absolute path in the question text, and send it in a visible reply before the question.$HINT If this hook refuses the same question a second time, write the absolute path as a plain-text line (no code block) before the question, then re-issue it.
MSG
                exit 2 ;;
        esac
        cat >&2 <<MSG
BLOCKED: the file this question rests on was never sent as an absolute path in visible text: $WHY. Text in thinking never reaches the user, and a report written in the same message as this question can be stored as a thinking summary with no text block.

What this hook checks: the absolute path appears in a visible assistant text block written since the user's last typed prompt or answered question (a question this hook refused does not count as an answer). Use the absolute path in the question as well (docs/on-demand/asking-for-decisions.md, absolute-paths-for-handoff). If refused twice, write the absolute path as a plain-text line (no code block) before the question, then re-issue it.
MSG
        exit 2
    done <<PATHLIST
$RESOLVED
PATHLIST
fi

[ "$HAS_POINTER" = 1 ] || exit 0
# Any visible text block this turn means the pointer can lead somewhere.
printf '%s' "$VISIBLE" | grep -q '[^[:space:]]' && exit 0

WORD=$(printf '%s' "$QUESTIONS" | grep -Eoi "$POINTER" | head -n1)
cat >&2 <<MSG
BLOCKED: this question points at "$WORD", but you have sent no visible text since the user last spoke. Text that exists only in thinking was never shown, so nothing it points at reached the user. A report written in the same message as this question can be stored as a thinking summary with no text block.

Each question stands alone (docs/on-demand/asking-for-decisions.md). Do one of:
  - put the facts inside the question text itself (the list, the table's rows, what is at stake), then re-issue the call
  - write them as visible plain text (no code block) first, then re-issue the call
  - for a long decision, use an HTML decision form (/new-html-page, decision-form mode)
If the user's last answer asked for output ("list me them in a table"), send that output in a reply before asking anything.
MSG
exit 2
