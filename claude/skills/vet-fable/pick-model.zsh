#!/bin/zsh -f
# DESC: Print the model a second opinion runs on: fable, or opus while the fable quota is used up
# Reads the status line's local cache; no network. A missing or unreadable cache prints fable.
cache=${USAGE_CACHE:-$HOME/.cache/cc-statusline/usage.json}
spent=$(jq -r 'select(.fable.percent >= 100) | .fable.resets_at
  | select((sub("\\.[0-9]+"; "") | sub("\\+00:00$"; "Z") | fromdateiso8601) > now)' $cache 2>/dev/null)
[[ -n $spent ]] && print opus || print fable
