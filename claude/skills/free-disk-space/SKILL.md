---
name: free-disk-space
description: Free space on a full or filling Mac - find the last cleanup and the recent cause, list what can be deleted with sizes, delete what the user picks. Use when the user says the disk or storage is full or running low, asks what to delete or what filled it, or when a command fails with "No space left on device" (ENOSPC).
allowed-tools: Bash, Read, Agent, AskUserQuestion, Skill
---

# Free disk space

Nothing is deleted until the user names it, caches included.

## 1. Gather (read-only, two sub-agents at once)

- **Last cleanup:** past sessions (search-history skill) and any report page it left.
  What was removed, what was kept on purpose, what was moved to an external drive.
- **Recent cause:** `df -h /System/Volumes/Data`; free space in past sessions' `df` output
  over time; large files and folders by modification date; anything still growing
  (measure twice). Keep recent growth apart from old bulk.

## 2. Measure the usual places

Sizes measured now, never taken from an old report.

| Place | What is lost |
|---|---|
| `$(getconf DARWIN_USER_CACHE_DIR)com.apple.wallpaper.caches` | rendered wallpaper images |
| `~/Library/Caches/Homebrew`, uv, npm, pnpm caches | re-download |
| `docker system df` | build cache rebuilds; volumes are data |
| Unity `Library/` in each project (has `ProjectSettings/`) | reimport |
| `.terraform/`, build outputs, test result folders | rebuild; old results gone |
| `~/.cache/huggingface`, `~/.ollama/models`, ComfyUI `models/` | re-download |
| Unity editors, Android AVDs, app VM bundles | reinstall; data inside is lost |
| `~/.Trash` | permanent |

Do not count APFS clones such as `code_sign_clone` folders: they share blocks.
Do not open other apps' containers. Judge private content by name, size and date.

## 3. List, then wait

One numbered table, largest first, in two groups: rebuilds by itself, and the user's call.
Each row: size, path, what is lost. An item a process holds open (`lsof`) is marked in use.
Irreplaceable data (backups, documents, received files, transcripts) is never listed to delete.
The user answers with numbers.

## 4. Delete the picks

- Read the repo's `CLAUDE.md` before deleting inside a repo.
- Absolute paths, no globs. A folder a running process owns is recreated empty.
- Only what was named. "Project artifacts" means what a build or import recreates,
  never source, recordings or files someone sent.
- A root-owned leftover needs `sudo`: give the user the command.

## 5. Report

Free space before and after, what was deleted with sizes, what is still there.
