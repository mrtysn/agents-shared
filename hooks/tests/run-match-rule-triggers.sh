#!/bin/bash
# DESC: Check every rule-triggers.tsv pattern matches the same lines under perl as under grep -E
#
# show-rule-at-action.sh matches rows with perl (hooks/lib/match-rule-triggers.pl); the rows are
# written as grep -E patterns. For each row's tools, pattern and exclude this compares the lines
# of a corpus (the hook's case file and the trigger file itself) that grep -E matches with the
# lines perl matches, and refuses a backslash inside [...], which the two read differently.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
TRIGGERS=${1:-$HERE/../rule-triggers.tsv}
CORPUS=$(mktemp)
trap 'rm -f "$CORPUS"' EXIT
cat "$HERE/show-rule-at-action-cases.tsv" "$TRIGGERS" > "$CORPUS"

total=0
failed=0
while IFS=$'\t' read -r id tools field pattern exclude mode scope; do
    case "${id-}" in ''|'#'*) continue ;; esac
    for which in tools pattern exclude; do
        case "$which" in
            tools)   p="^($tools)\$" ;;
            pattern) [ "$field" = none ] && continue; p=$pattern ;;
            exclude) [ "$exclude" = - ] && continue; p=$exclude ;;
        esac
        total=$((total + 1))
        if printf '%s' "$p" | perl -ne 'exit(/(?<!\\)\[(?:\[:[a-z]+:\]|[^\]])*\\/ ? 0 : 1)'; then
            echo "FAIL  $id $which: a backslash inside [...] means a literal to grep and an escape to perl"
            failed=$((failed + 1))
            continue
        fi
        g=$(grep -E -n -e "$p" "$CORPUS" | cut -d: -f1 | tr '\n' ' ' || true)
        q=$(perl -e 'my $p = shift; my $re = qr/$p/m; while (<>) { chomp; print "$. " if $_ =~ $re }' -- "$p" "$CORPUS" 2>&1 || true)
        if [ "$g" != "$q" ]; then
            echo "FAIL  $id $which: grep -E and perl match different lines"
            echo "      grep: $g"
            echo "      perl: $q"
            failed=$((failed + 1))
        fi
    done
done < "$TRIGGERS"

echo "$total patterns, $failed failed"
[ "$failed" -eq 0 ]
