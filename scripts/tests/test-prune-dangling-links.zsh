#!/bin/zsh
# DESC: Test prune-dangling-links.zsh: drops a link whose source left HEAD, keeps one whose source is only missing from the working tree, skips transient git states
set -uo pipefail

repo=${0:A:h:h:h}
work=$(mktemp -d) || exit 1
trap 'rm -rf -- "$work"' EXIT
co=$work/checkout cfg=$work/cfg
mkdir -p $co/claude/commands $co/claude/skills/folder-skill $cfg/commands $cfg/skills
git -C $co init -q
git -C $co config user.email t@example.invalid; git -C $co config user.name t
for n in live gone inflight staged; do print x > $co/claude/commands/$n.md; done
print x > $co/claude/skills/folder-skill/SKILL.md
git -C $co add . && git -C $co commit -qm base
git -C $co rm -q claude/commands/gone.md && git -C $co commit -qm "remove gone"
rm -- $co/claude/commands/inflight.md                      # missing from the working tree only
git -C $co rm -q claude/commands/staged.md                  # removed in the index, not yet committed
rm -r -- $co/claude/skills/folder-skill                    # a tracked source folder missing from the working tree only
ln -s $co/claude/skills/folder-skill $cfg/skills/folder-skill
for n in live gone inflight staged; do ln -s $co/claude/commands/$n.md $cfg/commands/$n.md; done
ln -s $work/elsewhere.md $cfg/commands/foreign.md          # a dangling link into no checkout of ours

pass=0 fail=0
check() { local label=$1; shift; if "$@"; then pass=$((pass+1)); else fail=$((fail+1)); print -r -- "FAIL $label"; fi }

mkdir -p $co/.git/rebase-merge
zsh $repo/scripts/prune-dangling-links.zsh $co $cfg > $work/out 2>&1
check "rebase in progress: nothing pruned" test -L $cfg/commands/gone.md
rmdir $co/.git/rebase-merge

zsh $repo/scripts/prune-dangling-links.zsh $co $cfg > $work/out 2>&1
check "exit 0" test $? -eq 0
check "source removed from HEAD: link pruned" test ! -L $cfg/commands/gone.md
check "pruned link is reported" grep -q "pruned: .*gone.md" $work/out
check "source removed in the index only (this commit): link pruned" test ! -L $cfg/commands/staged.md
check "live link kept" test -L $cfg/commands/live.md -a -e $cfg/commands/live.md
check "source tracked in HEAD but missing: link kept" test -L $cfg/commands/inflight.md
check "source tracked in HEAD but missing: reported" grep -q "kept: .*inflight.md" $work/out
check "tracked source folder missing from the working tree: link kept" test -L $cfg/skills/folder-skill
check "link into another place untouched" test -L $cfg/commands/foreign.md

print "pass=$pass fail=$fail"
(( fail == 0 ))
