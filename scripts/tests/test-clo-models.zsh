#!/bin/zsh
# Checks clo's model menu against a stand-in claude: it lists what Claude Code answers with,
# and keeps a usable menu when Claude Code stops answering.
set -u
clo="${0:A:h}/../clo"
stub="$(mktemp -d "${TMPDIR:-/tmp}/clo-models.XXXXXX")"
trap 'rm -rf -- "$stub"' EXIT

# Answers the initialize request with $stub/models.json; no file, no answer.
cat > "$stub/claude" <<EOT
#!/bin/zsh
print -r -- run >> "$stub/runs"
cat >/dev/null
cat "$stub/models.json" 2>/dev/null
EOT
chmod +x "$stub/claude"

answer() {  # answer 'JSON-MODEL-OBJECTS'
    print -r -- '{"type":"system"}'$'\n''{"type":"control_response","response":{"response":{"models":['"$1"']}}}' > "$stub/models.json"
}
m() { print -rn -- "{\"value\":\"$1\",\"resolvedModel\":\"$2\",\"displayName\":\"$3\"${4:+,\"overflow\":true}}"; }
run() { env -u CLAUDE_CONFIG_DIR HOME="$stub" XDG_STATE_HOME="$stub/state" XDG_CONFIG_HOME="$stub/xdg" \
    PATH="$stub:${PATH//$HOME\/bin:/}" "$clo" "$@" 2>"$stub/err"; }

fails=0 n=0
expect() {  # expect NAME WANT GOT
    (( n++ ))
    [[ "$2" == "$3" ]] && return
    (( fails++ )); print -r -- "FAIL $1"; print -r -- "  want: ${(qqq)2}"; print -r -- "  got:  ${(qqq)3}"
}
claude_rows() { grep -v '(agy)' || true; }

expect "with no answer ever, the family aliases" $'Fable\nOpus\nSonnet\nHaiku' "$(run --list | claude_rows)"

answer "$(m default id-opus Default),$(m opus id-opus 'Opus 9'),$(m sonnet id-sonnet 'Sonnet 9'),$(m nova id-nova 'Nova 1'),$(m fable id-fable 'Fable 9'),$(m old id-old 'Opus 8' overflow)"
expect "Claude Code's list, ordered by family, a new family last, no old or duplicate default rows" \
    $'Fable 9\nOpus 9\nSonnet 9\nNova 1' "$(run --refresh-models | claude_rows)"
expect "--menu-json reads the same list" 'fable opus sonnet nova' \
    "$(run --menu-json | jq -r '[.models[].value] | join(" ")')"

answer "$(m default id-only 'Default')"
expect "a default that is its model's only row is kept" 'Default' "$(run --refresh-models | claude_rows)"

answer "$(m opus id-opus 'Opus 10')"
run --refresh-models >/dev/null
rm -f -- "$stub/models.json"
run --refresh-models >/dev/null; expect "a silent claude makes the refresh fail" 1 $?
expect "and the last list stays" 'Opus 10' "$(run --list | claude_rows)"
run --menu-json >/dev/null
expect "and --menu-json says it was not renewed" 1 "$(grep -c 'not renewed' "$stub/err")"

print -r -- '{"type":"control_response","response":{"response":{"something_else":[]}}}' > "$stub/models.json"
run --refresh-models >/dev/null; expect "an answer of another shape fails too" 1 $?
expect "and keeps the last list" 'Opus 10' "$(run --list | claude_rows)"

# A row without a name or a value refuses the whole answer.
for bad in '{"value":"opus","resolvedModel":"x","label":"Opus 11"}' '{"id":"opus","resolvedModel":"x","displayName":"Opus 11"}' \
           '{"value":"opus","resolvedModel":"x","displayName":""}'; do
    answer "$(m sonnet id-sonnet 'Sonnet 11'),$bad"
    run --refresh-models >/dev/null; expect "a partly renamed answer fails: $bad" 1 $?
    expect "and keeps the last list: $bad" 'Opus 10' "$(run --list | claude_rows)"
done

answer "$(m opus id-opus 'Opus 11'),$(m id-old id-old 'Opus 8')"
expect "with no overflow field anywhere, rows named by a full id are left out" \
    'Opus 11' "$(run --refresh-models | claude_rows)"

runs() { wc -l < "$stub/runs" | tr -d ' '; }
tried=("$stub"/state/clo/models/*.tried)
before=$(runs)
run --list >/dev/null; run --menu-json >/dev/null; sleep 0.5
expect "reading the menu again within the hour starts no claude" $before $(runs)

answer "$(m opus id-opus 'Opus 12')"
touch -t 202001010000 "$tried"
run --list >/dev/null  # over an hour old: starts the background renewal
repeat 50 { [[ "$(run --list | claude_rows)" == 'Opus 12' ]] && break; sleep 0.1 }
expect "after an hour, reading the menu renews the list in the background" 'Opus 12' "$(run --list | claude_rows)"

answer "$(m opus id-opus 'Opus 13')"
print -r -- /another/claude > "$tried"
run --list >/dev/null
repeat 50 { [[ "$(run --list | claude_rows)" == 'Opus 13' ]] && break; sleep 0.1 }
expect "another claude renews it at once" 'Opus 13' "$(run --list | claude_rows)"
sleep 0.5  # let the renewals end before the trap removes their folder

print -r -- "$((n - fails))/$n passed"
(( ! fails ))
