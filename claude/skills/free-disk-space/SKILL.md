---
name: free-disk-space
description: Free space on a full or filling Mac - find what takes the space and what grew, list what can be deleted or moved with sizes, act on what the user picks. Use when the user says the disk or storage is full or running low, asks what to delete or what filled it, or when a command fails with "No space left on device" (ENOSPC).
argument-hint: '[what ran out, or how much is needed]'
allowed-tools: Bash, Read, Write, Edit, Agent, AskUserQuestion, Skill
---

# Free disk space

Nothing is deleted or moved until the user names it, caches included.

## 1. Measure the whole disk, and answer from it first

- `df -h /System/Volumes/Data`, then walk down from the top, following whatever is large:
  `du -xh -d 1 -I Containers -I 'Group Containers' <folder>`. The two exclusions keep
  other apps' containers closed.
- State how much of the used space the list accounts for. A large unexplained rest is
  walked further or named as unread.
- Give the first list as soon as the walk has it; the history and cause follow.

## 2. Check the usual places

Sizes measured now, never taken from an old report. Ask each tool where its cache is.

| Place | What is lost |
|---|---|
| `$(getconf DARWIN_USER_CACHE_DIR)com.apple.wallpaper.caches` | rendered wallpaper images |
| `brew --cache`, `uv cache dir`, `npm config get cache`, `pnpm store path` | re-download |
| `docker system df` | build cache rebuilds; volumes are data |
| Unity `Library/` in each project (has `ProjectSettings/`) | reimport |
| `.terraform/`, build outputs, test result folders | rebuild; old results gone |
| `~/.cache/huggingface`, `~/.ollama/models`, ComfyUI `models/` | re-download |
| Unity editors, Android AVDs, app VM bundles | reinstall; data inside is lost |
| `~/.Trash` | permanent |

APFS clones such as `code_sign_clone` folders share blocks: their size is not space to win.

## 3. History and cause (read-only, two sub-agents at once)

- **Last cleanup:** the record (step 6), then past sessions (search-history skill) and any
  report page. What was removed, moved, or kept on purpose.
- **Recent cause:** free space in past sessions' `df` output over time; large files and
  folders by modification date; anything still growing (measure twice). Keep recent growth
  apart from old bulk. Name the tool that writes the growth and offer to stop it at source.

If installed: `drive-survey` finds duplicate files (its sizes are apparent, so sparse files
and clones read too large), and `disk-index` says what the known folders hold.

## 4. List, then wait

One numbered list, largest first, in three groups:

- **Rebuilds by itself** (delete)
- **Your call** (delete)
- **Move to an external drive**: data worth keeping but not here; needs one attached

Each row: size, path, what is lost. Mark an item a process holds open (`lsof`).
Irreplaceable data (backups, documents, received files, transcripts) is never listed to
delete. Judge private content by name, size and date. The user answers with numbers.

## 5. Act on the picks

- Read the repo's `CLAUDE.md` before deleting inside a repo, and check `git check-ignore`:
  a tracked file is not an artifact.
- A cache is cleared with its own command (`brew cleanup --prune=all`, `uv cache clean`,
  `pnpm store prune`, `docker builder prune`, the Hugging Face CLI), not `rm`.
- Plain folders: absolute paths, no globs. A folder a running process owns is recreated empty.
- Only what was named. "Project artifacts" means what a build or import recreates,
  never source, recordings or files someone sent.
- A move follows [references/move.md](references/move.md).
- A root-owned leftover needs `sudo`: give the user the command.

## 6. Record and report

Append to `~/.local/state/free-disk-space/log.md`: date, free space before and after,
removed, moved (from, to), kept on purpose and why, the cause. Then report the same briefly.
