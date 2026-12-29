#!/bin/zsh
# Runs scripts/sync-agy-config.zsh against a temp agy config folder and a temp Claude config,
# and checks what it writes, keeps and removes.
set -u
here="${0:A:h}"
repo="${here:h:h}"
sync="$repo/scripts/sync-agy-config.zsh"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/agy-sync-test.XXXXXX")"
trap 'rm -rf -- "$tmp"' EXIT
agy="$tmp/agy" claude="$tmp/claude"
mkdir -p "$agy/rules" "$agy/skills/someone-elses" "$claude"
fails=0 n=0
ok() { (( n++ )); eval "$2" || { (( fails++ )); print -r -- "FAIL $1"; }; }
# XDG_CONFIG_HOME points at an empty folder, so this machine's own agy-hooks.local.tsv stays out.
run() { XDG_CONFIG_HOME="${XDG_CONFIG_HOME_TEST:-$tmp/no-xdg}" AGY_CONFIG_DIR="$agy" CLAUDE_CONFIG_DIR="$claude" "$sync" "$@" > "$tmp/out" 2>&1; }

# Things that are not ours, which the sync must leave alone.
print -r -- '{"my-hook": {"Stop": []}}' > "$agy/hooks.json"
print -r -- 'mine' > "$agy/rules/my-rule.md"
ln -s "$tmp" "$agy/skills/archify"    # a name taken by a foreign link
# Stale entries of ours, which it must remove.
print -r -- 'old' > "$agy/rules/agents-shared--gone-rule.md"
ln -s "$repo/claude/skills/gone-skill" "$agy/skills/gone-skill"
mkdir -p "$agy/skills/gone-cmd"; : > "$agy/skills/gone-cmd/.agents-shared-generated"

run; rc=$?
ok "first run exits 0" '[[ $rc == 0 ]]'
ok "a rule stub includes its source" '[[ "$(<"$agy/rules/agents-shared--answer-shape.md")" == *"@[answer-shape]($repo/claude/rules/answer-shape.md)"* ]]'
ok "rule stubs are always on" '[[ "$(<"$agy/rules/agents-shared--answer-shape.md")" == *"trigger: always_on"* ]]'
ok "the harness note is written" '[[ -f "$agy/rules/agents-shared--00-harness.md" ]]'
ok "an excluded rule is left out" '[[ ! -e "$agy/rules/agents-shared--end-every-turn-with-a-next-step.md" ]]'
ok "personal rules stay out without the personal profile" '[[ -z "$(print -l "$agy"/rules/*personal*(N))" ]]'
ok "a skill is linked" '[[ "$(readlink "$agy/skills/grilling")" == "$repo/claude/skills/grilling" ]]'
ok "a command becomes a generated skill" '[[ -f "$agy/skills/refocus/.agents-shared-generated" && "$(<"$agy/skills/refocus/SKILL.md")" == *"name: refocus"* ]]'
ok "a foreign link keeps its name" '[[ "$(readlink "$agy/skills/archify")" == "$tmp" ]]'
ok "the taken name is reported" '[[ "$(<"$tmp/out")" == *"left alone: "*archify* ]]'
ok "a foreign folder is kept" '[[ -d "$agy/skills/someone-elses" ]]'
ok "a foreign rule is kept" '[[ "$(<"$agy/rules/my-rule.md")" == mine ]]'
ok "a stale rule of ours is removed" '[[ ! -e "$agy/rules/agents-shared--gone-rule.md" ]]'
ok "a stale link of ours is removed" '[[ ! -L "$agy/skills/gone-skill" ]]'
ok "a stale generated skill is removed" '[[ ! -e "$agy/skills/gone-cmd" ]]'
ok "other hooks.json entries are kept" 'python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if \"my-hook\" in d and \"agents-shared\" in d else 1)" "$agy/hooks.json"'
ok "hooks go through the adapter" 'grep -q "agy-hook-adapter.py PreToolUse $repo/hooks/require-absolute-rm.sh" "$agy/hooks.json"'
ok "SessionStart takes a flat handler list, tool events a matcher group" 'python3 -I -c "import json,sys; e=json.load(open(sys.argv[1]))[\"agents-shared\"]; sys.exit(0 if \"command\" in e[\"SessionStart\"][0] and \"matcher\" in e[\"PreToolUse\"][0] else 1)" "$agy/hooks.json"'
ok "a Bash hook also matches input sent to a running task" 'grep -q "\"matcher\": \"run_command|manage_task\"" "$agy/hooks.json"'
if command -v agy >/dev/null; then
    mkdir -p "$tmp/plugin"
    print -r -- '{"name":"syncchk","version":"0.0.1","description":"sync test"}' > "$tmp/plugin/plugin.json"
    cp "$agy/hooks.json" "$tmp/plugin/hooks.json"
    mkdir -p "$tmp/plugin/skills"
    for d in "$agy"/skills/*(N); do
        [[ -f "$d/SKILL.md" ]] && ln -s "${d:A}" "$tmp/plugin/skills/${d:t}"
    done
    agy plugin validate "$tmp/plugin" > "$tmp/validate" 2>&1; vrc=$?
    ok "agy's own validator accepts the hooks and every skill" '[[ $vrc == 0 ]] || { grep "✗" "$tmp/validate"; false; }'
fi

run; rc=$?
ok "a second run changes nothing" '[[ $rc == 0 && "$(<"$tmp/out")" == *"0 changed"*"0 changed"*"0 rewritten"* ]]'

mkdir -p "$tmp/xdg/agents-shared"
printf 'PreToolUse\tRead|Grep\tpython3 "$HOME/guard.py"\n' > "$tmp/xdg/agents-shared/agy-hooks.local.tsv"
XDG_CONFIG_HOME_TEST="$tmp/xdg" run
ok "this machine's own hooks are added through zsh" 'grep -q "PreToolUse /bin/zsh -c" "$agy/hooks.json"'
ok "a local hook's Read|Grep matches agy's read and search tools" 'grep -q "read_file|view_file|view_file_outline|grep_search" "$agy/hooks.json"'
ok "the local hook is counted" '[[ "$(<"$tmp/out")" == *"1 from this machine"* ]]'
run
ok "dropping the local file drops its hook" '! grep -q "/bin/zsh -c" "$agy/hooks.json"'

print -r -- 'AGENT_PROFILE=personal' > "$claude/paths.local.sh"
run
ok "the personal profile adds personal rules" '[[ -n "$(print -l "$agy"/rules/agents-shared--*(N) | grep -F -f <(ls "$repo/claude/rules/personal"))" ]]'

AGY_RULES_BUDGET=1000 run; rc=$?
ok "rules over agy's budget fail" '[[ $rc == 1 && "$(<"$tmp/out")" == *"over agy"* ]]'

print "sync-agy-config tests: $n cases, $fails failed"
(( fails == 0 ))
