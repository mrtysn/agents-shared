#!/bin/zsh
# DESC: Write Antigravity CLI (agy) config from agents-shared: rules (as includes), skills and commands (as skills), and the ported hooks
set -euo pipefail

usage() {
    cat <<'EOF'
sync-agy-config.zsh [--quiet]

Makes Antigravity CLI (agy) load the agents-shared setup, from the same files Claude Code
reads. clo runs it before every agy launch; running it by hand is the same.

  rules     ~/.gemini/config/rules/agents-shared--<rule>.md, one per rule in claude/rules/
            (and claude/rules/personal/ on the personal profile), each a stub that includes
            the source with @[name](path), so an edit to a rule needs no re-run. Rules named
            in scripts/agy-rules-exclude.txt stay out. agents-shared--00-harness.md says what
            differs under agy. Fails when the rules come to more than 20,000 tokens (agy's
            limit; estimated as characters / 4).
  skills    ~/.gemini/config/skills/<name>: a link to each skill folder in claude/skills/
            (and claude/skills/personal/ on the personal profile); skill groups are skipped.
            Each command in claude/commands/ becomes a generated skill folder of its name.
  hooks     the "agents-shared" entry of ~/.gemini/config/hooks.json: each hook listed in
            scripts/agy-hooks.tsv, run through scripts/agy-hook-adapter.py. Other entries
            in that file are kept. This machine's own hooks are added from
            ${XDG_CONFIG_HOME:-~/.config}/agents-shared/agy-hooks.local.tsv (untracked;
            shape: scripts/agy-hooks.local.tsv.example): event, matcher, shell command.

Only what it made is touched: files named agents-shared--*, links into this repo, skill
folders holding .agents-shared-generated, and the "agents-shared" key of hooks.json. Its
own entries that no longer have a source are removed. A name already taken by something
else is reported and left alone.

AGY_CONFIG_DIR overrides ~/.gemini/config (tests). The profile is read from the Claude
config folder (CLAUDE_CONFIG_DIR, else ~/.claude) with scripts/agent-profile.
EOF
}

quiet=0
case "${1:-}" in
    -h|--help) usage; exit 0 ;;
    --quiet) quiet=1 ;;
    "") ;;
    *) print -u2 "sync-agy-config: unknown argument $1"; exit 2 ;;
esac

say() { (( quiet )) || print -r -- "$*"; }

script_dir="${0:A:h}"
repo="${script_dir:h}"
agy_dir="${AGY_CONFIG_DIR:-$HOME/.gemini/config}"
claude_dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
profile="$("$script_dir/agent-profile" "$claude_dir")" || exit 1
budget="${AGY_RULES_BUDGET:-20000}"  # agy's limit; the override is for tests

mkdir -p "$agy_dir/rules" "$agy_dir/skills"

# ── Rules ──────────────────────────────────────────────────────────────────────
typeset -A excluded
while IFS= read -r line; do
    [[ -z "$line" || "$line" == \#* ]] && continue
    excluded[$line]=1
done < "$script_dir/agy-rules-exclude.txt"

rule_srcs=("$repo"/claude/rules/*.md(N))
[[ "$profile" == personal ]] && rule_srcs+=("$repo"/claude/rules/personal/*.md(N))

harness_note="---
trigger: always_on
---
# Running in Antigravity CLI (agy)

The rules that follow come from agents-shared and were written for Claude Code. Under agy:

- \$AGENTS_SHARED is $repo. Read it as that path wherever a rule or skill names it.
- Claude Code tools named in the rules map to agy's: AskUserQuestion means asking in plain
  text with numbered options, the recommended one first; Bash is run_command (and
  manage_task for a running command); Read is read_file; Edit and Write are edit_file and
  write_file; Grep and Glob are grep_search and find_by_name; Agent and subagents are agy's
  subagents.
- agy loads AGENTS.md and GEMINI.md from a repo, never CLAUDE.md. Before acting in a repo,
  read its CLAUDE.md (and .claude/CLAUDE.md) yourself and follow it.
- Only the hooks listed in \$AGENTS_SHARED/scripts/agy-hooks.tsv run here. Where a rule says a
  hook enforces it and that hook is not listed, apply the rule yourself.
- Where a rule says its full text appears at an action, that text is
  \$AGENTS_SHARED/docs/on-demand/<id>.md: read it before the action if it has not appeared."

typeset -A wanted
total=${#harness_note}
for src in $rule_srcs; do
    name="${src:t}"
    [[ -n "${excluded[$name]:-}" ]] && continue
    total=$(( total + $(wc -c < "$src") ))
    wanted[agents-shared--${name}]="---
trigger: always_on
---
@[${name%.md}]($src)"
done
wanted[agents-shared--00-harness.md]="$harness_note"

tokens=$(( total / 4 ))
if (( tokens > budget )); then
    print -u2 "sync-agy-config: the rules come to about $tokens tokens, over agy's $budget-token limit."
    print -u2 "  Add rules agy can do without to $script_dir/agy-rules-exclude.txt, then run again."
    exit 1
fi

write_if_changed() {  # FILE CONTENT
    if [[ ! -f "$1" ]] || [[ "$(<"$1")" != "$2" ]]; then
        print -r -- "$2" > "$1"
        return 0
    fi
    return 1
}

rules_changed=0
for f in ${(k)wanted}; do
    write_if_changed "$agy_dir/rules/$f" "${wanted[$f]}" && rules_changed=$(( rules_changed + 1 ))
done
for f in "$agy_dir"/rules/agents-shared--*.md(N); do
    [[ -n "${wanted[${f:t}]:-}" ]] && continue
    rm -- "$f"; rules_changed=$(( rules_changed + 1 ))
done

# ── Skills and commands ────────────────────────────────────────────────────────
typeset -A skill_links skill_gen
skipped_groups=()
for d in "$repo"/claude/skills/*(N/); do
    [[ "${d:t}" == personal ]] && continue
    if [[ -f "$d/SKILL.md" ]]; then skill_links[${d:t}]="$d"
    else skipped_groups+=("${d:t}"); fi
done
if [[ "$profile" == personal ]]; then
    for d in "$repo"/claude/skills/personal/*(N/); do
        [[ -f "$d/SKILL.md" ]] && skill_links[${d:t}]="$d"
    done
fi
for f in "$repo"/claude/commands/*.md(N); do
    name="${f:t:r}"
    [[ -n "${skill_links[$name]:-}" ]] && continue
    desc="$(awk 'NR==1 && $0!="---"{exit} NR>1 && $0=="---"{exit} NR>1 && /^description:/{sub(/^description:[ ]*/,""); print; exit}' "$f")"
    [[ -n "$desc" ]] || continue
    body="$(awk 'NR==1 && $0=="---"{fm=1; next} fm && $0=="---"{fm=0; next} !fm' "$f")"
    skill_gen[$name]="---
name: $name
description: $desc
---
$body"
done

skills_changed=0 taken=()
for name in ${(k)skill_links}; do
    dst="$agy_dir/skills/$name" src="${skill_links[$name]%/}"
    if [[ -L "$dst" ]]; then
        [[ "$(readlink "$dst")" == "$src" ]] && continue
        [[ "$(readlink "$dst")" == "$repo"/* ]] || { taken+=("$name"); continue; }
        rm -- "$dst"
    elif [[ -e "$dst" ]]; then
        taken+=("$name"); continue
    fi
    ln -s "$src" "$dst"; skills_changed=$(( skills_changed + 1 ))
done
for name in ${(k)skill_gen}; do
    dst="$agy_dir/skills/$name"
    if [[ -e "$dst" || -L "$dst" ]] && [[ ! -f "$dst/.agents-shared-generated" ]]; then
        taken+=("$name"); continue
    fi
    mkdir -p "$dst"; : > "$dst/.agents-shared-generated"
    write_if_changed "$dst/SKILL.md" "${skill_gen[$name]}" && skills_changed=$(( skills_changed + 1 ))
done
for dst in "$agy_dir"/skills/*(N); do
    name="${dst:t}"
    if [[ -L "$dst" && "$(readlink "$dst")" == "$repo"/* && -z "${skill_links[$name]:-}" ]]; then
        rm -- "$dst"; skills_changed=$(( skills_changed + 1 ))
    elif [[ -f "$dst/.agents-shared-generated" && -z "${skill_gen[$name]:-}" ]]; then
        rm -r -- "$dst"; skills_changed=$(( skills_changed + 1 ))
    fi
done

# ── Hooks ──────────────────────────────────────────────────────────────────────
local_hooks="${XDG_CONFIG_HOME:-$HOME/.config}/agents-shared/agy-hooks.local.tsv"
hooks_out="$(python3 -I - "$script_dir/agy-hooks.tsv" "$repo" "$agy_dir/hooks.json" "$local_hooks" <<'PY'
import json, os, shlex, sys
tsv, repo, out, local = sys.argv[1:5]
# Claude Code tool -> agy tools. manage_task is a shell tool too: its send_input types into a
# running command. list_dir names a directory, so it is checked as a search.
agy = {"Bash": "run_command|manage_task", "Read": "read_file|view_file|view_file_outline",
       "Write": "write_file|write_to_file",
       "Edit": "edit_file|replace_file_content|multi_replace_file_content",
       "Grep": "grep_search|search_files|find_by_name|list_dir"}
# agy groups handlers under a matcher only for tool events; the others take a flat list.
tool_events = ("PreToolUse", "PostToolUse")
adapter = os.path.join(repo, "scripts", "agy-hook-adapter.py")
events = {}

def add(event, matcher, argv):
    cmd = " ".join(shlex.quote(p) for p in [adapter, event, *argv])
    handler = {"type": "command", "command": cmd, "timeout": 60}
    if event not in tool_events:
        events.setdefault(event, []).append(handler)
        return
    regex = "|".join(agy.get(m, m) for m in matcher.split("|")) if matcher else ""
    events.setdefault(event, []).append({"matcher": regex, "hooks": [handler]})

def rows(path):
    for line in open(path):
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            yield line.split("\t", 2)

for event, matcher, hook in rows(tsv):
    path = os.path.join(repo, "hooks", hook)
    if not os.path.isfile(path):
        sys.exit(f"sync-agy-config: {hook} (in agy-hooks.tsv) is not in hooks/")
    add(event, matcher, [path])
# This machine's own hooks (a guard another repo installs): event, matcher, a shell command.
if os.path.isfile(local):
    for event, matcher, command in rows(local):
        add(event, matcher, ["/bin/zsh", "-c", command])
try:
    current = json.load(open(out))
    if not isinstance(current, dict):
        current = {}
except (OSError, ValueError):
    current = {}
if current.get("agents-shared") == events:
    print("0")
else:
    current["agents-shared"] = events
    tmp = out + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(current, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, out)
    print(sum(len(v) for v in events.values()))
PY
)"

say "agy config ($agy_dir), profile ${profile:-none}:"
say "  rules: ${#wanted} files, about $tokens of $budget tokens; $rules_changed changed"
say "  skills: ${#skill_links} linked, ${#skill_gen} from commands; $skills_changed changed"
(( ${#skipped_groups} )) && say "  skill groups not ported: ${(j:, :)skipped_groups}"
(( ${#taken} )) && say "  names taken by something else, left alone: ${(j:, :)taken}"
local_count=0
[[ -f "$local_hooks" ]] && local_count="$(grep -cvE '^(#|$)' "$local_hooks" || true)"
say "  hooks: $(grep -cvE '^(#|$)' "$script_dir/agy-hooks.tsv") from agy-hooks.tsv, $local_count from this machine's agy-hooks.local.tsv; ${hooks_out} rewritten"
exit 0
