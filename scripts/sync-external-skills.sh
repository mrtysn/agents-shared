#!/usr/bin/env bash
#
# sync-external-skills.sh — Update third-party skills while preserving local edits.
#
# Model (borrowed from oh-my-zsh's `upgrade_oh_my_zsh_custom`, which git-pulls each
# custom plugin with --autostash so local tweaks survive an upstream update):
#
#   .upstream/       pristine mirror of the last-synced upstream files (the "base")
#   <working files>  what actually runs = base with our local edits applied on top
#   override.patch   auto-generated diff(base -> working); the human-readable record
#                    of every local deviation. Absent when a skill is verbatim.
#
# A sync does a 3-way merge (git merge-file) of upstream's base->HEAD change into the
# working files, so local edits are replayed on top instead of clobbered. A genuine
# conflict is left as markers in the working file and reported — never silently lost.
#
# One blobless shallow fetch per distinct upstream repo (`--depth=1 --filter=blob:none`):
# trees only, no file contents. Each vendored file's upstream blob SHA is compared with
# the SHA of its `.upstream/` copy locally, so only files that really changed are
# downloaded, and a repo shared by thirty skills costs one fetch, not thirty. A skill
# whose files are all identical is "up to date" even when the repo's HEAD moved, and
# its pin is left alone. source.json may carry `"ignore": ["glob", ...]` (skill-dir-relative)
# for upstream files deliberately not vendored; they are left out of the drift report and
# of the vendored list. A full run (no name) also lists SKILL.md files in the upstream repos
# that no source.json vendors, minus scripts/external-skills-ignore.txt ("<repo> <glob>"). Fetches are paced (SYNC_FETCH_DELAY seconds, default 2) and the
# first failed fetch stops all further contact with GitHub for that run. The same tree is compared with source.json's `files` list, so
# the skill follows upstream: files added there come in, files deleted there are dropped. Left out are
# globs in "ignore", test files (TEST_GLOBS below) and symlinks. A deleted file that was edited here, or a
# folder over MAX_FILES files or MAX_MB, stops that skill with a message instead ("max_files" and "max_mb" in
# source.json raise the limit for a skill whose size was looked at and accepted). "manual": "<why>" in
# source.json marks a skill the merge cannot carry (generated files): it is reported as behind, never
# written. A skill whose SKILL.md sits at the repo root keeps its own list, since its folder is the repo.
#
# A conflict leaves markers in the working file and the fetched upstream files in .sync-pending/;
# after resolving, --finish moves them into .upstream/ and bumps the pin, with no network.
#
# Which files: source.json's "files" array (skill-dir-relative) records what is vendored now. `.venv/`
# and other local-only artifacts are never listed, so they are never touched.
#
# Usage:
#   bash scripts/sync-external-skills.sh                     # sync all to upstream HEAD
#   bash scripts/sync-external-skills.sh <name>              # sync one skill, or every
#                                                            # skill in a group (<group>
#                                                            # or <group>:<name>)
#   bash scripts/sync-external-skills.sh --dry-run [<name>]  # preview: which skills are
#                                                            # behind upstream, and whether
#                                                            # the 3-way merge would be clean.
#                                                            # Writes nothing in the repo.
#                                                            # One blobless fetch per distinct
#                                                            # repo, plus blobs of changed files.
#   bash scripts/sync-external-skills.sh --finish [<name>]   # after resolving a conflict: advance the base
#                                                            # and the pin from .sync-pending/. No network.
#   bash scripts/sync-external-skills.sh --list-new-skills   # a full run, printing every new upstream
#                                                            # skill's path instead of per-repo counts
#   bash scripts/sync-external-skills.sh --check-links [<name>]
#                                                            # no network: report relative links in
#                                                            # vendored .md files whose target is
#                                                            # missing locally. Also run on every
#                                                            # skill a sync updates.
#   bash scripts/sync-external-skills.sh --establish-base [<name>]
#                                                            # (re)build .upstream +
#                                                            # override.patch from the
#                                                            # PINNED commit; do not pull
#                                                            # HEAD, change working files,
#                                                            # or bump source.json.
#
set -uo pipefail
unset LC_ALL; export LC_COLLATE=C   # sort and comm agree with the byte order of the stored lists

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENTS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILLS_DIR="$AGENTS_DIR/claude/skills"

MODE="sync"
LIST_NEW=0
MAX_FILES=500
MAX_MB=20
# upstream's own tests: nothing a skill runs, so they are not vendored unless already listed
TEST_GLOBS=('*.test.mjs' '*.test.js' '*.test.ts' '*.test.tsx' 'test_*.py' '*/test_*.py')
GIT_BASE="${SYNC_GIT_BASE:-https://github.com}"   # the tests point this at local repos
filter=""
for arg in "$@"; do
    case "$arg" in
        --establish-base) MODE="establish" ;;
        --dry-run) MODE="dry" ;;
        --finish) MODE="finish" ;;
        --adopt-listing) echo "--adopt-listing is gone: every sync follows upstream's file list now." >&2; exit 2 ;;
        --check-links) MODE="links" ;;
        --list-new-skills) LIST_NEW=1 ;;
        -*) echo "unknown option: $arg" >&2; exit 2 ;;
        *) filter="$arg" ;;
    esac
done
today=$(date +%Y-%m-%d)
updated=(); established=(); skipped=(); failed=(); conflicted=()
behind_clean=(); behind_conflict=(); listing=(); notes=(); manual=(); new_skills=(); dangling=()
IGNORE_FILE="$SCRIPT_DIR/external-skills-ignore.txt"
HEAD_CACHE=$(mktemp -d)
trap 'rm -rf "$HEAD_CACHE"' EXIT

# repo_head <repo> — blobless shallow fetch of upstream HEAD, once per distinct repo per
# run, into $HEAD_CACHE/<repo>.git. Prints HEAD's SHA, or nothing on failure.
repo_dir() { echo "$HEAD_CACHE/${1//\//__}.git"; }
repo_head() {
    local rd; rd=$(repo_dir "$1")
    if [[ ! -f "$rd.sha" ]]; then
        # First refusal ends it: after one failed fetch, no further repo is contacted this run.
        if [[ -f "$HEAD_CACHE/abort" ]]; then : > "$rd.sha"; cat "$rd.sha"; return; fi
        sleep "${SYNC_FETCH_DELAY:-2}"
        git init -q --bare "$rd" \
            && git -C "$rd" remote add origin "$GIT_BASE/$1.git" \
            && git -C "$rd" fetch -q --depth=1 --filter=blob:none --no-tags origin HEAD 2>/dev/null \
            && git -C "$rd" rev-parse FETCH_HEAD > "$rd.sha" \
            || { : > "$rd.sha"; touch "$HEAD_CACHE/abort"; }
    fi
    cat "$rd.sha"
}

raw_url() { echo "https://raw.githubusercontent.com/$1/$2/$3"; }

# fetch <repo> <sha> <upstream_path> <dest> — write upstream file to dest, mkdir -p.
fetch() {
    local dest="$4"
    mkdir -p "$(dirname "$dest")"
    curl -fsSL "$(raw_url "$1" "$2" "$3")" -o "$dest"
}

# regen_patch <skill_dir> <file...> — rewrite override.patch as diff(base -> working).
regen_patch() {
    local skill_dir="$1"; shift
    local base_dir="$skill_dir/.upstream"
    local tmp="$skill_dir/.override.tmp"
    : > "$tmp"
    local f
    for f in "$@"; do
        if [ -f "$base_dir/$f" ] && [ -f "$skill_dir/$f" ] \
           && ! diff -q "$base_dir/$f" "$skill_dir/$f" >/dev/null 2>&1; then
            diff -u -L "a/$f" -L "b/$f" "$base_dir/$f" "$skill_dir/$f" >> "$tmp"
        fi
    done
    if [ -s "$tmp" ]; then
        mv "$tmp" "$skill_dir/override.patch"
    else
        rm -f "$tmp" "$skill_dir/override.patch"
    fi
}

# link_targets <md> <skill_dir> — absolute-ish paths of the relative links in one .md file
# (markdown links, and {baseDir}/… references). Code-like targets and any target with a scheme (http:, mailto:, node:) are dropped.
link_targets() {
    local md="$1" d="$2"
    { grep -o -E '\]\([^)[:space:]]+\)' "$md" 2>/dev/null | sed -E 's/^\]\(//; s/\)$//' \
        | grep -v -E '^([A-Za-z][A-Za-z0-9+.-]*:|#|/)' | sed -E 's/[#?].*$//' | grep -E '\.[A-Za-z0-9]+$' \
        | while IFS= read -r t; do echo "$(dirname "$md")/$t"; done
      grep -o -E '\{baseDir\}/[^[:space:]`)"'"'"']+' "$md" 2>/dev/null | sed -E 's#^\{baseDir\}/##' \
        | while IFS= read -r t; do echo "$d/$t"; done
    } | grep -v -E '[][*<>$(){}]'
}

# check_links <skill_dir> — print "<md> -> <target>" for each relative link in SKILL.md, and in
# the vendored .md files SKILL.md links to, whose target does not exist locally. README/AGENTS
# docs and anything further down the chain are not what the skill loads, so they are not read.
# Local files only; no network.
check_links() {
    local d="$1" md t
    [[ -f "$d/SKILL.md" ]] || return 0
    local scan=("$d/SKILL.md")
    while IFS= read -r t; do
        [[ "$t" == *.md && -f "$t" && "$t" != "$d/SKILL.md" ]] && scan+=("$t")
    done < <(link_targets "$d/SKILL.md" "$d" | sort -u)
    for md in "${scan[@]}"; do
        link_targets "$md" "$d" | sort -u | while IFS= read -r t; do
            [[ -e "$t" ]] || echo "${md#$d/} -> ${t#$d/}"
        done
    done
}

# prefetch <repo dir> <sha...> — download blobs in one request. Without it every blob read is its own request.
prefetch() {
    local rd="$1"; shift
    printf '%s\n' "$@" | sort -u | git -C "$rd" -c fetch.negotiationAlgorithm=noop fetch -q --no-tags \
        --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin origin 2>/dev/null
}

# merge_file <work> <base> <new> <old sha> <new sha> — see merge-skill-file.py for the exit codes.
merge_file() {
    python3 "$SCRIPT_DIR/merge-skill-file.py" "$1" "$2" "$3" \
        --label-old "base@${4:0:7}" --label-new "upstream@${5:0:7}"
}

# finish_skill <skill_dir> <commit> <new files dir> <file...> — advance base, patch and pin.
finish_skill() {
    local d="$1" commit="$2" from="$3"; shift 3
    (cd "$from" && find . -type f ! -name .commit) | while IFS= read -r f; do
        f="${f#./}"; mkdir -p "$(dirname "$d/.upstream/$f")"; cp -p "$from/$f" "$d/.upstream/$f"
    done
    regen_patch "$d" "$@"
    local src; src=$(jq --arg c "$commit" --arg d "$today" '.commit=$c | .updated=$d' "$d/source.json") \
        && printf '%s\n' "$src" > "$d/source.json"
    while IFS= read -r l; do dangling+=("$skill_name: $l"); done < <(check_links "$d")
}

# scan_new_skills — SKILL.md files in the upstream repos we fetched that no source.json
# vendors and the ignore file does not mention. Full runs only.
scan_new_skills() {
    [[ -z "$filter" && ( "$MODE" == "sync" || "$MODE" == "dry" ) && -f "$HEAD_CACHE/seen.lst" ]] || return 0
    local vend="$HEAD_CACHE/vend.lst" repo rd sha p ir ip ignored
    jq -r '.repo + " " + .path' "$SKILLS_DIR"/*/source.json "$SKILLS_DIR"/*/skills/*/source.json \
        "$SKILLS_DIR"/*/off/*/source.json 2>/dev/null | sort -u > "$vend"
    while IFS= read -r repo; do
        rd=$(repo_dir "$repo"); sha=$(cat "$rd.sha" 2>/dev/null); [[ -n "$sha" ]] || continue
        while IFS= read -r p; do
            grep -Fxq "$repo $p" "$vend" && continue
            ignored=0
            if [[ -f "$IGNORE_FILE" ]]; then
                while read -r ir ip; do
                    [[ -n "$ir" && "$ir" == "$repo" && "$p" == $ip ]] && ignored=1
                done < <(grep -v '^#' "$IGNORE_FILE")
            fi
            [[ $ignored -eq 0 ]] && new_skills+=("$repo $p")
        done < <(git -C "$rd" ls-tree -r --name-only "$sha" | grep -E '(^|/)SKILL\.md$')
    done < <(sort -u "$HEAD_CACHE/seen.lst")
    return 0
}

# Skills live either flat (claude/skills/<name>/) or inside a group plugin
# (claude/skills/<group>/skills/<name>/, or <group>/off/<name>/ when switched off). A filter matches a skill's own name or
# its group's name, so one argument can sync a whole group.
for source_file in "$SKILLS_DIR"/*/source.json "$SKILLS_DIR"/*/skills/*/source.json "$SKILLS_DIR"/*/off/*/source.json; do
    [[ -f "$source_file" ]] || continue
    skill_dir="$(dirname "$source_file")"
    skill_name="$(basename "$skill_dir")"
    group_name=""
    if [[ "$(dirname "$skill_dir")" != "$SKILLS_DIR" ]] && [[ "$(basename "$(dirname "$skill_dir")")" == "skills" || "$(basename "$(dirname "$skill_dir")")" == "off" ]]; then
        group_name="$(basename "$(dirname "$(dirname "$skill_dir")")")"
        skill_name="$group_name:$skill_name"
    fi
    [[ -z "$filter" || "$skill_name" == "$filter" || "${skill_name#*:}" == "$filter" || "$group_name" == "$filter" ]] || continue

    repo=$(jq -r '.repo' "$source_file")
    path=$(jq -r '.path' "$source_file")
    old_commit=$(jq -r '.commit' "$source_file")
    upstream_dir=$(dirname "$path")
    files=()
    while IFS= read -r f; do files+=("$f"); done < <(jq -r '(.files // ["SKILL.md"])[]' "$source_file")
    base_dir="$skill_dir/.upstream"

    # ── Link check: local only, no network ───────────────────────────────────
    if [[ "$MODE" == "links" ]]; then
        while IFS= read -r l; do dangling+=("$skill_name: $l"); done < <(check_links "$skill_dir")
        continue
    fi

    # ── Establish-base mode: rebuild base + patch from the pinned commit ──────
    if [[ "$MODE" == "establish" ]]; then
        echo "Establishing base for $skill_name @ ${old_commit:0:7}..."
        ok=1
        for f in "${files[@]}"; do
            if ! fetch "$repo" "$old_commit" "$upstream_dir/$f" "$base_dir/$f"; then
                failed+=("$skill_name — fetch failed: $f @ ${old_commit:0:7}")
                ok=0; break
            fi
        done
        [[ $ok -eq 1 ]] || continue
        regen_patch "$skill_dir" "${files[@]}"
        if [[ -f "$skill_dir/override.patch" ]]; then
            echo "  local override captured"
        else
            echo "  verbatim (no override)"
        fi
        established+=("$skill_name")
        continue
    fi

    # ── Finish: a resolved conflict becomes the new base. No network ─────────
    pending="$skill_dir/.sync-pending"
    if [[ "$MODE" == "finish" ]]; then
        [[ -d "$pending" ]] || continue
        left=""
        for f in "${files[@]}"; do
            grep -qE '^<<<<<<< ' "$skill_dir/$f" 2>/dev/null && grep -qE '^>>>>>>> ' "$skill_dir/$f" && left+=" $f"
        done
        [[ -z "$left" ]] || { failed+=("$skill_name — conflict markers remain in:$left"); continue; }
        finish_skill "$skill_dir" "$(cat "$pending/.commit")" "$pending" "${files[@]}"
        rm -rf "$pending"
        updated+=("$skill_name")
        continue
    fi

    # ── Sync / dry-run: compare blob SHAs locally, fetch only what changed ────
    [[ "$MODE" == "dry" ]] || echo "Syncing $skill_name from $repo..."
    [[ ! -d "$pending" ]] || { failed+=("$skill_name — an earlier conflict is unfinished; resolve it, then --finish $skill_name"); continue; }
    [[ -d "$base_dir" ]] || { failed+=("$skill_name — no .upstream base; run --establish-base $skill_name"); continue; }
    new_commit=$(repo_head "$repo")
    if [[ -z "$new_commit" ]]; then
        failed+=("$skill_name — fetch failed for $repo")
        continue
    fi
    rd=$(repo_dir "$repo")
    echo "$repo" >> "$HEAD_CACHE/seen.lst"
    printf '%s\n' "${files[@]}" | sort > "$HEAD_CACHE/ours.lst"

    # Upstream's files as "<mode> <blob sha> <skill-relative path>", then the list to vendor.
    if [[ "$upstream_dir" == "." ]]; then
        git -C "$rd" ls-tree -r "$new_commit" | sed -E 's/^([0-9]+) [a-z]+ ([0-9a-f]+)	/\1 \2 /' > "$HEAD_CACHE/up.tree"
        cut -d' ' -f3- "$HEAD_CACHE/up.tree" | sort > "$HEAD_CACHE/up.all"
        comm -12 "$HEAD_CACHE/ours.lst" "$HEAD_CACHE/up.all" > "$HEAD_CACHE/up.lst"
    else
        git -C "$rd" ls-tree -r "$new_commit:$upstream_dir" 2>/dev/null \
            | sed -E 's/^([0-9]+) [a-z]+ ([0-9a-f]+)	/\1 \2 /' > "$HEAD_CACHE/up.tree"
        ignore=("${TEST_GLOBS[@]}")
        while IFS= read -r f; do [[ -n "$f" ]] && ignore+=("$f"); done < <(jq -r '(.ignore // [])[]' "$source_file")
        while read -r mode _ f; do
            if ! grep -Fxq -- "$f" "$HEAD_CACHE/ours.lst"; then
                [[ "$mode" == 100* ]] || continue
                for pat in "${ignore[@]}"; do [[ "$f" == $pat ]] && continue 2; done
            fi
            printf '%s\n' "$f"
        done < "$HEAD_CACHE/up.tree" | sort > "$HEAD_CACHE/up.lst"
    fi
    if ! grep -Fxq SKILL.md "$HEAD_CACHE/up.lst"; then
        failed+=("$skill_name — gone upstream: no $path in $repo @ ${new_commit:0:7} (removed, renamed or merged into another skill)")
        continue
    fi
    added=(); removed=()
    while IFS= read -r f; do [[ -n "$f" ]] && added+=("$f"); done < <(comm -13 "$HEAD_CACHE/ours.lst" "$HEAD_CACHE/up.lst")
    while IFS= read -r f; do [[ -n "$f" ]] && removed+=("$f"); done < <(comm -23 "$HEAD_CACHE/ours.lst" "$HEAD_CACHE/up.lst")
    files=(); while IFS= read -r f; do files+=("$f"); done < "$HEAD_CACHE/up.lst"

    # Which files differ from the base? SHAs only; no blob is downloaded here.
    changed=(); new_shas=(); new_modes=()
    while read -r mode sha f; do
        grep -Fxq -- "$f" "$HEAD_CACHE/up.lst" || continue
        if [[ ! -f "$base_dir/$f" ]] || [[ "$(git hash-object --no-filters "$base_dir/$f")" != "$sha" ]]; then
            changed+=("$f"); new_shas+=("$sha"); new_modes+=("$mode")
        fi
    done < "$HEAD_CACHE/up.tree"

    if [[ ${#changed[@]} -eq 0 && ${#removed[@]} -eq 0 ]]; then
        [[ "$MODE" == "dry" ]] || { echo "  Already up to date (files identical to ${old_commit:0:7})"; regen_patch "$skill_dir" "${files[@]}"; }
        skipped+=("$skill_name")
        continue
    fi

    why=$(jq -r '.manual // empty' "$source_file")
    if [[ -n "$why" ]]; then
        manual+=("$skill_name — ${#changed[@]} changed or added, ${#removed[@]} removed since ${old_commit:0:7}: $why")
        continue
    fi

    blocked=""
    for f in ${removed[@]+"${removed[@]}"}; do
        [[ ! -f "$skill_dir/$f" ]] || cmp -s "$skill_dir/$f" "$base_dir/$f" || blocked+=" $f"
    done
    [[ -z "$blocked" ]] || { failed+=("$skill_name — removed upstream but edited here:$blocked; move the edit elsewhere, delete the file and its .upstream copy, take it out of source.json's files, and sync again"); continue; }
    max_files=$(jq -r --argjson d "$MAX_FILES" '.max_files // $d' "$source_file")
    max_mb=$(jq -r --argjson d "$MAX_MB" '.max_mb // $d' "$source_file")
    if [[ "$upstream_dir" != "." && ${#files[@]} -gt $max_files ]]; then
        failed+=("$skill_name — ${#files[@]} files upstream, over $max_files; add \"ignore\" globs to source.json, or raise \"max_files\" there")
        continue
    fi

    # Download only the changed blobs, in one request.
    tmp_new=$(mktemp -d); ok=1
    if [[ ${#changed[@]} -gt 0 ]]; then
        prefetch "$rd" "${new_shas[@]}"
        for i in "${!changed[@]}"; do
            f="${changed[$i]}"
            mkdir -p "$(dirname "$tmp_new/$f")"
            git -C "$rd" cat-file blob "${new_shas[$i]}" > "$tmp_new/$f" 2>/dev/null || { ok=0; break; }
            [[ "${new_modes[$i]}" != 100755 ]] || chmod +x "$tmp_new/$f"
        done
    fi
    if [[ $ok -eq 0 ]]; then
        failed+=("$skill_name — blob download failed @ ${new_commit:0:7}")
        rm -rf "$tmp_new"; continue
    fi
    if [[ "$upstream_dir" != "." && ${#added[@]} -gt 0 ]]; then
        kb=$(du -sk "$tmp_new" | cut -f1)
        if [[ $kb -gt $((max_mb * 1024)) ]]; then
            failed+=("$skill_name — $((kb / 1024)) MB of changed files, over $max_mb; add \"ignore\" globs to source.json, or raise \"max_mb\" there")
            rm -rf "$tmp_new"; continue
        fi
    fi

    # 3-way merge upstream's base->new change into each changed working file.
    # Dry-run merges a temp copy of the working file, never the real one.
    conflict_files=(); merge_error=""
    trial="$HEAD_CACHE/trial"; rm -rf "$trial"
    for f in ${changed[@]+"${changed[@]}"}; do
        work="$skill_dir/$f"
        if [[ ! -f "$work" ]]; then
            [[ "$MODE" == "dry" ]] || { mkdir -p "$(dirname "$work")"; cp -p "$tmp_new/$f" "$work"; }
            continue
        fi
        if [[ ! -f "$base_dir/$f" ]]; then   # new upstream, but a file of ours is already there: ours stays
            cmp -s "$work" "$tmp_new/$f" || notes+=("$skill_name: kept our own $f; upstream now ships one too (difference in override.patch)")
            continue
        fi
        if [[ "$MODE" == "dry" ]]; then mkdir -p "$(dirname "$trial/$f")"; cp "$work" "$trial/$f"; work="$trial/$f"; fi
        rc=0; merge_file "$work" "$base_dir/$f" "$tmp_new/$f" "$old_commit" "$new_commit" || rc=$?
        case $rc in
            0) [[ ! -x "$tmp_new/$f" ]] || chmod +x "$work" ;;
            1) conflict_files+=("$f") ;;
            3) conflict_files+=("$f(binary, ours kept)") ;;
            *) merge_error="$f" ;;
        esac
    done
    [[ ${#added[@]} -eq 0 && ${#removed[@]} -eq 0 ]] \
        || listing+=("$skill_name: +${#added[@]} -${#removed[@]} $(printf ' +%s' ${added[@]+"${added[@]:0:8}"})$( [[ ${#added[@]} -le 8 ]] || echo ' …')$( [[ ${#removed[@]} -eq 0 ]] || printf ' -%s' "${removed[@]}")")

    if [[ "$MODE" == "dry" ]]; then
        if [[ ${#conflict_files[@]} -gt 0 ]]; then
            echo "  BEHIND  $skill_name (${#changed[@]} changed)  CONFLICT: ${conflict_files[*]}"
            behind_conflict+=("$skill_name (${conflict_files[*]})")
        else
            echo "  BEHIND  $skill_name (${#changed[@]} changed)  merges clean"
            behind_clean+=("$skill_name")
        fi
        rm -rf "$tmp_new"; continue
    fi

    for f in ${removed[@]+"${removed[@]}"}; do rm -f "$skill_dir/$f" "$base_dir/$f"; done
    new_src=$(jq --argjson l "$(jq -R . < "$HEAD_CACHE/up.lst" | jq -s .)" '.files=$l' "$source_file") \
        && printf '%s\n' "$new_src" > "$source_file"

    if [[ ${#conflict_files[@]} -gt 0 || -n "$merge_error" ]]; then
        echo "  CONFLICT in: ${conflict_files[*]:-}${merge_error:+ (merge failed on $merge_error)}"
        echo "$new_commit" > "$tmp_new/.commit"
        mv "$tmp_new" "$pending"
        conflicted+=("$skill_name (${conflict_files[*]:-}${merge_error:+merge failed on $merge_error})")
        continue
    fi

    finish_skill "$skill_dir" "$new_commit" "$tmp_new" "${files[@]}"
    echo "  Updated: ${old_commit:0:7} → ${new_commit:0:7} (${#changed[@]} file(s))"
    [[ -f "$skill_dir/override.patch" ]] && echo "  (local override preserved)"
    updated+=("$skill_name")
    rm -rf "$tmp_new"
done

print_findings() {
    if [[ ${#new_skills[@]} -gt 0 ]]; then
        echo ""; echo "New upstream skills (SKILL.md in a repo we fetch, not vendored, not in external-skills-ignore.txt):"
        if [[ $LIST_NEW -eq 0 ]]; then
            printf '%s\n' "${new_skills[@]}" | awk '{c[$1]++; if (c[$1] <= 3) ex[$1] = ex[$1] " " $2}
                END {for (r in c) printf "  - %s: %d unvendored (e.g.%s)\n", r, c[r], ex[r]}' | sort
        else
            local n; for n in "${new_skills[@]}"; do echo "  - $n"; done
        fi
        echo "    Decide each with the Upstream skills button in Skill Tree; a decided skill is vendored or listed in scripts/external-skills-ignore.txt and drops out."
    fi
    if [[ ${#dangling[@]} -gt 0 ]]; then
        echo ""; echo "Dangling links (relative link in a vendored .md whose target is missing):"
        local d; for d in "${dangling[@]}"; do echo "  - $d"; done
    fi
}

# print_list <title> <item...>
print_list() {
    local title="$1"; shift
    [[ $# -gt 0 ]] || return 0
    echo ""; echo "$title"; printf '  - %s\n' "$@"
}

if [[ "$MODE" == "links" ]]; then
    echo "=== Link check (no network) ==="
    echo "  Dangling: ${#dangling[@]}"
    print_findings
    [[ ${#dangling[@]} -eq 0 ]]; exit $?
fi

# ── Summary ──────────────────────────────────────────────────────────────
echo ""
if [[ "$MODE" == "dry" ]]; then
    echo "=== Sync Summary (dry run, nothing written) ==="
    echo "  Up to date:        ${#skipped[@]}"
    echo "  Behind, clean:     ${#behind_clean[@]}"
    echo "  Behind, conflict:  ${#behind_conflict[@]}"
else
    echo "=== Sync Summary ==="
    [[ "$MODE" == "establish" ]] && echo "  Base established: ${#established[@]}"
    echo "  Updated:    ${#updated[@]}"
    echo "  Up to date: ${#skipped[@]}"
    echo "  Conflicts:  ${#conflicted[@]}"
fi
echo "  By hand:    ${#manual[@]}"
echo "  Failed:     ${#failed[@]}"
print_list "Conflicts (resolve the markers, then --finish <name>):" ${conflicted[@]+"${conflicted[@]}"}
print_list "Failures:" ${failed[@]+"${failed[@]}"}
print_list "Behind, updated by hand:" ${manual[@]+"${manual[@]}"}
print_list "File list changes taken from upstream:" ${listing[@]+"${listing[@]}"}
print_list "Notes:" ${notes[@]+"${notes[@]}"}
scan_new_skills
print_findings
[[ "$MODE" != "finish" || ${#failed[@]} -eq 0 ]]
