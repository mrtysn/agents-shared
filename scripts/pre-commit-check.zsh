#!/bin/zsh
# DESC: agents-shared's pre-commit: refuse staged conflict markers, run check-skills.zsh when skills, rules or groups change, and run a staged hook's own test
#
# Installed by scripts/init-global.sh as this repo's own .git/hooks/pre-commit, which the
# githooks/pre-commit dispatcher runs. Skills are served live from the working tree, so a commit is
# the gate before other machines pull them:
#   - a staged text file holding both a `<<<<<<< ` and a `>>>>>>> ` line (an unresolved merge,
#     such as a sync conflict) is refused;
#   - a commit touching claude/, hooks/, scripts/check-skills.zsh or claude/skill-groups.json runs
#     scripts/check-skills.zsh, and its problems refuse the commit. Before that check it runs
#     scripts/prune-dangling-links.zsh, which drops links whose source was removed upstream.
#   - a commit touching a hook runs that hook's own test (hooks/tests/run-<hook>.sh), all staged
#     hooks' tests side by side, and a failing one refuses the commit.
# Bypass for one commit only when the user says so: git commit --no-verify.
set -uo pipefail

root=$(git rev-parse --show-toplevel) || exit 0
staged=(${(f)"$(git diff --cached --name-only --diff-filter=ACMR)"})
(( ${#staged} )) || exit 0

conflicted=()
for f in $staged; do
  if git show ":$f" 2>/dev/null | LC_ALL=C grep -qIE '^<<<<<<< ' &&
     git show ":$f" 2>/dev/null | LC_ALL=C grep -qIE '^>>>>>>> '; then
    conflicted+=$f
  fi
done
if (( ${#conflicted} )); then
  print -u2 "pre-commit: unresolved conflict markers in: ${(j:, :)conflicted}"
  print -u2 "  Resolve them (keep the <!-- LOCAL --> intent; claude/skills/update-external-skills/SKILL.md step 4), then commit."
  exit 1
fi

if (( ${staged[(I)claude/*]} || ${staged[(I)hooks/*]} || ${staged[(I)scripts/check-skills.zsh]} )); then
  # A link left behind by a command, skill, rule or hook removed upstream would fail the check below.
  zsh $root/scripts/prune-dangling-links.zsh $root ${CLAUDE_CONFIG_DIR:-$HOME/.claude}
  if ! out=$(zsh $root/scripts/check-skills.zsh 2>&1); then
    # Only the !! problem lines: warnings and the summary do not refuse a commit.
    print -r -- "$out" | grep -E '^!!' >&2
    print -u2 "pre-commit: scripts/check-skills.zsh found problems (above); fix them, or run scripts/init-global.sh if a skill or hook is not linked yet."
    exit 1
  fi
fi

# A staged hook runs its own test now, side by side with the others staged, so a broken hook is caught
# at the commit and not at the next full suite. hooks/X.* and hooks/tests/X-cases.tsv map to
# hooks/tests/run-X.sh; a staged runner runs itself; a staged file that many hooks lean on (hooks/lib/,
# hooks/tests/fixtures/, the transcript readers) runs every runner.
runners=()
every=0
for f in $staged; do
  case $f in
    hooks/lib/*|hooks/tests/fixtures/*|scripts/transcript_items.py|scripts/extract-session-text.py|scripts/claude_dirs.py) every=1 ;;
    hooks/tests/run-*.sh) runners+=$root/$f ;;
    hooks/tests/*-cases.tsv) runners+=$root/hooks/tests/run-${${f:t}%-cases.tsv}.sh ;;
    hooks/rule-triggers.tsv) runners+=($root/hooks/tests/run-show-rule-at-action.sh $root/hooks/tests/run-match-rule-triggers.sh) ;;
    hooks/*/*) ;;
    hooks/*) runners+=$root/hooks/tests/run-${${f:t}%.*}.sh ;;
  esac
done
(( every )) && runners=($root/hooks/tests/run-*.sh(N))
runners=(${(u)runners})
runners=(${^runners}(N))        # a hook with no runner of its own has nothing to run
if (( ${#runners} )); then
  logs=$(mktemp -d)
  trap 'rm -rf "$logs"' EXIT
  for runner in $runners; do
    # git sets GIT_DIR and GIT_INDEX_FILE for a hook; a runner that builds its own repos must not inherit them.
    ( unset ${(M)${(k)parameters}:#GIT_*}; cd $root && $runner > $logs/${runner:t}.log 2>&1; print $? > $logs/${runner:t}.rc ) &
  done
  wait
  broken=()
  for runner in $runners; do
    [[ $(<$logs/${runner:t}.rc) == 0 ]] || broken+=${runner:t}
  done
  if (( ${#broken} )); then
    for name in $broken; do
      print -u2 "pre-commit: hooks/tests/$name failed:"
      tail -n 15 $logs/$name.log >&2
    done
    print -u2 "pre-commit: fix the hook or its test, then commit."
    exit 1
  fi
fi
exit 0
