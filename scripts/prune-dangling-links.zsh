#!/bin/zsh
# DESC: Drop links in the Claude config folder whose source this checkout no longer has; report ones whose source is tracked but missing
#
# usage: prune-dangling-links.zsh <checkout> <config-folder>
#
# Run by pre-commit-check.zsh so that a command, skill, rule or hook removed upstream and pulled
# here cannot leave its link behind to refuse every later commit. scripts/init-global.sh does the
# same prune and also relinks; this one never creates a link.
#   - a dangling link whose source is not in the index is removed (the source was deleted upstream,
#     or this commit deletes it);
#   - a dangling link whose source IS in the index is kept and reported: the file went missing from
#     the working tree, which is in-flight work (a moved checkout, a half-finished rename);
#   - during a rebase, merge, cherry-pick, revert or bisect, the tree is transient and nothing is touched.
# A link into another repo is never looked at. If the source comes back later (the next pull, a
# switch back to a branch that has it), run scripts/init-global.sh: this script never relinks.
set -uo pipefail

root=${1:?usage: prune-dangling-links.zsh <checkout> <config-folder>}
cfg=${2:?usage: prune-dangling-links.zsh <checkout> <config-folder>}

gitdir=$(git -C $root rev-parse --absolute-git-dir 2>/dev/null) || exit 0
for marker in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD BISECT_LOG; do
  [[ -e $gitdir/$marker ]] && exit 0
done

local k l target rel
for k in skills rules commands hooks; do
  for l in $cfg/$k/*(N@); do
    target=$(readlink $l)
    [[ $target == $root/* ]] || continue
    [[ -e $l ]] && continue
    rel=${target#$root/}
    # The index, not HEAD: in a pre-commit hook it is the tree being committed, so a source this very
    # commit removes counts as gone.
    # ls-files, not cat-file: a skill or mod source is a folder, which cat-file :<dir> rejects.
    if git -C $root ls-files --error-unmatch -- $rel >/dev/null 2>&1; then
      print -u2 "kept: $l -> $rel is tracked but missing from the working tree; restore it, or run scripts/init-global.sh"
    else
      rm -- $l
      print -u2 "pruned: $l (its source $rel is not in this checkout; run scripts/init-global.sh if it returns)"
    fi
  done
done
exit 0
