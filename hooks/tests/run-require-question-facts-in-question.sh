#!/bin/bash
# DESC: Run the require-question-facts-in-question PreToolUse hook against fake transcripts
#
# Each case writes a small transcript into a temp dir, feeds the hook a PreToolUse payload that
# names it, and compares the exit code (0 = allowed, 2 = refused). Nothing in ~/.claude is read.
#
# Bash, not zsh, to match the hook under test.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../require-question-facts-in-question.sh"
export QUESTION_FACTS_REREAD_SLEEP=0   # the re-read pause before a refusal; 1 second in use

VERBOSE=0
while [ $# -gt 0 ]; do
    case "$1" in
        -v|--verbose) VERBOSE=1; shift ;;
        -h|--help) echo "usage: run-require-question-facts-in-question.sh [-v]"; exit 0 ;;
        *) echo "unknown argument '$1'" >&2; exit 1 ;;
    esac
done

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export XDG_CACHE_HOME="$TMP/cache"   # the fifth trigger's once-only marker

# Transcript entries, one JSON object per line.
u()     { jq -cn --arg t "$1" '{type:"user", timestamp:"2026-10-18T10:00:00Z", message:{content:$t}}'; }
think() { jq -cn '{type:"assistant", timestamp:"2026-10-18T10:00:01Z", message:{content:[{type:"thinking", thinking:"a table"}]}}'; }
say()   { jq -cn --arg t "$1" '{type:"assistant", timestamp:"2026-10-18T10:00:02Z", message:{content:[{type:"text", text:$t}]}}'; }
ask()   { jq -cn --arg id "$1" '{type:"assistant", timestamp:"2026-10-18T10:00:03Z", message:{content:[{type:"tool_use", id:$id, name:"AskUserQuestion", input:{questions:[{question:"q"}]}}]}}'; }
answer() { jq -cn --arg id "$1" --arg t "$2" '{type:"user", timestamp:"2026-10-18T10:00:04Z", message:{content:[{type:"tool_result", tool_use_id:$id, content:$t}]}}'; }

total=0
failed=0

# check NAME WANT QUESTION TRANSCRIPT-FILE
check() {
    local name=$1 want=$2 question=$3 file=$4 payload got=0 err
    payload=$(jq -cn --arg q "$question" --arg f "$file" \
        '{tool_name:"AskUserQuestion", transcript_path:$f, tool_input:{questions:[{question:$q, header:"h", options:[]}]}}')
    err=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    if [ "$got" = "$want" ]; then
        [ "$VERBOSE" = 1 ] && printf 'ok    %s\n' "$name"
        if [ "$want" = 2 ] && ! printf '%s' "$err" | grep -Eq 'put the facts inside the question|Use the absolute path in the question'; then
            failed=$((failed + 1)); printf 'FAIL  %s: refusal gives no remedy\n' "$name"
        fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: want exit %s, got %s\n' "$name" "$want" "$got"
    fi
}

mk() { local f="$TMP/$1.jsonl"; shift; { for line in "$@"; do printf '%s\n' "$line"; done; } > "$f"; printf '%s' "$f"; }

ABOVE='Create the 15 logins in the table above?'

f=$(mk silent "$(u 'go')" "$(think)")
check 'no text + "above" refuses' 2 "$ABOVE" "$f"
check 'no text + "Above" capitalised refuses' 2 'Above all, create the logins?' "$f"
check 'no text + "the table" refuses' 2 'Which rows of the table should I keep?' "$f"
check 'no text + "as listed" refuses' 2 'Install the tools as listed?' "$f"
check 'no text, no pointer allows' 0 'Create the 15 logins on node01?' "$f"
check 'word boundary: "aboveboard" and "the tabletop" allow' 0 'Is the aboveboard plan for the tabletop ok?' "$f"

f=$(mk spoke "$(u 'go')" "$(think)" "$(say 'Here is the table: ...')")
check 'text + "above" allows' 0 "$ABOVE" "$f"

f=$(mk blank "$(u 'go')" "$(say '   ')")
check 'whitespace-only text counts as none' 2 "$ABOVE" "$f"

# The real failure: text came before an earlier question, the typed answer asked for output,
# and the next question points at it with no text sent in between.
f=$(mk after-answer "$(u 'go')" "$(say 'Wiring all projects needs 15 logins.')" "$(ask q1)" "$(answer q1 'The user answered: "q"="list me them in a table"')" "$(think)")
check 'text before an answered question, none after, refuses' 2 "$ABOVE" "$f"

f=$(mk text-after-answer "$(u 'go')" "$(ask q1)" "$(answer q1 'list me them in a table')" "$(say 'The table: ...')")
check 'text sent after the answer allows' 0 "$ABOVE" "$f"

f=$(mk earlier-turn "$(u 'first')" "$(say 'old text')" "$(u 'second')" "$(think)")
check 'text from an earlier turn does not count' 2 "$ABOVE" "$f"

# Second trigger: a file path in the question needs its absolute form in visible text.
ABS=/Users/x/repo/games/a/b.html
f=$(mk path-silent "$(u 'go')" "$(think)")
check 'path in question, no text refuses' 2 "Which of $ABS reads better?" "$f"
f=$(mk path-rel "$(u 'go')" "$(say "Report: $ABS")")
check 'relative path in question, absolute in prose refuses' 2 'Which of games/a/b.html reads better?' "$f"
check 'absolute path in question and in prose allows' 0 "Which of $ABS reads better?" "$f"
check 'relative config reference allows' 0 'Should .claude/settings.json change?' "$f"
check 'relative doc reference allows' 0 'Is docs/next-session.md still right?' "$f"
check 'relative image still refuses' 2 'Is out/layout.png right?' "$f"
f=$(mk path-notes "$(u 'go')" "$(say 'Working on it, one moment.')")
check 'absolute path in question, prose without it refuses' 2 "Which of $ABS reads better?" "$f"
f=$(mk path-earlier "$(u 'first')" "$(say "Report: $ABS")" "$(u 'second')" "$(say 'noted')")
check 'absolute path sent in an earlier turn refuses' 2 "Which of $ABS reads better?" "$f"
f=$(mk path-none "$(u 'go')" "$(think)")
check 'no path, no pointer allows' 0 'Which design reads better?' "$f"
check 'URL is not a file path' 0 'Is https://x.com/a.html the right source?' "$f"
check 'a name without a slash is not a path' 0 'Is report.html the right name?' "$f"
f=$(mk path-text-prose "$(u 'go')" "$(say "Saved to $ABS.")")
check 'absolute path followed by a period in prose allows' 0 "Which of $ABS reads better?" "$f"

# A path with spaces is one path. The real failure (2026-11-30): ".../Saved Web Page_files/_t.html",
# sent absolute in prose and named absolute in the question, was cut at a space and refused as the
# relative "Page_files/_t.html", on every retry.
SP='/Users/x/Downloads/Saved Web Page_files/_t.html'
SPBARE='/Users/x/Downloads/Saved Web Page.html'
f=$(mk spaced "$(u 'go')" "$(say "The plan is in $SP and the wrapper is $SPBARE.")")
check 'absolute path with spaces, sent in prose, allows' 0 "Is $SP the plan?" "$f"
check 'spaced path whose last word has no slash, sent in prose, allows' 0 "Is $SPBARE the wrapper?" "$f"
check 'relative piece after prose that starts with a directory still refuses' 2 'In /tmp the page games/b.html is newer?' "$f"
f=$(mk spaced-unsent "$(u 'go')" "$(say 'Working on it.')")
check 'absolute path with spaces, not sent, refuses' 2 "Is $SP the plan?" "$f"
err=$(jq -cn --arg q "Is $SP the plan?" --arg f "$f" '{tool_name:"AskUserQuestion", transcript_path:$f, tool_input:{questions:[{question:$q}]}}' | "$HOOK" 2>&1 >/dev/null) || true
total=$((total + 1))
if printf '%s' "$err" | grep -Fq "\"$SP\""; then [ "$VERBOSE" = 1 ] && echo 'ok    the refusal names the whole spaced path'; else failed=$((failed + 1)); echo "FAIL  spaced refusal does not name $SP"; fi
mkdir -p "$TMP/Saved 2"; : > "$TMP/Saved 2/Web Page.html"
check 'spaced path on disk, bare last word, not sent, refuses' 2 "Is $TMP/Saved 2/Web Page.html right?" "$f"
f=$(mk spaced-disk "$(u 'go')" "$(say "Saved to $TMP/Saved 2/Web Page.html")")
check 'spaced path on disk, sent in prose, allows' 0 "Is $TMP/Saved 2/Web Page.html right?" "$f"

# Third trigger: letter labels coined in the session, checked across the question and its options.
# checkopts NAME WANT QUESTION OPTION-LABEL OPTION-DESCRIPTION
checkopts() {
    local name=$1 want=$2 payload got=0 err
    payload=$(jq -cn --arg q "$3" --arg l "$4" --arg d "$5" --arg f "$TMP/none.jsonl" \
        '{tool_name:"AskUserQuestion", transcript_path:$f, tool_input:{questions:[{question:$q, header:"h", options:[{label:$l, description:$d}]}]}}')
    err=$(printf '%s' "$payload" | "$HOOK" 2>&1 >/dev/null) || got=$?
    total=$((total + 1))
    if [ "$got" = "$want" ]; then
        [ "$VERBOSE" = 1 ] && printf 'ok    %s\n' "$name"
        if [ "$want" = 2 ] && ! printf '%s' "$err" | grep -q 'put the facts inside the question'; then
            failed=$((failed + 1)); printf 'FAIL  %s: refusal gives no remedy\n' "$name"
        fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: want exit %s, got %s\n' "$name" "$want" "$got"
    fi
}
# The real failure (2026-10-19, social-content): letters from a decision form reused in a question.
checkopts 'undefined "pair A" and "B or C" refuses' 2 'The reel uses chibi pair A. Render now?' 'Switch to B or C first' 'Rebuild with the bear and bunny or the mochi pair'
checkopts 'undefined "option B" in a description refuses' 2 'Which layout?' 'Grid' 'Same as option B but wider'
checkopts 'letters defined with a colon allow' 0 'A: two people, B: bear and bunny. Which pair?' 'A or B' 'pick one'
checkopts 'letters defined with parentheses allow' 0 'Keep pair A (two people) or switch?' 'Keep pair A' 'as built'
checkopts 'no letter labels allow' 0 'Render the reel now?' 'Render now' 'make the upload file'
checkopts 'keyboard keys "A and D keys" allow' 0 'Which keys move?' 'Section keys' 'The A and D keys jump between sections'
checkopts 'keyboard keys "keys A and D" allow' 0 'Which keys move?' 'Section keys' 'Keys A and D jump between sections'
checkopts 'keyboard keys "A/D keys" allow' 0 'Keep the A/D keys?' 'Keep' 'as built'
checkopts 'a label beside a key phrase still refuses' 2 'Keep the E key?' 'Keep' 'same as option B'
checkopts 'a lone capital in prose allows' 0 'Should I add a CTA at the end?' 'Add a CTA' 'one line, A1 size'

# A text block that reaches the transcript file just after the hook starts is still seen.
ABS_LAG=/work/p/lag/HANDOFF.md
f=$(mk lag "$(u 'go')" "$(think)")
( sleep 0.5; say "The handoff file is $ABS_LAG." >> "$f" ) &
QUESTION_FACTS_REREAD_SLEEP=0.2 check 'path text written a moment after the hook starts allows' 0 "Which of $ABS_LAG reads better?" "$f"
wait

# Layout nudge: exit 0 with an additionalContext, never a refusal. NAME WANT(1 = nudge, 0 = none) QUESTIONS-JSON.
nudge() {
    local name=$1 want=$2 qs=$3 out got=0 code=0
    out=$(jq -cn --argjson q "$qs" '{tool_name:"AskUserQuestion", transcript_path:"/nonexistent", tool_input:{questions:$q}}' | "$HOOK" 2>/dev/null) || code=$?
    printf '%s' "$out" | grep -q additionalContext && got=1
    total=$((total + 1))
    if [ "$got" = "$want" ] && [ "$code" = 0 ]; then
        if [ "$VERBOSE" = 1 ]; then printf 'ok    %s\n' "$name"; fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: want nudge %s, got %s (exit %s)\n' "$name" "$want" "$got" "$code"
    fi
}
LONG=$(printf 'word %.0s' $(seq 1 70))
LONGDESC=$(printf 'word %.0s' $(seq 1 55))
nudge 'long one-paragraph question nudges' 1 "$(jq -cn --arg q "$LONG" '[{question:$q, header:"h", options:[{label:"a", description:"short"}]}]')"
nudge 'long question with a blank line is quiet' 0 "$(jq -cn --arg q "Topic${LONG:0:0}"$'\n\n'"$LONG" '[{question:$q, header:"h", options:[{label:"a", description:"short"}]}]')"
nudge 'short question is quiet' 0 '[{"question":"Build it?","header":"h","options":[{"label":"a","description":"short"}]}]'
nudge 'line break inside a description nudges' 1 '[{"question":"Build it?","header":"h","options":[{"label":"a","description":"one\ntwo"}]}]'
nudge 'description over 240 characters nudges' 1 "$(jq -cn --arg d "$LONGDESC" '[{question:"Build it?", header:"h", options:[{label:"a", description:$d}]}]')"
nudge 'description at 200 characters is quiet' 0 "$(jq -cn --arg d "${LONGDESC:0:200}" '[{question:"Build it?", header:"h", options:[{label:"a", description:$d}]}]')"
# More than the choice needs: words, codes, preview.
one() { jq -cn --arg q "$1" '[{question:$q, header:"h", options:[{label:"a", description:"short"}]}]'; }
W109=$(printf 'word %.0s' $(seq 1 109))
nudge 'question of 111 words nudges' 1 "$(one "$W109"$'\n\nBuild it?')"
nudge 'question of 110 words is quiet' 0 "$(one "${W109#word word }"$'\n\nOne two three?')"
nudge 'five codes nudge' 1 "$(one 'PR #212 closes ABC-41: `refill` in src/limit/rate.py, noted in ~/notes/today. Merge it?')"
nudge 'four codes are quiet' 0 "$(one 'PR #212 closes ABC-41: `refill` in src/limit/rate.py. Merge it?')"
nudge 'slashes in prose are no codes' 0 "$(one 'Yes/no and/or 1/2, on/off, read/write, in/out: keep both?')"
nudge 'a preview on an option nudges' 1 '[{"question":"Which wording?","header":"h","options":[{"label":"a","description":"short","preview":"text"}]}]'
says() {  # name phrase questions-json
    local name=$1 phrase=$2 out
    out=$(jq -cn --argjson q "$3" '{tool_name:"AskUserQuestion", transcript_path:"/nonexistent", tool_input:{questions:$q}}' | "$HOOK" 2>/dev/null) || true
    total=$((total + 1))
    if printf '%s' "$out" | grep -qF -- "$phrase"; then
        if [ "$VERBOSE" = 1 ]; then printf 'ok    %s\n' "$name"; fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: the note lacks "%s"\n' "$name" "$phrase"
    fi
}
says 'the note says what to keep' 'at most three facts, what happens if it is left alone' "$(one "$W109"$'\n\nBuild it?')"

got=0; printf '%s' "{\"tool_name\":\"AskUserQuestion\",\"transcript_path\":\"/nonexistent\",\"tool_input\":{\"questions\":[{\"question\":\"Pair B or C?\",\"header\":\"h\",\"options\":[{\"label\":\"a\",\"description\":\"$(printf 'x%.0s' $(seq 1 260))\"}]}]}}" | "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 2 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    a refusal stays a refusal when the layout also nudges'; else failed=$((failed + 1)); echo "FAIL  refusal with nudge: got $got"; fi

# Fifth trigger: a choice between things seen is refused once, then let through.
# choose NAME WANT QUESTION TRANSCRIPT-FILE: the same as check, with two options.
choose() {
    local name=$1 want=$2 payload got=0
    payload=$(jq -cn --arg q "$3" --arg f "$4" '{tool_name:"AskUserQuestion", transcript_path:$f,
        tool_input:{questions:[{question:$q, header:"h", options:[{label:"one", description:"a"}, {label:"two", description:"b"}]}]}}')
    printf '%s' "$payload" | "$HOOK" >/dev/null 2>&1 || got=$?
    total=$((total + 1))
    if [ "$got" = "$want" ]; then
        if [ "$VERBOSE" = 1 ]; then printf 'ok    %s\n' "$name"; fi
    else
        failed=$((failed + 1)); printf 'FAIL  %s: want exit %s, got %s\n' "$name" "$want" "$got"
    fi
}
PIC=/Users/x/repo/captures/banner.png
f=$(mk seen-prose "$(u 'go')" "$(say "The four are on $PIC")")
choose 'which one, beside a picture in prose, refuses' 2 'Which one should it be?' "$f"
choose 'the second try goes through' 0 'Which one should it be?' "$f"
f=$(mk seen-question "$(u 'go')" "$(say "See $PIC")")
choose 'what should it be, picture named in the question, refuses' 2 "The banner is $PIC. What should the banner be?" "$f"
f=$(mk seen-other "$(u 'go')" "$(say "See $PIC")")
choose 'a yes-or-no question beside a picture allows' 0 'Shall I write the rule?' "$f"
f=$(mk seen-none "$(u 'go')" "$(say 'Two databases fit.')")
choose 'which one with nothing seen allows' 0 'Which database should I use?' "$f"
f=$(mk seen-old "$(u 'go')" "$(say "See $PIC")" "$(u 'now the database')" "$(say 'Two fit.')")
choose 'a picture from an earlier turn allows' 0 'Which database should I use?' "$f"

# Fail open.
check 'transcript missing allows' 0 "$ABOVE" "$TMP/nonexistent.jsonl"
payload=$(jq -cn --arg q "$ABOVE" '{tool_name:"AskUserQuestion", tool_input:{questions:[{question:$q}]}}')
got=0; printf '%s' "$payload" | "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    no transcript_path allows'; else failed=$((failed + 1)); echo "FAIL  no transcript_path: got $got"; fi
got=0; printf 'not json' | "$HOOK" >/dev/null 2>&1 || got=$?
total=$((total + 1))
if [ "$got" = 0 ]; then [ "$VERBOSE" = 1 ] && echo 'ok    garbage stdin allows'; else failed=$((failed + 1)); echo "FAIL  garbage stdin: got $got"; fi

printf '\n%s cases, %s failed\n' "$total" "$failed"
[ "$failed" = 0 ]
