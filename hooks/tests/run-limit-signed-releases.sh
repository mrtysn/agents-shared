#!/bin/bash
# DESC: Run the limit-signed-releases hook through its cases, each against a fresh log
#
# Each case seeds a temporary log, feeds one payload, and checks the verdict (pass = 0, block = 2)
# and the log's lines after. Payloads carry $CWD as their cwd; the made-up repos they run in are
# written under the same temp folder.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
HOOK="$HERE/../limit-signed-releases.py"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
FAILS=0
FX="$WORK/fx"
CWD=$FX
NOW=$(date +%s)

# Made-up repos: a backend whose release.zsh signs nothing, add-ons that sign in different ways.
mkdir -p "$FX/backend/scripts" "$FX/addon/scripts" "$FX/addon/tools" "$FX/addon2" "$FX/addon3/scripts" \
    "$FX/addon4/scripts" "$FX/addon5/scripts"
cat > "$FX/backend/scripts/release.zsh" <<'EOF'
#!/bin/zsh
# Packs and tags the packages; signs nothing.
dotnet pack -o out && git tag "$2" && gh release create "$2"
EOF
cat > "$FX/backend/scripts/check-commit.zsh" <<'EOF'
#!/bin/zsh
for p in "$@"; do zsh -n "$p"; done
EOF
cat > "$FX/addon/scripts/release.zsh" <<'EOF'
#!/bin/zsh
cd extension
doppler run --project p --config prd -- npx web-ext sign --channel unlisted --ignore-files "web-ext-artifacts"
EOF
cat > "$FX/addon/tools/fetch-signed.py" <<'EOF'
# Fetches a version AMO signed after web-ext sign gave up waiting.
"""`web-ext sign` submits, then polls; this only reads."""
import urllib.request
urllib.request.urlopen("https://addons.mozilla.org/api/v5/addons/addon/x@y/versions/v1.0/")
EOF
cat > "$FX/addon3/scripts/ship.zsh" <<'EOF'
#!/bin/zsh
npx web-ext sign --channel unlisted
EOF
cat > "$FX/addon4/scripts/release.zsh" <<'EOF'
#!/bin/zsh
./scripts/sign.zsh "$@"
EOF
cat > "$FX/addon4/scripts/sign.zsh" <<'EOF'
#!/bin/zsh
cd extension && npx web-ext sign --channel unlisted
EOF
cat > "$FX/addon5/scripts/ship.zsh" <<'EOF'
#!/bin/zsh
npm run sign
EOF
echo '{"scripts": {"sign": "web-ext sign --channel unlisted"}}' > "$FX/addon2/package.json"
echo '{"scripts": {"sign": "web-ext sign --channel unlisted"}}' > "$FX/addon5/package.json"
chmod +x "$FX"/*/scripts/*.zsh

# pre <log> <command> [background]: run the hook before a command from $CWD; prints pass or block
pre() {
    local got
    set +e
    jq -n --arg c "$2" --arg d "$CWD" --argjson bg "${3:-false}" \
        '{hook_event_name: "PreToolUse", cwd: $d, tool_use_id: "toolu_test", tool_name: "Bash",
          tool_input: {command: $c, run_in_background: $bg}}' \
        | SIGNED_RELEASE_LOG=$1 "$HOOK" 2>/dev/null
    got=$?
    set -e
    case $got in 0) echo pass ;; 2) echo block ;; *) echo "exit $got" ;; esac
}

# result <name> <ok: 0 or 1> <what it got>
result() {
    if [ "$2" = 0 ]; then echo "ok    $1"; else echo "FAIL  $1: $3"; FAILS=$((FAILS + 1)); fi
}

lines_of() { grep -c . "$1" || true; }

# check <name> <expected verdict> <expected log lines after> <command> [seconds-ago...]
check() {
    local name=$1 want=$2 lines=$3 command=$4; shift 4
    local log="$WORK/log" now verdict after
    now=$(date +%s)
    : > "$log"
    for ago in "$@"; do echo $((now - ago)) >> "$log"; done
    verdict=$(pre "$log" "$command")
    after=$(lines_of "$log")
    local ok=0
    [ "$verdict" = "$want" ] && [ "$after" = "$lines" ] || ok=1
    result "$name" $ok "got $verdict with $after logged, wanted $want with $lines"
}

# rows <name> <expected verdict> <expected log lines after> <command> [log line...]
rows() {
    local name=$1 want=$2 lines=$3 command=$4; shift 4
    local log="$WORK/log" verdict after
    : > "$log"
    for row in "$@"; do echo "$row" >> "$log"; done
    verdict=$(pre "$log" "$command")
    after=$(lines_of "$log")
    local ok=0
    [ "$verdict" = "$want" ] && [ "$after" = "$lines" ] || ok=1
    result "$name" $ok "got $verdict with $after logged, wanted $want with $lines"
}

# post <name> <event> <id> <command> <output> <background> <expected lines> <pattern> <expected matches> [log line...]
post() {
    local name=$1 event=$2 id=$3 command=$4 output=$5 bg=$6 lines=$7 pattern=$8 matches=$9; shift 9
    local log="$WORK/log" after found
    : > "$log"
    for row in "$@"; do echo "$row" >> "$log"; done
    set +e
    jq -n --arg e "$event" --arg i "$id" --arg c "$command" --arg o "$output" --arg d "$CWD" --argjson bg "$bg" \
        '{hook_event_name: $e, cwd: $d, tool_use_id: $i, tool_name: "Bash",
          tool_input: {command: $c, run_in_background: $bg}}
         + (if $e == "PostToolUseFailure" then {error: ("Exit code 1\n" + $o)}
            else {tool_response: {stdout: $o, stderr: "", interrupted: false, isImage: false}} end)' \
        | SIGNED_RELEASE_LOG=$log "$HOOK" 2>/dev/null
    local got=$?
    set -e
    after=$(lines_of "$log")
    found=$(grep -cE "$pattern" "$log" || true)
    local ok=0
    [ $got -eq 0 ] && [ "$after" = "$lines" ] && [ "$found" = "$matches" ] || ok=1
    result "$name" $ok "exit $got, $after lines with $found matching /$pattern/, wanted $lines with $matches"
}

SIGN='cd extension && doppler run --project firefox-signing --config prd -- npx web-ext sign --channel unlisted'
H=3600
# What counts as a signing, with an empty log: logged once.
check "the usual doppler + npx signing"            pass 1 "$SIGN"
check "web-ext sign alone"                         pass 1 'web-ext sign --channel unlisted'
check "npx --yes web-ext sign"                     pass 1 'npx --yes web-ext sign'
check "a pinned version"                           pass 1 'npx web-ext@8 sign'
check "a flag before sign"                         pass 1 'web-ext --verbose sign'
check "sign; with no space"                        pass 1 'web-ext sign; echo done'
check "yarn and pnpm dlx"                          pass 1 'yarn web-ext sign && pnpm dlx web-ext sign'
check "an env prefix"                              pass 1 'WEB_EXT_API_KEY=x web-ext sign'
check "inside bash -c"                             pass 1 'bash -c "cd extension && npx web-ext sign"'
check "inside zsh -c, single quotes"               pass 1 "zsh -c 'npx web-ext sign --channel unlisted'"
check "a repo's release.zsh"                       pass 1 'tools/release.zsh'
check "zsh running a release.zsh"                  pass 1 'zsh ./tools/release.zsh'
check "curl to AMO's upload API"                   pass 1 'curl -X POST https://addons.mozilla.org/api/v5/addons/upload/ -F upload=@x.xpi'
# What does not.
check "a release script's dry run"                 pass 0 'tools/release.zsh --dry-run'
check "a release script's help"                    pass 0 'zsh tools/release.zsh --help' 
check "an unrelated command"                       pass 0 'ls -la'
check "web-ext run and lint"                       pass 0 'npx web-ext run && npx web-ext lint'
check "a quoted mention in a commit message"       pass 0 'git commit -m "ship web-ext sign batch"'
check "a grep for it"                              pass 0 'grep -r web-ext sign .'
check "curl to another AMO page"                   pass 0 'curl https://addons.mozilla.org/en-US/firefox/'
# AMO's limits: 3 a minute, 10 an hour, 24 a day.
check "a third in a minute passes"                 pass 3 "$SIGN" 10 20
check "a fourth in a minute is refused"            block 3 "$SIGN" 10 20 30
check "a tenth in an hour passes"                  pass 10 "$SIGN" 100 200 300 400 500 600 700 800 900
check "an eleventh in an hour is refused"          block 10 "$SIGN" 100 200 300 400 500 600 700 800 900 1000
check "the 24th in a day passes"                   pass 24 "$SIGN" $(for i in $(seq 1 23); do echo $((i * H - 60)); done)
check "the 25th in a day is refused"               block 24 "$SIGN" $(for i in $(seq 1 24); do echo $((i * H - 3000)); done)
check "signings older than a day do not count"     pass 4 "$SIGN" 90000 90001 90002

# Judged by what a script runs, not by its name. In a repo whose release.zsh signs nothing:
CWD=$FX/backend
check "a release.zsh that signs nothing: check mode"     pass 0 'scripts/release.zsh check v0.1.0'
check "the same in prepare mode"                         pass 0 'scripts/release.zsh prepare v0.1.0'
check "the same with --self-test"                        pass 0 'scripts/release.zsh --self-test'
check "the same by absolute path"                        pass 0 "$FX/backend/scripts/release.zsh check v1"
check "a shell running a gate that names it as a path"   pass 0 'zsh scripts/check-commit.zsh scripts/release.zsh docs/a.md'
check "the same with the daily window full"              pass 24 'scripts/release.zsh check v0.1.0' $(for i in $(seq 1 24); do echo $((i * H - 3000)); done)
check "a heredoc line that begins with the script"       pass 0 $'cat > notes.md <<\'EOF\'\n    scripts/release.zsh prepare|check|publish vX.Y.Z\nEOF'
check "a heredoc body with an apostrophe and the name"   pass 0 $'cat > notes.md <<\'EOF\'\nthe owner\'s release.zsh signs nothing\nEOF'
check "a heredoc body that shows web-ext sign"           pass 0 $'cat > notes.md <<EOF\nnpx web-ext sign --channel unlisted\nEOF'
check "curl GET of an upload's status"                   pass 0 'curl https://addons.mozilla.org/api/v5/addons/upload/abc/'
check "a release.zsh that cannot be resolved"            pass 1 '$REPO/scripts/release.zsh publish'
check "a release.zsh missing where it would run"         pass 1 'tools/release.zsh'
check "cd into an add-on repo, then its release.zsh"     pass 1 "cd $FX/addon && scripts/release.zsh publish 1.2.0"
CWD=$FX/addon
check "an add-on's release.zsh that signs"               pass 1 'scripts/release.zsh publish 1.2.0'
check "the same with --dry-run"                          pass 0 'scripts/release.zsh publish 1.2.0 --dry-run'
check "a script that only reads AMO's API"               pass 0 'python3 tools/fetch-signed.py'
check "the same run as a path, web-ext sign in its prose" pass 0 'tools/fetch-signed.py'
check "npx web-ext lint"                                 pass 0 'npx web-ext lint'
CWD=$FX
check "a signing script with another name"               pass 1 'addon3/scripts/ship.zsh'
check "a release.zsh that hands off to sign.zsh"         pass 1 'addon4/scripts/release.zsh'
check "npm run sign, web-ext sign in package.json"       pass 1 'cd addon2 && npm run sign'
check "a script that runs npm run sign"                  pass 1 'addon5/scripts/ship.zsh'
check "curl PUT to AMO's v5 add-on endpoint"             pass 1 'curl -X PUT https://addons.mozilla.org/api/v5/addons/addon/x@y/ -d @v.json'
check "curl PUT to AMO's v4 signing endpoint"            pass 1 'curl -X PUT https://addons.mozilla.org/api/v4/addons/x@y/versions/1.0/ -F upload=@a.xpi'
check "a multi-line bash -c"                             pass 1 $'bash -c \'\n  cd extension\n  npx web-ext sign\n\' # it\'s the release'
check "a here-string is not a heredoc"                   pass 1 $'cat <<< \'x\'\nnpx web-ext sign'
CWD=$FX/addon2
check "yarn sign, web-ext sign in package.json"          pass 1 'yarn sign'
CWD=$FX

# The log's other lines.
UPLOADS19=()
for k in $(seq 1 19); do UPLOADS19+=("upload $((NOW - 60 * k)) toolu_u"); done
UPLOADS20=("${UPLOADS19[@]}" "upload $((NOW - 1200)) toolu_u")
rows "an until ahead refuses the next signing"      block 1 "$SIGN" "until $((NOW + 600))"
rows "an until passed allows it"                    pass 2  "$SIGN" "until $((NOW - 5))"
rows "20 uploads in the last hour refuse"           block 20 "$SIGN" "${UPLOADS20[@]}"
rows "19 uploads in the last hour allow"            pass 20 "$SIGN" "${UPLOADS19[@]}"
rows "lines stamped with ids count like bare ones"  block 3 "$SIGN" "$((NOW - 10)) toolu_a" "$((NOW - 20)) toolu_b" "$((NOW - 30)) toolu_c"

# After the command: web-ext's own lines.
OK=$'Waiting for validation...\nWaiting for approval...\nSigned xpi downloaded: x.xpi'
THROTTLED=$'\nWebExtError: Submission failed (2): Too Many Requests\n{\n  "detail": "Request was throttled. Expected available in 3600 seconds."\n}'
post "a stamped signing's output adds only its upload"   PostToolUse toolu_s1 'scripts/release.zsh publish 1.2.0' "$OK" false 2 '^upload ' 1 "$NOW toolu_s1"
post "an unstamped command's output adds a submission"  PostToolUse toolu_m1 'make ship' "$OK" false 2 '^[0-9]+ ' 1
post "two approvals after one stamp add one"            PostToolUse toolu_s2 'make ship' $'Waiting for approval...\nWaiting for approval...' false 2 '^[0-9]+ ' 2 "$NOW toolu_s2"
post "AMO's throttle is kept as an until"               PostToolUseFailure toolu_f1 'make ship' "$THROTTLED" false 2 '^until ' 1
until_at=$(sed -n 's/^until //p' "$WORK/log")
ok=0
[ -n "$until_at" ] && [ "$until_at" -gt $((NOW + 3500)) ] && [ "$until_at" -le $(($(date +%s) + 3600)) ] || ok=1
result "the until is AMO's wait from now" $ok "until $until_at, now $NOW"
verdict=$(pre "$WORK/log" "$SIGN")
ok=0
[ "$verdict" = block ] || ok=1
result "the next signing is refused until then" $ok "got $verdict"
post "a background call adds nothing"                   PostToolUse toolu_b1 'make ship' "$OK" true 1 '^[0-9]+ ' 1 "$NOW toolu_b1"
post "a stamp stays without web-ext's lines"            PostToolUse toolu_s3 'scripts/release.zsh publish 1.2.0' 'all good' false 1 '^[0-9]+ ' 1 "$NOW toolu_s3"
post "a command that only reads text adds nothing"      PostToolUse toolu_r1 'cat sign.log | tail -5' "$OK" false 0 '.' 0
post "quoted marker text mid-line adds nothing"         PostToolUse toolu_r2 'make docs' 'it prints "Waiting for approval..." then waits' false 0 '.' 0
post "a throttle without web-ext's failure line"        PostToolUse toolu_r3 'make x' 'API throttled, retry in 3600 seconds' false 0 '.' 0

[ $FAILS -eq 0 ] && echo "all passed" || { echo "$FAILS FAILED"; exit 1; }
