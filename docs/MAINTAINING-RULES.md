# Maintaining the agent configuration across machines

How the behavioural rules, skills, and commands in this repo reach a machine, stay in
step across several machines, and get changed safely.

> **This file lives in `docs/`, not `claude/rules/`, on purpose.** `init-global.sh`
> symlinks *every* `.md` in `claude/rules/` into `~/.claude/rules/`, where Claude loads
> it as an instruction in every session. A README placed in there would be silently
> obeyed as a rule. Documentation goes here; only actual rules go in `claude/rules/`.

## The layers

Four things carry configuration, and they are not interchangeable.

| Layer | Lives in | Reaches a machine by | Shared across machines? |
|---|---|---|---|
| **Behavioural rules** | `claude/rules/*.md` (this repo) | `init-global.sh` → `~/.claude/rules/` symlinks | Yes — git |
| **Skills & commands** | `claude/skills/`, `claude/commands/` | same script → `~/.claude/skills`, `~/.claude/commands` | Yes — git |
| **Machine config** | `dev-env` repo | `dev-env/import.sh` | Yes — git, split base + per-machine |
| **Auto memory** | `~/.claude/projects/<project>/memory/` | nothing — Claude writes it | **No.** Machine-local by design |

`~/.claude/CLAUDE.md` is deliberately empty (a block HTML comment, stripped before
loading, so it costs zero tokens). Everything that used to be in it is now a rule file
here. Don't put content back in it — it isn't version-controlled.

## Setting up a new machine

```bash
git clone git@github.com:mrtysn/agents-shared.git ~/dev/agents-shared
bash ~/dev/agents-shared/scripts/init-global.sh
```

That creates `~/.claude/{rules,skills,commands,hooks}/` and symlinks every file in (hooks: the executable scripts of `hooks/`, so settings name `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks/<name>`). It is
idempotent: re-running repairs wrong targets, links new files, and prunes symlinks whose
source disappeared. Real (non-symlink) files in those directories are treated as local
overrides and never touched.

It also writes `~/.config/agents-shared/env.zsh`, exporting `$AGENTS_SHARED` (this
checkout, derived from the script's own location) and `$DEV_ROOT` (its parent, unless
`DEV_ROOT` is exported beforehand). Skills invoke `scripts/` through `$AGENTS_SHARED`
rather than a baked-in path, so the checkout can live anywhere. The file is generated,
never committed — the repo holds the shape, the machine holds the value.

Then `dev-env/import.sh` for shell, tmux, and iTerm, and `tools/install.sh` for `~/bin`
tooling. `import.sh`'s `.zshrc.base`
sources that env file, so the variables land in the next shell; order between the two
scripts does not matter, but a skill invoked before `import.sh` has run will fail with
`AGENTS_SHARED: run agents-shared/scripts/init-global.sh to set it`.

Verify with `/context` in a session — every rule should appear under **Memory files**.

## Profiles: what a config folder takes

Each Claude config folder declares `AGENT_PROFILE=personal` or `AGENT_PROFILE=work` in its own
`paths.local.sh` (never synced); unset means shared content only. `init-global.sh` links the
`personal/` folders under `claude/rules/` and `claude/skills/` only on the personal profile,
and removes its own links into them otherwise; agents-personal's `install.sh` links nothing
unless the profile is personal. A machine with several config folders runs both installers
once per folder, with `CLAUDE_CONFIG_DIR` set. Which folder belongs to which Claude account is
listed in `${XDG_CONFIG_HOME:-~/.config}/agents-shared/claude-accounts` (shape in
`scripts/claude-accounts.example`), read by `clo -a NAME`.

Where a new rule goes: anything that names the owner's own hosts, domains, gateways or
private tools goes under `claude/rules/personal/`. A rule that is mostly generic keeps its core
in `claude/rules/` and moves the personal paragraphs to `claude/rules/personal/<name>-personal.md`;
its on-demand text splits the same way into `docs/on-demand/personal/<name>-personal.md`, with
trigger rows of its own (`show-rule-at-action.sh` reads that folder only on the personal profile).
`project-lifecycle test` fails when a token from `scripts/personal-only-tokens.txt` appears
outside the `personal/` folders, in `hooks/` as well as the loaded text (not `hooks/tests/`); add a token
there when a new personal tool appears. A hook that prints personal wording reads it from a file in
`hooks/personal/` when `scripts/agent-profile` says personal, and a wholly personal hook lives in
`hooks/personal/` (a stub in `hooks/` keeps the name a shared settings.json calls).

## Setting up a cloud environment

Claude Code cloud sessions (claude.ai/code) read no user `settings.json`, so hooks never
reach them. Rules, skills and commands do, through the environment's setup script:

```bash
git clone --depth 1 https://github.com/mrtysn/agents-shared "$HOME/dev/agents-shared"
bash "$HOME/dev/agents-shared/scripts/cloud-setup.sh"
```

`cloud-setup.sh` installs zsh, fzf and tree, runs `init-global.sh`, and writes a user
`CLAUDE.md` with what differs in the cloud (push to the session's branch, never `main`;
local tools absent). Runtimes and engines a repo needs come from that repo's own
SessionStart hook, gated on `CLAUDE_CODE_REMOTE=true`. The environment caches the setup
for about seven days, so the cloud copy can lag `main` by that much.

To start a cloud session from a local one, run `claude --cloud "<task>"` in the repo. A
routine (RemoteTrigger) also runs in the cloud but is excluded from cloud-session credit
promotions, and an Agent call with `isolation: "remote"` ran on the local machine on
2026-11-04 while reporting success: check `uname` before trusting either as "cloud".

## Syncing an existing machine

```bash
git -C ~/dev/agents-shared pull
bash ~/dev/agents-shared/scripts/init-global.sh
```

The pull alone is enough for *edits* to existing rules — the symlinks already point at
the files. `init-global.sh` is required when a rule was **added, renamed, or deleted**,
and after the checkout **moves** (it rewrites `env.zsh` with the new location). Running
it regardless is harmless and is the safe habit.

There is no push-based sync. A machine gets changes when you pull on it.

## When a new rule arrives

Decide which layer it belongs to before writing anything, using the table in
[choose-the-fix-for-a-pattern.md](on-demand/choose-the-fix-for-a-pattern.md). It is the one place
that says where an instruction goes (rule, project `CLAUDE.md`, `paths:` rules, trigger
row, hook, skill, script, mod, memory, local file), with what each costs.

To add a rule:

1. Write `claude/rules/<topic>.md`. One concern per file, kebab-case name.
2. `bash scripts/init-global.sh` to symlink it.
3. Commit and push.
4. On other machines: pull, then run the script. This is the machine owner's routine,
   never a line in a session's report — see `claude/rules/leave-other-machines-out-of-reports.md`.

Keep each file short and concrete — under ~200 lines total across all rules is the
target, since every one of them loads into every session. A new line states the one way to
do the thing, as the owner said it; a ban goes in only when the owner asked for one. Cross-reference sibling rules
with a relative link rather than repeating their content.

## When a rule needs editing

Edit the file in `claude/rules/` — **never** the symlink in `~/.claude/rules/`, which
just points here. Commit, push, pull elsewhere. No re-run of `init-global.sh` needed for
a pure edit.

If a rule keeps getting violated, the fix is usually specificity, not volume: replace a
vague sentence with a concrete, checkable one. If it must be enforced rather than
encouraged, convert it to a hook.

## When a rule should be deleted

1. `git rm claude/rules/<topic>.md`, commit, push.
2. `bash scripts/init-global.sh` — the prune step removes the now-dangling symlink.
3. On other machines: pull, then run the script. **Skipping the script leaves a broken
   symlink in `~/.claude/rules/`.** The owner's routine, like step 4 above; not a report item.

`bash scripts/init-global.sh --unlink` tears down every symlink this repo created,
leaving local overrides intact. Use it to fully detach a machine.

## Keeping auto memory in step

Auto memory is machine-local and is *not* synced. Where a rule here has a matching
`feedback_*` memory (the durable rule plus the story of why it exists), the memory should
point at the rule file by path rather than restating it. When a rule is deleted, delete
or correct its memory on each machine — a stale memory contradicting a current rule is
worse than no memory, because Claude may follow either.

## Checks

| Question | Command |
|---|---|
| Which instruction files loaded this session? | `/context` → **Memory files** |
| What is Claude's saved auto memory? | `/memory` |
| Are the symlinks correct and complete? | `bash scripts/init-global.sh` (reports `+new ~repaired -pruned`) |
| Any broken symlinks left behind? | `find ~/.claude/rules ~/.claude/skills ~/.claude/commands -type l ! -exec test -e {} \; -print` |
| Are all repos current across machines? | `repo-survey ~/dev` (from the `tools` repo) |
