#!/bin/zsh
# DESC: Tests for claude/skills/vet-fable/pick-model.zsh against made-up usage caches
# Run: scripts/tests/test-pick-review-model.zsh
set -u

script=${0:A:h:h:h}/claude/skills/vet-fable/pick-model.zsh
folder=$(mktemp -d)
trap 'rm -rf "${folder:?}"' EXIT
failed=0

check() {  # <name> <want> <cache text, or "" for no file>
    local cache=$folder/usage.json got
    rm -f "$folder/usage.json"
    [[ -z $3 ]] || print -r -- "$3" > $cache
    got=$(USAGE_CACHE=$cache "$script" 2>&1)
    if [[ $got == $2 ]]; then
        print "ok   $1"
    else
        print "FAIL $1: wanted '$2', got '$got'"
        failed=1
    fi
}

fable() {  # <percent> <resets_at>
    print -r -- "{\"fable\": {\"percent\": $1, \"resets_at\": \"$2\"}}"
}

future=2099-01-01T00:00:00.123456+00:00
past=2000-01-01T00:00:00.123456+00:00

check "no file" fable ""
check "bad json" fable "{not json"
check "no fable entry" fable '{"fable": null}'
check "99 percent" fable "$(fable 99 $future)"
check "100 percent, resets later" opus "$(fable 100 $future)"
check "100 percent, reset passed" fable "$(fable 100 $past)"

exit $failed
