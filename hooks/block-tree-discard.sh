#!/bin/bash
# PreToolUse hook: Block git commands that discard uncommitted work
#
# The single permitted case is reverting explicitly named, individually
# tracked files:  git checkout -- server/src/Foo.cs
#
# Everything wider is blocked: whole-tree and whole-directory discards,
# pathspec magic, globs, reset --hard, clean -f, stash (push, save, bare)
# and stash drop/clear, and a rebase, pull or merge that autostashes (with
# --autostash, or with rebase.autoStash or merge.autoStash set on a dirty tree).
# A stash lifts other sessions' uncommitted work out of a shared tree; a failed
# pop leaves it stranded.
#
# A branch switch carries every session sharing the tree onto the new branch,
# uncommitted edits included, so `git switch <branch>` and
# `git checkout <branch>` pass only from a clean tree (empty
# `git status --porcelain`), to an existing local branch, with no flags.
# Anything else (-f, --discard-changes, -m, -c, a dirty tree, a directory
# the hook cannot resolve) is blocked.
#
# To undo an edit, rewrite the file — git is not needed for that.
# There is deliberately no override: run these yourself in your own shell.

set -e

INPUT=$(cat)

COMMAND=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty')
CWD=$(printf '%s' "$INPUT" | jq -r '.cwd // empty')

if [ -z "$COMMAND" ]; then
    exit 0
fi

if [ -n "$CWD" ] && [ -d "$CWD" ]; then
    cd "$CWD"
fi

deny() {
    echo "BLOCKED: $1" >&2
    echo "This command discards uncommitted work and is not available to you." >&2
    echo "To undo an edit you made, rewrite the file instead." >&2
    echo "If a discard is genuinely required, ask the user to run it themselves." >&2
    exit 2
}

# Strip one layer of surrounding quotes from a token
unquote() {
    local s=$1
    s=${s#\"}; s=${s%\"}
    s=${s#\'}; s=${s%\'}
    printf '%s' "$s"
}

# A path is safe to revert only if it names exactly one tracked file.
# Rejects ".", "..", trailing-slash dirs, real dirs, pathspec magic (":/"),
# and glob characters. Uses ls-files so a tracked-but-deleted file still
# passes, while a directory expands to many entries and fails.
is_single_tracked_file() {
    local p=$1

    case "$p" in
        ""|"."|".."|"./"|"/"|:*|*"*"*|*"?"*|*"["*|*/)
            return 1
            ;;
    esac

    if [ -d "$p" ]; then
        return 1
    fi

    local count
    count=$(git ls-files --error-unmatch -- "$p" 2>/dev/null | wc -l | tr -d ' ')
    [ "$count" = "1" ]
}

# Set to 0 once a `cd` in the command goes somewhere the hook cannot follow;
# a switch after it is then judged against an unknown tree and blocked.
CWD_KNOWN=1

# A switch is safe when it can neither lose work nor move anyone else's: one
# argument naming an existing local branch, no flags, a clean tree. It is judged
# in the tree it runs in: the current directory, or a literal `git -C <dir>`
# (REL_DIR). Why it was refused is left in SWITCH_REASON for the message.
SWITCH_REASON=""
switch_is_safe() {
    local relocated=$1
    shift
    if [ "$CWD_KNOWN" != "1" ]; then
        SWITCH_REASON="a cd earlier in the command goes somewhere the hook cannot follow"; return 1
    fi
    local dir=.
    if [ "$relocated" = "1" ]; then
        if [ -z "$REL_DIR" ]; then
            SWITCH_REASON="git -C, --git-dir or --work-tree with a path the hook cannot resolve; cd into the repo and switch there"; return 1
        fi
        dir=$REL_DIR
    fi
    local arg
    for arg in "$@"; do
        case "$(unquote "$arg")" in
            -*) SWITCH_REASON="it takes no flags (got $(unquote "$arg"))"; return 1 ;;
        esac
    done
    if [ $# -ne 1 ]; then
        SWITCH_REASON="it takes exactly one argument, the branch (got: ${*:-none})"; return 1
    fi
    local target
    target=$(unquote "$1")
    case "$target" in
        "") SWITCH_REASON="no branch named"; return 1 ;;
        -*) SWITCH_REASON="it takes no flags (got $target)"; return 1 ;;
    esac
    if ! git -C "$dir" rev-parse --git-dir >/dev/null 2>&1; then
        SWITCH_REASON="$dir is not a git repository"; return 1
    fi
    if ! git -C "$dir" show-ref --verify --quiet "refs/heads/$target"; then
        SWITCH_REASON="$target is not a local branch there"; return 1
    fi
    local dirty
    dirty=$(git -C "$dir" status --porcelain 2>/dev/null | head -3 | sed 's/^...//' | paste -sd, -)
    if [ -n "$dirty" ]; then
        SWITCH_REASON="the tree has uncommitted changes, other sessions' possibly ($dirty)"; return 1
    fi
    return 0
}

# A switch refused: the reason is what the check found, and nothing is said about
# discarding work, since a switch refused here would have discarded nothing.
deny_switch() {
    echo "BLOCKED: git $1 refused: $SWITCH_REASON. To build or test another commit, use git worktree add --detach <dir> <commit>." >&2
    exit 2
}

check_segment() {
    local seg=$1
    local -a tok=()
    read -ra tok <<< "$seg"

    if [ ${#tok[@]} -eq 0 ]; then
        return 0
    fi

    # Follow `cd` so a later switch is checked in the directory it runs in.
    if [ "$(unquote "${tok[0]}")" = "cd" ]; then
        local dir
        dir=$(unquote "${tok[1]-}")
        case "$dir" in
            "~") dir=$HOME ;;
            "~/"*) dir="$HOME/${dir#\~/}" ;;
        esac
        if [ ${#tok[@]} -eq 2 ] && [ -n "$dir" ] && [[ "$dir" != *'$'* ]] && cd "$dir" 2>/dev/null; then
            :
        else
            CWD_KNOWN=0
        fi
        return 0
    fi

    # Skip leading environment assignments (FOO=1 git ...)
    local i=0
    while [ $i -lt ${#tok[@]} ]; do
        case "${tok[$i]}" in
            *=*) i=$((i + 1)) ;;
            *) break ;;
        esac
    done

    if [ $i -ge ${#tok[@]} ]; then
        return 0
    fi

    # Only git commands are of interest
    case "$(unquote "${tok[$i]}")" in
        git|*/git) ;;
        *) return 0 ;;
    esac
    i=$((i + 1))

    # Skip git-level options. A -C/--git-dir/--work-tree relocation means path
    # arguments cannot be resolved from here, so remember it and fail closed.
    # A literal -C path (no variable, substitution or glob) is resolved like a
    # cd, chained when repeated, so a switch there is judged in that tree.
    local relocated=0
    REL_DIR=""
    local rel_ok=1 rel_base=$PWD
    while [ $i -lt ${#tok[@]} ]; do
        case "${tok[$i]}" in
            -C)
                relocated=1
                local cdir
                cdir=$(unquote "${tok[$((i + 1))]-}")
                case "$cdir" in "~") cdir=$HOME ;; "~/"*) cdir="$HOME/${cdir#\~/}" ;; esac
                case "$cdir" in /*) ;; *) cdir="$rel_base/$cdir" ;; esac
                if [ "$rel_ok" = "1" ] && [ -n "${tok[$((i + 1))]-}" ] \
                   && [[ "$cdir" != *[\$\`\*\?\[]* ]] && [ -d "$cdir" ]; then
                    rel_base=$(cd "$cdir" && pwd)
                    REL_DIR=$rel_base
                else
                    rel_ok=0; REL_DIR=""
                fi
                i=$((i + 2))
                ;;
            --git-dir|--work-tree)
                relocated=1; rel_ok=0; REL_DIR=""
                i=$((i + 2))
                ;;
            --git-dir=*|--work-tree=*)
                relocated=1; rel_ok=0; REL_DIR=""
                i=$((i + 1))
                ;;
            -c)
                i=$((i + 2))
                ;;
            -*)
                i=$((i + 1))
                ;;
            *)
                break
                ;;
        esac
    done

    if [ $i -ge ${#tok[@]} ]; then
        return 0
    fi

    local sub
    sub=$(unquote "${tok[$i]}")
    i=$((i + 1))

    local -a rest=()
    if [ $i -lt ${#tok[@]} ]; then
        rest=("${tok[@]:$i}")
    fi

    local a
    case "$sub" in
        switch)
            switch_is_safe "$relocated" ${rest[@]+"${rest[@]}"} || deny_switch switch
            ;;
        reset)
            for a in ${rest[@]+"${rest[@]}"}; do
                case "$(unquote "$a")" in
                    --hard|--merge|--keep)
                        deny "git reset $(unquote "$a")"
                        ;;
                esac
            done
            ;;
        clean)
            for a in ${rest[@]+"${rest[@]}"}; do
                case "$(unquote "$a")" in
                    --force|-[a-eg-zA-Z]*f*|-f*)
                        deny "git clean with --force"
                        ;;
                esac
            done
            ;;
        rebase|pull|merge)
            # --autostash and the autoStash settings stash the tree's uncommitted changes into the
            # stash list every worktree of the clone shares, and leave the entry there when the
            # re-apply stops: the same harm as a bare stash.
            local no_autostash=0
            for a in ${rest[@]+"${rest[@]}"}; do
                case "$(unquote "$a")" in
                    --autostash)
                        deny "git $sub --autostash — it stashes the tree's uncommitted changes, other sessions' included, into the shared stash list and leaves the entry there when the re-apply stops. Commit first, or work in a worktree: git worktree add <scratch dir> HEAD"
                        ;;
                    --no-autostash)
                        no_autostash=1
                        ;;
                esac
            done
            if [ "$no_autostash" = "0" ] && [ "$relocated" = "0" ] && [ "$CWD_KNOWN" = "1" ] \
                && git rev-parse --git-dir >/dev/null 2>&1 && [ -n "$(git status --porcelain 2>/dev/null)" ]; then
                local key
                for key in rebase.autoStash merge.autoStash; do
                    case "$sub:$key" in
                        rebase:merge.autoStash|merge:rebase.autoStash) continue ;;
                    esac
                    if [ "$(git config --bool --get "$key" 2>/dev/null)" = "true" ]; then
                        deny "git $sub with $key set, on a tree with uncommitted changes — it stashes them into the shared stash list. Commit first, pass --no-autostash, or work in a worktree: git worktree add <scratch dir> HEAD"
                    fi
                done
            fi
            ;;
        stash)
            case "$(unquote "${rest[0]-}")" in
                drop|clear)
                    deny "git stash $(unquote "${rest[0]}") — stashed work is unrecoverable once dropped"
                    ;;
                ""|push|save|-*)
                    deny "git stash — it lifts every uncommitted change out of the tree, other sessions' included. For a clean baseline use a worktree: git worktree add <scratch dir> HEAD"
                    ;;
            esac
            ;;
        checkout|restore)
            if [ "$sub" = "checkout" ] && switch_is_safe "$relocated" ${rest[@]+"${rest[@]}"}; then
                return 0
            fi
            local dashdash=-1
            local idx=0
            for a in ${rest[@]+"${rest[@]}"}; do
                case "$(unquote "$a")" in
                    --)
                        dashdash=$idx
                        ;;
                    -f|--force)
                        deny "git $sub --force"
                        ;;
                esac
                idx=$((idx + 1))
            done

            if [ "$relocated" = "1" ]; then
                deny "git $sub with -C/--git-dir — paths cannot be verified"
            fi

            # checkout must name its paths after an explicit --, otherwise it
            # is a branch switch or an ambiguous pathspec.
            if [ "$sub" = "checkout" ] && [ "$dashdash" -lt 0 ]; then
                deny "git checkout without an explicit -- <file>: moving HEAD is allowed only to an existing local branch, with no flags, from a clean tree, since every session sharing this tree moves with it; to build or test another commit, use git worktree add --detach <dir> <commit>"
            fi

            # Collect candidate paths
            local -a paths=()
            idx=0
            for a in ${rest[@]+"${rest[@]}"}; do
                if [ "$dashdash" -ge 0 ]; then
                    if [ $idx -gt "$dashdash" ]; then
                        paths+=("$(unquote "$a")")
                    fi
                else
                    case "$(unquote "$a")" in
                        -*) ;;
                        *) paths+=("$(unquote "$a")") ;;
                    esac
                fi
                idx=$((idx + 1))
            done

            if [ ${#paths[@]} -eq 0 ]; then
                deny "git $sub with no explicit file paths"
            fi

            local p
            for p in "${paths[@]}"; do
                if ! is_single_tracked_file "$p"; then
                    deny "git $sub -- $p (not a single tracked file)"
                fi
            done
            ;;
    esac

    return 0
}

# Split the command on shell separators so `cd foo && git reset --hard` is
# inspected segment by segment rather than by leading prefix. Separators inside
# quotes are literal text, not separators — otherwise any command that merely
# mentions one of these git invocations gets blocked.
split_command() {
    awk '
    {
        n = length($0); quote = ""; seg = ""
        for (i = 1; i <= n; i++) {
            c = substr($0, i, 1)
            if (quote != "") {
                if (quote == "\"" && c == "\\") {
                    seg = seg c; i++; seg = seg substr($0, i, 1); continue
                }
                seg = seg c
                if (c == quote) quote = ""
                continue
            }
            if (c == "\"" || c == "'\''") { quote = c; seg = seg c; continue }
            if (c == "\\") { seg = seg c; i++; seg = seg substr($0, i, 1); continue }
            if (c == ";" || c == "|" || c == "&" || c == "(" || c == ")" || c == "`") {
                print seg; seg = ""; continue
            }
            seg = seg c
        }
        print seg
    }
    '
}

# Process substitution, not a pipe: a pipe would run the loop in a subshell and
# deny()'s exit 2 would not reach the hook's exit status.
while IFS= read -r segment; do
    check_segment "$segment"
done < <(printf '%s\n' "$COMMAND" | split_command)

exit 0
