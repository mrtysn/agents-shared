#!/bin/zsh
# DESC: Rule Failure Survey: counts rule failures and quality signals over 7 days and notifies when one rises week over week
set -euo pipefail

# Each run counts, over the last 7 days of Claude Code transcripts, the failures three rules
# exist to prevent, appends one row per day to a history file, and compares the row with the
# one from 7 or more days earlier. A count that rose raises one macOS notification that states
# the problem; a rate per 100 typed prompts must rise by half and by at least 1. The counters read transcripts through the shared reader; no network, no model.

root=$(git -C "${0:A:h}" rev-parse --show-toplevel)
scripts=$root/scripts
state=${XDG_STATE_HOME:-$HOME/.local/state}/rule-failure-survey
rows=$state/history.jsonl
mkdir -p "$state"
touch "$rows"

# /bin/date: the BSD date takes -v; a GNU date earlier on PATH does not.
today=$(/bin/date +%F)
since=$(/bin/date -v-7d +%F)

parsers=$(python3 "$scripts/count-hand-rolled-transcript-parsers.py" --days 7 --json | jq '.calls["hand-rolled"]')
commits=$(python3 "$scripts/count-manual-commit-requests.py" --days 7 --samples 0 | sed -n 's/^commit requests: \([0-9][0-9]*\) in.*/\1/p')
invisible=$(python3 "$scripts/find-invisible-output-claims.py" --since "$since" --examples 0 --json | jq '.reference_hits | length')
signals=$(python3 "$scripts/count-quality-signals.py" --json)
# Recent fixes hold a watch for their return; its matches are noted before the trips are counted.
"$scripts/record-unfixed-trip" recheck
trips=$("$scripts/record-unfixed-trip" counts)

# The skill-group usage cache that hooks/note-skill-groups-used-here.sh reads at session start.
python3 "$scripts/report-skill-group-use.py" --write-cache --quiet

for value in "$parsers" "$commits" "$invisible"; do
    [[ "$value" =~ '^[0-9]+$' ]] || { print -u2 "rule-failure-survey: a counter printed no number (parsers='$parsers' commits='$commits' invisible='$invisible')"; exit 1 }
done

row=$(jq -cn --arg d "$today" --argjson p "$parsers" --argjson c "$commits" --argjson i "$invisible" --argjson s "$signals" --argjson t "$trips" \
    '{date: $d, parsers: $p, commits: $c, invisible: $i, signals: $s, trips: $t}')

tmp=$(mktemp)
grep -v "\"date\":\"$today\"" "$rows" > "$tmp" || true
print -r -- "$row" >> "$tmp"
mv "$tmp" "$rows"

print "rule-failure-survey: $today  hand-rolled parsers $parsers  manual commit requests $commits  invisible-output claims $invisible"
print "rule-failure-survey: signals $signals"
print "rule-failure-survey: unfixed trips $trips"

# osascript ships with macOS; terminal-notifier was not installed here and every rise went unannounced.
notice() {  # <title> <message>
    /usr/bin/osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' -e 'end run' "$1" "$2"
}

# The open trips, and fixes that may be back, are announced every morning there are any: nothing else brings the list back.
waiting=$(print -r -- "$trips" | jq -r 'select(.open > 0 or .maybe > 0)
    | "\(.open) open, \(.repeated) met more than once, \(.after_fix) back after a fix"
      + (if .maybe > 0 then ", \(.maybe) may be back" else "" end) + ". /fix-it-at-its-source list"')
[[ -z "$waiting" ]] || notice "Unfixed agent trips" "$waiting"

previous=$(jq -s --arg cutoff "$since" 'map(select(.date <= $cutoff)) | last // empty' "$rows")
if [[ -z "$previous" ]]; then
    print "rule-failure-survey: no row from 7 or more days ago yet; nothing to compare"
    exit 0
fi

rose=()
jq_get() { print -r -- "$previous" | jq -r ".$1"; }
(( parsers > $(jq_get parsers) )) && rose+=("hand-rolled transcript parsers $(jq_get parsers) to $parsers")
(( commits > $(jq_get commits) )) && rose+=("manual commit requests $(jq_get commits) to $commits")
(( invisible > $(jq_get invisible) )) && rose+=("claims about output you never saw $(jq_get invisible) to $invisible")
# A rate rose when it is up by half and by at least 1 per 100 prompts. An older row may hold no signals.
rose+=("${(@f)$(jq -rn --argjson new "$signals" --argjson old "$previous" '
    ($old.signals // {}) as $was
    | ("refusals", "tool_blocks", "interrupts", "unclear", "corrections", "nudges", "unasked") as $k
    | select($was[$k] != null and $new[$k] != null and $new[$k] >= $was[$k] * 1.5 and $new[$k] >= $was[$k] + 1)
    | "\($k) \($was[$k]) to \($new[$k]) per 100 prompts"')}")
rose=(${rose:#})

if (( ${#rose} == 0 )); then
    print "rule-failure-survey: no count rose against $(jq_get date)"
    exit 0
fi

message="${(j:; :)rose} (7 days, against $(jq_get date))"
print "rule-failure-survey: ROSE: $message"
notice "Rule failures rose" "$message"
