#!/bin/zsh
# Replay past Stop-hook refusals through a Stop hook as it stands now, or as it stood at a git revision.
#
# Each "Stop hook feedback" row of the last N days whose text matches --match is a refused turn. The script cuts that
# session's transcript just before the feedback row (the transcript as the hook saw it), feeds the hook a Stop payload
# pointing at the cut copy, and prints one TSV line per refusal: session, time, feedback line, block or pass.
# Run it twice (the working tree, then --rev HEAD) and diff the two outputs to see what a change to a hook or its
# pattern files flips, before committing it. Rows are listed through scripts/extract-session-text.py only.
#
# Usage: replay-stop-hook-refusals.zsh [--days 30] [--match REGEX] [--hook hooks/NAME] [--rev REV] [--exclude-session ID]
#   --match  regex on the feedback text (default: the idle-turn refusal, "ending the turn idle")
#   --hook   hook path relative to the repo root (default hooks/refuse-idle-end-of-turn.sh)
#   --rev    run the hook, its pattern files and the reader as they were at REV (extracted to a temporary folder)
# The away-stretch and background-shell checks are stubbed out, so only the transcript decides. No network, no model.
set -uo pipefail

ROOT=${0:A:h:h}
days=30 match='ending the turn idle' hook=hooks/refuse-idle-end-of-turn.sh rev='' exclude=()
while (( $# )); do
  case $1 in
    --days) days=$2; shift 2 ;;
    --match) match=$2; shift 2 ;;
    --hook) hook=$2; shift 2 ;;
    --rev) rev=$2; shift 2 ;;
    --exclude-session) exclude+=(--exclude-session $2); shift 2 ;;
    -h|--help) sed -n '2,13p' $0; exit 0 ;;
    *) print -u2 "replay-stop-hook-refusals: unknown argument $1 (see --help)"; exit 2 ;;
  esac
done

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
base=$ROOT
if [[ -n $rev ]]; then
  git -C $ROOT archive $rev hooks scripts | tar -x -C $work || { print -u2 "replay-stop-hook-refusals: cannot extract $rev"; exit 2; }
  base=$work
fi
[[ -x $base/$hook || -r $base/$hook ]] || { print -u2 "replay-stop-hook-refusals: no hook at $base/$hook"; exit 2; }

print -r -- $'#!/bin/zsh\nprint \'{"open": false}\'' > $work/away-closed && chmod +x $work/away-closed
print -r -- $'#!/bin/zsh\nexit 0' > $work/no-shell && chmod +x $work/no-shell
export AWAY_OBLIGATION=$work/away-closed SESSION_SHELLS_LISTER=$work/no-shell

python3 $ROOT/scripts/extract-session-text.py --all --days $days --json --max-chars 3000 \
    --grep 'Stop hook feedback' $exclude 2>/dev/null \
  | jq -r --arg m "$match" 'select((.text // "") | test($m)) | [.session, .time, .line] | @tsv' \
  | while IFS=$'\t' read -r sid time line; do
      src=( ${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects/*/$sid.jsonl(N) )
      (( $#src )) || continue
      t=$work/cut.jsonl
      head -n $line $src[1] > $t
      out=$(jq -cn --arg p $t '{session_id: "replay", transcript_path: $p, stop_hook_active: false, hook_event_name: "Stop"}' \
            | zsh $base/$hook 2>/dev/null)
      got=pass
      [[ $(print -r -- "$out" | jq -r '.decision // empty' 2>/dev/null) == block ]] && got=block
      print -r -- "$sid"$'\t'"$time"$'\t'"$line"$'\t'"$got"
    done
