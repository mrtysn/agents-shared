---
description: Bring the owner's repos under the dev root (tagged my or fork by local-repos-list; third-party clones are left alone) up to date with their remotes. Runs `sync-repos`, which pulls what moves safely, settles clean divergence, and reports what is held, unpushed, behind in its installed copy, or drifted in the Claude settings; this skill then settles what the tool could not and asks what is the user's to decide. Use when the user says "sync with git", "pull everything", "sync my repos", "update all repos", or invokes /sync-repos.
argument-hint: "[root folder, default $DEV_ROOT]"
allowed-tools: Bash, Read, AskUserQuestion
---

# Sync repos

`sync-repos` (the tools repo, in `~/bin`; the Sync Repos app is a window over it) does everything that
needs no judgment. This session handles only what its report hands back. Never redo by hand a step the
tool already did.

## 1. Run it

```bash
command -v sync-repos >/dev/null || {
  tools="$(dirname "$(dirname "$(readlink -f "$(command -v repo-survey)")")")"
  git -C "$tools" pull --ff-only -q && "$tools/install.sh" >/dev/null
}
out=$(mktemp); sync-repos --json ${ARGUMENTS:+--root "$ARGUMENTS"} > "$out"; echo "exit $? report $out"
```

The first block links `sync-repos` when this skill reached the machine before the tools install did
(Dec 2026: agents-shared brought this text in a pull while `~/bin` still had only `repo-survey`, and the
call answered `command not found`). If `repo-survey` is missing too, the tools repo is not installed:
report it and stop.

`sync-repos` prints progress on stderr and the report as one JSON line on stdout; read it with `jq`.

Exit 0: nothing needs a decision; go to the report. Exit 1: work through the sections below.
Exit 2: the run failed; its `error` says why (a missing tool, no owned repos, no root): fix that cause
or report it, never fall back to pulling every folder by hand. `sync-repos --help` has what each step
does; the report's keys are `pulled`, `settled`, `held`, `unpushed`, `stale_installs`, `page_vendor`,
`settings`, `file_copies`, `skill_changed`, `skipped` and `notes`.

When `skill_changed` is true, Read this file again and follow the new text from here on.

## 2. Held repos

Read a repo's `CLAUDE.md` before running anything in it. Never stash, reset, check out over, or
discard anything: uncommitted files may be another session's live work. Each `held` row carries
`remedy` and `needs`:

| `remedy` | What to do |
|---|---|
| `agent`, diverged with no test gate known, or public | In a repo the commit rule calls the user's own, `git pull --rebase`; on a conflict, `git rebase --abort` and report the files. Run the tests its `CLAUDE.md` gates commits on, then push (a public repo with the commit rule's public-push marker). |
| `agent`, tree dirty | Replay in a worktree: `git worktree add --detach <scratch> <upstream>`, cherry-pick the local commits, test, push from there; then fast-forward the checkout with `git read-tree -m -u <old> <new>` and `git update-ref refs/heads/<branch> <new> <old>`, which refuse rather than overwrite a local edit. Remove the worktree. |
| `agent`, rebase conflict or failed test | Report the files or the failing test; leave it. |
| `ask` | Uncommitted files the incoming commits change; `needs` names the live session there, if any. Never move the repo; ask whether to leave it. |
| `report` | An operation in progress, a failed fetch, no upstream, detached HEAD: report it as `needs` says. |

A repo settled here is surveyed again with `repo-survey --pull --json` on its parent folder.

## 3. Installs

Ask with AskUserQuestion (multiSelect): one option per `stale_installs` row, `install <tool>` with its
kind and what came in, recommended first; last, "Install nothing". Install the picked ones with
`sync-repos install --json <dir>…` (`dir` from the row), which reports each one's status afterwards.
Relaunch follows `rebuild-and-restart-local-tools-after-changes.md`; a repo whose `CLAUDE.md` reserves
relaunching to the user wins.

A `page_vendor.failed` line is a hand-edited `ws/` copy: report it, never `--force`.

## 4. Claude settings drift

A `settings` row with `profile_ok` or `hooks_ok` false: settle every difference in the file the live
settings are built from (dev-env), never in the live file alone, which the next build overwrites.

1. Read dev-env's README section on `settings.json` before editing it.
2. A rebuild rewrites the whole file, so settle each difference before one. Something only dev-env
   has arrives with the rebuild. Something only the live file has is erased by it: port it into
   dev-env, or ask the owner with AskUserQuestion whether it may go, naming the key and what dropping
   it does. `git log -p -- agents/claude` tells a hand edit from an entry dev-env moved out of the
   base: a moved hook whose README row still names this folder's profile goes into that profile's
   overlay. A setting for this machine alone goes in the untracked
   `agents/claude/overlays/<profile>.local.json`. Never rebuild over a live-only difference unasked.
3. Add one entry per hook gap the base lacks, in the form the neighbouring entries use: the same
   `paths.local.sh` / `$AGENTS_SHARED_DIR` guard, `exec` of the script, `exit 0`, a 5 s timeout.
   Remove the entry of a missing script.
4. Rebuild from the dev-env folder:
   `./import.sh --steps 12 --non-interactive --answer 'claude-write-settings:~/.claude=yes'` (one
   `--answer` per config folder), then run `sync-repos last --json` after a fresh `sync-repos --json`
   to confirm the rows read true.
5. Commit and push dev-env per the commit rule.

A row whose `source` is `live file` has no dev-env: edit the live file, and say so in the report.

## 5. Single-file copies

A `file_copies` row is one file of a GitHub repo this machine keeps without a clone, listed in the
machine's own config (`sync-repos --help` has the format). `state` is `current`, `updated` (with the
`commit` it now matches) or `failed`. For a `failed` row, `detail` holds the cause: fix what it names
(gh not logged in, a path the repo no longer has, a config that does not parse) and run `sync-repos`
again. Never fetch the file by hand in its place, and never clone the repo to get it: that the repo
is not on this machine is the reason the copy exists. An `updated` row whose `detail` says the note
could not be stamped is reported with that text.

## 6. Report

One line per repo that changed or needs something: pulled (`from..to`, commit count), settled (how),
held (why, and what was asked), installed, and unpushed (name and commit count; reported, never pushed
by this skill). A single-file copy gets a line when it was updated (the commit) or failed (why). `skipped` repos are listed by name only, with no state and no next step. Repos already
current and clean get no row. End per `end-every-turn-with-a-next-step.md`.
