---
description: Bring the owner's repos under the dev root (tagged my or fork by local-repos-list; third-party clones are left alone) up to date with their remotes. Runs `repo-survey --pull`, which fast-forwards each repo that can move with no conflict, then settles the repos it held back (diverged, uncommitted files in the way, a rebase in progress), asks which installed tools to rebuild and which apps to relaunch, and brings the live Claude settings and hooks in line with the files they are built from. Use when the user says "sync with git", "pull everything", "sync my repos", "update all repos", or invokes /sync-repos.
argument-hint: "[root folder, default $DEV_ROOT]"
allowed-tools: Bash, Read, AskUserQuestion
---

# Sync repos

The script does the safe part on its own; this session does the rest and asks only what is the
user's to decide.

## 1. Pull what moves safely

`repo-survey` is a link into its own repo, so a pull can bring a newer one than the copy on disk
(Nov 2026: this skill shipped a step before the `--pull` it calls reached the checkout, and the old
tool read `--pull` as a folder). Fast-forward that repo first.

Only the owner's repos are pulled: those `local-repos-list` (dev-repos-skills, the engine of
local-repo-skill-tool-job.app) tags `my` or `fork`. A third-party clone is never fetched or
moved: a pull there changes code that a local environment was built for (Nov 2026: a sync moved
ComfyUI 677 commits past the packages in its `.venv`, and it was rolled back), and the owner
updates those by hand. The tags come from each folder's `origin`, plus any the owner set in the app.

`$DEV_ROOT` is exported by `~/.config/agents-shared/env.zsh`, which a session's shell may not have
sourced: the block below sources it first. Only when that file is missing too, and no argument is
given, ask which folder holds the repos.
`repo-survey` takes one root per run: for several folders, repeat the block's last two commands
for each. Its exit 1 means a repo is still behind, diverged or dirty, not that the run failed.

```bash
git -C "$(dirname "$(dirname "$(readlink -f "$(command -v repo-survey)")")")" pull --ff-only -q
[ -n "$ARGUMENTS$DEV_ROOT" ] || source "$HOME/.config/agents-shared/env.zsh" 2>/dev/null
root="${ARGUMENTS:-$DEV_ROOT}"
[ -n "$root" ] || { echo "sync-repos: no folder given and DEV_ROOT is unset: ask which" >&2; exit 2; }
owned="$(mktemp)"
snapshot="$(local-repos-list api snapshot --root "$root")" &&
  jq -r '.folders[] | select(.tags | any(. == "my" or . == "fork")) | .path' <<< "$snapshot" > "$owned" &&
  [ -s "$owned" ] &&
  repo-survey --pull --pull-only "$owned" --json "$root"
```

A refused fast-forward of `repo-survey`'s repo (diverged, a conflict) is settled per step 2 before
the survey runs. If `repo-survey` answers `unknown option`, the tool is older than this skill:
report it and stop. If `local-repos-list` is missing or its snapshot fails, stop and say so;
never fall back to pulling every folder. An empty owned list, with the note "no overrides file
at …/local-repos-list/overrides.toml", means this machine has no record of the owner's accounts,
so every repo reads as third-party: create that file with `own_accounts` set to the GitHub
account the commit rule names (format: `overrides.example.toml` in dev-repos-skills), say so in
the report, and run the snapshot again.

Rows whose `action` is `skipped` are folders with neither tag: third-party clones, and repos with
no remote (which have nothing to pull). List them in the report by name only, with no state and
no next step.

One JSON object per repo:
`name`, `path`, `branch`, `upstream`, `ahead`, `behind`, `state` (`clean`, `dirty`, `staged`,
`untracked`, `NO REMOTE`, an operation marker), `action` (`pulled`, `held`, `none`, `skipped`), `reason`
for a held repo, `pulled.from`/`pulled.to` for a moved one. The script fast-forwards only a repo
that is only behind, on a branch, with no operation in progress, whose incoming commits touch none
of its uncommitted or untracked files. It never merges, rebases, stashes or resets.

For each pulled repo, read what came in: `git -C <path> log --oneline <from>..<to>`. When this
skill's own `SKILL.md` came in with agents-shared, Read it again and follow the new text from here
on: the text in context was loaded before the pull.

## 2. Settle the held repos

Read the repo's `CLAUDE.md` before running anything in it. Never stash, reset, check out over,
or discard anything: uncommitted files may be another session's live work, and the hooks refuse
those commands anyway.

| Reason | What to do |
|---|---|
| diverged, tree clean | The local commits are unpushed work. In a repo the commit rule calls the user's own, `git pull --rebase`; on a conflict, `git rebase --abort` and report the files. Run the repo's tests if its `CLAUDE.md` gates commits on them, then push. Elsewhere, report and leave it. |
| diverged, tree dirty | Replay in a worktree: `git worktree add --detach <scratch> <upstream>`, cherry-pick the local commits, test, push from there; then fast-forward the checkout with `git read-tree -m -u <old> <new>` and `git update-ref refs/heads/<branch> <new> <old>`, which refuse rather than overwrite a local edit. Remove the worktree. |
| uncommitted files the incoming commits change | Report the files and who holds them if a live session's cwd is that repo. Never move the repo; ask whether to leave it. |
| a git operation is in progress | Another session is probably mid-rebase or mid-merge. Report it; never abort or continue it. |
| fetch failed | Report the repo and the remote; check the network or the remote's name once, do not retry in a loop. |
| no upstream branch, detached HEAD | Report only. |

A repo the session settled is pulled again with `repo-survey --pull --json` on its parent folder,
so the record matches the tree.

## 3. Rebuilds and relaunches

```bash
project-lifecycle fleet --json --root "${ARGUMENTS:-${DEV_ROOT:-$root}}"
```

Keep the rows whose `manifest` sits in a pulled or settled repo and whose `up_to_date` is
`false`: their installed copy is behind the source now on disk. A row of a repo that did not
move is not this run's business.

Ask with AskUserQuestion (multiSelect): one option per stale tool, `install <tool>` with its kind
and what came in, recommended first; last, "Install nothing". Then install the picked ones with
`project-lifecycle -C <repo> install` (`--no-hooks` only where the repo's docs say so), and run
`project-lifecycle fleet` again to confirm they read `current`.

When `web-shared` was pulled, its pages' style reached no repo yet: every repo's `ws/` is a copy.
Refresh them all, with no question asked (it commits only `ws/` files, pushes in the owner's repos):

```bash
project-lifecycle page-vendor --all "${ARGUMENTS:-${DEV_ROOT:-$root}}"
```

A repo it reports `failed` has a hand-edited copy: report it, never `--force`. A repo whose
`.gitignore` holds `/ws/` is written and not committed, which is right.

Relaunch follows `rebuild-and-restart-local-tools-after-changes.md`: an install restarts a
background agent or menu bar app itself; a windowed app the user is not working on is left
running and named once ("rebuilt; quit and reopen X"); a repo whose `CLAUDE.md` reserves
relaunching to the user wins. Never relaunch with a plain `open`.

## 4. Claude settings and hooks

A hook runs only once a `settings.json` names it, and an install does not add the entry. On the
owner's machines each config folder's live `settings.json` is built from dev-env (the base
`agents/claude/settings.json` plus its profile's overlays), so a pull can leave it behind with
no hook gap to show for it. Every run, whatever was pulled, do both checks for every config
folder, from the dev-env folder:

```bash
for dir in ${(f)"$(agents/claude/settings-profile.sh dirs)"}; do
  agents/claude/settings-profile.sh check "$dir"
  CLAUDE_CONFIG_DIR="$dir" "$AGENTS_SHARED/scripts/check-hooks-wired.py"
done
```

With both exiting 0 for every folder there is nothing to do. `check-hooks-wired.py` compares the
live file with the README's hooks table: `not wired: hooks/<name> under <event>`, or
`missing script: <event> runs hooks/<name>` for a hook a pull removed or renamed.
`settings-profile.sh check` compares the live file with what dev-env would build. Settle every
difference in the file the live settings are built from, never in the live file alone, which the
next build overwrites. A README row saying "personal profile only" or "work profile only" names
the overlay its hook belongs in.

1. Read dev-env's README section on `settings.json` before editing it.
2. A rebuild rewrites the whole file, so settle each difference before one. Something only
   dev-env has arrives with the rebuild. Something only the live file has is erased by it: port it
   into dev-env, or ask the owner with AskUserQuestion whether it may go, naming the key and
   what dropping it does. `git log -p -- agents/claude` tells a hand edit from an entry dev-env
   moved out of the base: a moved hook whose README row still names this folder's profile goes
   into that profile's overlay. A setting for this machine alone goes in the untracked
   `agents/claude/overlays/<profile>.local.json`. Never rebuild over a live-only difference
   unasked. (Nov 2026: a rebuild for one hook would have reset the default model and dropped a
   timeout added to the iTerm `cc-status` hooks by hand.)
3. Add one entry per gap the base lacks, in the form the neighbouring entries use: the same
   `paths.local.sh` / `$AGENTS_SHARED_DIR` guard, `exec` of the script, `exit 0`, a 5 s
   timeout. Remove the entry of a missing script. The base often has the entry already, and
   only the live file predates it: then there is nothing to add.
4. Rebuild the live file from it with dev-env's own step, from the dev-env folder:
   `./import.sh --steps 12 --non-interactive --answer 'claude-write-settings:~/.claude=yes'`
   (one `--answer` per config folder it lists; without it `--non-interactive` refuses to
   write). It backs up and rewrites each folder's `settings.json` as base plus that folder's
   profile overlays. Then confirm `settings-profile.sh check` and `check-hooks-wired.py` both
   exit 0.
5. Commit and push dev-env per the commit rule.

Where no such source exists (`settings-profile.sh` is absent), run `check-hooks-wired.py` alone;
the live file is the source: edit it, and say so in the report. The new entry takes effect in sessions started afterwards.

## 5. Report

One line per repo that changed or needs something: pulled (`from..to`, commit count), settled
(how), held (why, and what was asked), installed, and unpushed (an owned repo with `ahead` above 0
in the survey: name and commit count; the skill reports these and never pushes them). Repos that were
already current and clean get no row. End per `end-every-turn-with-a-next-step.md`.
