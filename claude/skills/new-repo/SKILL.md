---
description: Create a new GitHub repository under the active `gh` account (or the one a local override file names), scaffolding standard files and pushing an initial commit. Use when the user asks to create a new repo for an existing or empty local directory.
argument-hint: '[repo-name] [one-line description]'
allowed-tools: Bash, Read, Write, Edit, AskUserQuestion
---

# New Repo Skill

Create a fresh GitHub repository for the current working directory (or a new directory) and push an initial commit. Nothing about the user is hardcoded — read identity and paths from the environment.

## Required inputs (ask if missing)

Every question below goes through AskUserQuestion, recommended option first, one call per batch
(the `gh` account question in step 0 comes first and alone, and is skipped when a local
override names the account). Each carries its own facts: the
account, the repo name, the description and the visibility.

1. **Repo name** — defaults to the basename of the current working directory if not given. Confirm.
2. **One-line description** — propose one from the project contents (README, package manifests, top-level source), then confirm with the user before using it.
3. **Visibility** — default `--private`. **Always** confirm explicitly before creating the remote; once pushed to a public remote, history cannot be fully retracted.

## Steps

### 0. Confirm and lock in the `gh` account

This is the first action of the skill. Do not run any other `gh` command before the account is settled.

First look for a local override, for the folder the repo will live in:

```bash
"$AGENTS_SHARED/scripts/new-repo-gh-account" <repo folder>
```

It reads `${XDG_CONFIG_HOME:-~/.config}/agents-shared/new-repo-gh-account` (shape:
`scripts/new-repo-gh-account.example`): `*` or a folder, then an account; the longest matching
folder wins. It prints the account, or nothing when no line matches.

**An account printed: use it without asking.** First see whether it is already the active
account: `gh api user -q .login`. When that prints the account, run every `gh` command plainly:
no token is read, and the repo lands on that account. Say in one line which account is used and
that it came from the override file.

Only when another account is active, check the override's account is logged in with
`gh auth token --user <account> >/dev/null`; if that fails, stop and tell the user to run
`gh auth login` for it (interactive, do not run it). Run every `gh` command from here on with
`GH_TOKEN="$(gh auth token --user <account>)"` in front, so the repo lands on that account
whatever account is active, and the active account is never switched. Confirm with
`GH_TOKEN=… gh api user -q .login`, which must print the account. Where a command guard refuses
`gh auth token` (it prints a secret), do not work around it: stop and tell the user to switch
the active account themselves with `gh auth switch`, then start again.

**Nothing printed: ask, as below.**

```bash
gh auth status
```

Capture the account name on the line marked `Active account: true`. Ask with AskUserQuestion, "Is `<account>` the account you'd like to use for this repo?", options: use it (Recommended) / I'll switch accounts.

Wait for an explicit yes. If the user names a different account, stop and instruct them to run `gh auth switch` themselves (it is interactive — do not run it). Re-run `gh auth status` after they switch, then ask the question again.

Once settled, **lock in the account** for the rest of the operation:

- Record the account as `LOCKED_ACCOUNT`.
- Immediately before step 5 (`gh repo create`), check the account again: `GH_TOKEN=… gh api user -q .login` with an override, `gh auth status`'s active account without one. If it no longer matches `LOCKED_ACCOUNT`, abort and tell the user — do not auto-switch.
- Use `LOCKED_ACCOUNT` wherever the account name appears in user-facing echoes and in any post-push instructions (e.g., the SSH remote URL in the pitfalls section).

Git author is inherited from global config. If relevant (e.g., the user asks about attribution), read it with `git config user.name` and `git config user.email` — never hardcode.

### 1. Ensure a working directory

If the user is already in the target directory (the normal case), skip creation. Otherwise:

```bash
mkdir -p <path> && cd <path>
```

Prefer the user's current working directory over guessing a root like `~/dev/...`.

### 2. Initialize the git repo (if not already)

Check for `.git/` first. If absent:

```bash
git init -b main
```

If a `.git/` exists, inspect `git remote -v` before proceeding. If `origin` already points somewhere, stop and ask — do not remove or overwrite it.

### 3. Standard files

Only create what is missing; never overwrite existing files without asking.

- **`.gitignore`** — pick sensible defaults for the detected stack (look at file extensions, package manifests, lockfiles). Keep it minimal. If unsure, ask. Always include `.claude/settings.local.json` (step 4c writes it).
- **`README.md`** — one short paragraph describing what the project is. Draw from existing project files; do not invent features.
- **`LICENSE`** — default to AGPL-3.0 (see "License" section below for rationale and command). Always confirm with the user before adding; the choice is a deliberate decision per project, not a reflex.

Ask the user before adding anything beyond these three.

### 4. First commit

```bash
git add <specific files>
git commit -m "init"
```

Stage specific files rather than `git add -A` to avoid accidentally committing secrets, build artifacts, or large binaries. The commit message is lowercase `init` — not `Initial commit`.

Respect repo-local conventions if they already exist (e.g., no Co-Authored-By trailer on personal repos).

### 4b. Offer to register the repo in atlas's include file

**Only when `$ATLAS_INCLUDE` is set.** That variable names the machine-local
file atlas's document manager reads to decide what counts as a document per
repo. Unset means this machine does not file documents in atlas: skip this step
and never mention it.

When it is set, ask once whether to add the repo, showing the patterns:

> Add `<repo-name>` to the atlas include file? `docs/**/*.md`, `reports/**/*.html`

On a yes, append the section to `$ATLAS_INCLUDE` (creating the file with a short
header comment if it is missing) and print the path:

```
# or: *.md — markdown anywhere in the repo
[<repo-name>]
docs/**/*.md
reports/**/*.html
```

Those patterns are a default, not a reading of the repo's real layout. On a no,
write nothing. Nothing is ever added inside the repo itself; the file lives only
on this machine.

### 4c. Decide which skill groups this repo loads

Optional skill groups (`~/.claude/skills/<group>`, loaded as the plugin `<group>@skills-dir`)
are off globally so their descriptions stay out of every session; a repo turns on the ones
its work needs. Run `report-skill-group-use.py` (agents-shared `scripts/`, about 20 seconds)
for each group's skill count and 30-day uses across all folders.

Suggest groups from what the repo is: a web UI → motion, react; a three.js game → threejs;
a Godot game → gamedev; pixel art or rendering → art; video → video; anything with a UI the
user looks at, or image generation → interface. Ask with AskUserQuestion, multi-select, at most four options:
the suggested groups first, each showing its uses; one option for the remaining groups,
which then get their own question; and **None**.

Write every group under `enabledPlugins` in `.claude/settings.local.json`, `true` for the
chosen ones and `false` for the rest. The `false` entries record that the choice was made,
which keeps `hooks/note-skill-groups-used-here.sh` quiet in this repo. The file is
machine-local: a fresh clone starts without the choice, because the groups exist only in
this machine's `~/.claude/skills`.

### 4d. Trust the folder for Claude Code

A repo this skill creates is the user's own, so Claude Code's "trust this folder" dialog is
answered up front, and a session started there from the phone is not stopped on it:

```bash
node "$AGENTS_SHARED/scripts/trust-claude-folder.mjs" "$(pwd -P)"
```

It prints `trusted <path>` or `already trusted <path>`. Run it only for a repo created here,
never for a clone of someone else's.

### 5. Confirm visibility, then create remote and push

Re-confirm with AskUserQuestion, in one question that states account, repo name, description and visibility, and wait for the pick. A public repo is its own option, never the default.

```bash
# With an override: GH_TOKEN="$(gh auth token --user <account>)" gh repo create …
gh repo create <repo-name> \
  --private \
  --description "<one-line description>" \
  --source=. \
  --push
```

Swap `--private` for `--public` only after explicit user confirmation in this turn (a prior approval does not carry forward).

Report the resulting URL from `gh repo create`'s stdout.

### 6. Prove it

`git status -sb` shows the branch tracking `origin/<branch>` with nothing ahead, and
`gh repo view --json visibility,url` returns the visibility that was confirmed. If either
fails, report it as it is.

## License

Default: **AGPL-3.0**. Confirm with the user before writing — surface the recommendation, wait for a clear yes (or an alternative).

```bash
curl -s https://api.github.com/licenses/agpl-3.0 | jq -r .body > LICENSE
```

AGPL-3.0 text is verbatim — no substitution. For other SPDX ids that have `[year]` / `[fullname]` placeholders (MIT, BSD), substitute with `git config user.name` and `date +%Y`; never hardcode identity.

## Flags reference

| Flag | Effect |
|---|---|
| `--public` / `--private` / `--internal` | Visibility |
| `--description "..."` | Short description shown on repo page and in `gh repo list` |
| `--source=.` | Use current directory as the repo source |
| `--push` | Push the current branch after creation |
| `--remote origin` | Name of the git remote (default `origin`) |
| `--homepage <url>` | Project homepage (e.g., live demo URL) |
| `--disable-issues` / `--disable-wiki` | Turn off features at creation time |

## Pitfalls

- **Wrong `gh` account active** — the repo lands on whichever account is active, not necessarily the one tied to the user's git author email. Always check `gh auth status` first and surface the account to the user.
- **HTTPS vs SSH** — `gh` uses HTTPS by default. To switch a specific repo to SSH afterwards: `git remote set-url origin git@github.com:<account>/<repo-name>.git`.
- **Default branch name** — `git init -b main` makes `main` the initial branch. Without `-b main`, older Git versions may default to `master`, which won't match GitHub's default.
- **Already has a remote** — `gh repo create` fails if `origin` already exists. Stop and investigate where that remote points before touching it; do not blindly remove it.
- **Hardcoded identity** — never write the user's name, email, or GitHub handle into repo content (LICENSE, README, etc.) without reading it from `gh auth status` / `git config` in that turn.
