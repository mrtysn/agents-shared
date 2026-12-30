# CLAUDE.md

This repository contains shared Claude Code rules, skills, and commands, installed
machine-wide via `~/.claude/` symlinks (`scripts/init-global.sh`).

**See [docs/MAINTAINING-RULES.md](docs/MAINTAINING-RULES.md)** for how the layers fit
together, how a new machine is set up, how machines stay in sync, and what to do when a
rule is added, edited, or deleted.

## Project Structure

One line per directory — contents are not enumerated here, because the files
are self-describing and a hand-kept list drifts. Use `ls`.

- `claude/commands/` — slash commands, one `.md` per command, description in frontmatter
- `claude/rules/` — behavioural rules, loaded at launch in **every** session. A rule
  that applies only at a particular tool call keeps a short core here and its full
  text in `docs/on-demand/<id>.md`; a row in `hooks/rule-triggers.tsv` brings the text
  up the first time a session makes that call, with no settings edit.
  `claude/rules/personal/` (and `claude/skills/personal/`, `docs/on-demand/personal/`, `hooks/personal/`) hold
  what only the personal profile gets: the owner's own hosts, gateways and tools. A partly
  personal rule keeps its generic core here and a `<name>-personal.md` companion there.
  `scripts/check-personal-split.zsh` fails on a token from `scripts/personal-only-tokens.txt`
  anywhere else, hooks (not `hooks/tests/`) included: a hook prints personal wording only when
  `scripts/agent-profile` says personal, or the hook lives in `hooks/personal/`; see README, *Profiles*
- `claude/mods/` — Claude Code mods (plugins of function hooks), one directory per mod
  with its own README; `init-global.sh` links each into `~/.claude/skills/`, where it
  loads as `<name>@skills-dir`. Test with `claude plugin test claude/mods/<name>`
- `claude/agents/` — one file per sub-agent type, linked into `~/.claude/agents/`; when to name
  which is `docs/size-subagents-to-the-task.md`
- `claude/skills/` — one directory per skill; `SKILL.md` frontmatter is the
  authoritative description. External skills additionally carry `source.json`,
  `.upstream/`, and (if locally adapted) `override.patch` — see *External
  (Third-Party) Skills* below
- `scripts/` — machine tooling (global symlink setup, external-skill sync,
  session utilities); each script states its purpose in a header comment
- `hooks/` — shell scripts wired by hand into `settings.json`, documented in README
- `docs/` — maintainer documentation, deliberately outside `claude/rules/` so it
  is never loaded as an instruction; `docs/on-demand/` holds rule text that hooks
  show at the action
- `jobs/<name>/` — scheduled jobs kept by launchd through `project-lifecycle`, one
  manifest each (`jobs/rule-failure-survey/` counts rule failures daily;
  `jobs/warm-new-claude-build/` runs each new Claude Code build once so macOS scans it early;
  `jobs/record-agent-durations/` records how long sub-agent work takes and scores its own forecasts)

## Command File Format

Commands are markdown files with YAML frontmatter:

```markdown
---
description: Short description shown in command list
allowed-tools: Read, Glob, Grep  # Optional: restrict available tools
---

Command instructions here. Use $ARGUMENTS for user-provided arguments.
```

**Frontmatter Fields:**
- `description` — Required. Appears in `/help` and command listings.
- `allowed-tools` — Optional. Comma-separated list restricting which tools the command can use. Omit for full access.

## Adding New Skills

1. Create `claude/skills/<skill-name>/SKILL.md`
2. Add frontmatter with description
3. Write clear, imperative instructions
4. Optionally add supporting files (references, templates)
5. Commits are gated: `scripts/init-global.sh` installs `scripts/pre-commit-check.zsh` as this repo's pre-commit, which refuses conflict markers and, when `claude/` changes, first drops links in `~/.claude` whose source is gone (`scripts/prune-dangling-links.zsh`; it never relinks, so run `scripts/init-global.sh` when a source returns) and then runs `check-skills.zsh`. Run `project-lifecycle test` before committing a skill: `scripts/check-skills.zsh` checks every skill's layout and frontmatter, the rules' links, and the `~/.claude` symlinks.

**Naming:** Use lowercase kebab-case (e.g., `my-skill/SKILL.md` → `/my-skill`).

Skills support additional features: reference files, templates, and advanced frontmatter (`context: fork`, `agent`, etc.).

After adding, renaming, or deleting a skill, run `bash scripts/init-global.sh`
(or `project-lifecycle install`, which runs it from `project-lifecycle.json`;
`project-lifecycle status` checks every link's target)
so `~/.claude/` picks up the change — symlinks are per-entry, so a pure edit to
an existing file needs no re-run, but a new or removed directory does.

## Adding New Commands

1. Create `claude/commands/<command-name>.md`
2. Add frontmatter with description
3. Write clear, imperative instructions

**Naming:** Use lowercase kebab-case (e.g., `my-command.md` → `/my-command`).

**Note:** Commands and skills both create `/command` invocations. Per the [Anthropic docs](https://code.claude.com/docs/en/skills), commands are merged into skills and skills are recommended (commands are not deprecated and keep working). **New extensions here go in `claude/skills/<name>/SKILL.md`.** Existing commands stay as-is.

## External (Third-Party) Skills

Skills sourced from external repos follow a convention. A pack of them lives in a
group — `claude/skills/<group>/` with a `.claude-plugin/plugin.json` and the skills
under `<group>/skills/<name>/` — which Claude Code loads as the plugin `<group>@skills-dir`
and can enable per project (see README, *Skill Groups*). A single skill, or a few used on
demand, stays flat and is set to `name-only` in `skillOverrides`. Either way each skill carries:

```
claude/skills/[<group>/skills/]<skill-name>/
├── SKILL.md        # Working copy (what runs) = base + local override applied
├── references/…    # Other vendored upstream files (multi-file skills)
├── source.json     # Provenance tracker + file list
├── .upstream/      # Pristine base: the last-synced upstream files, verbatim (committed)
└── override.patch  # Auto-generated diff(base → working); absent when verbatim
```

**Update model (borrowed from oh-my-zsh's `upgrade_oh_my_zsh_custom`).** Instead of
blindly overwriting `SKILL.md`, a sync keeps a pristine copy of the last-synced
upstream under `.upstream/` (the *base*) and does a 3-way merge of upstream's
base→HEAD change into the working files. Local edits are replayed on top, not
clobbered — the same guarantee oh-my-zsh gets from `git pull --autostash`. Every
local deviation is recorded, human-readable, in `override.patch`, regenerated on
each sync. A genuine conflict (upstream and local editing the same lines) is left
as conflict markers in the working file and reported — never silently lost.

**source.json format:**
```json
{
  "repo": "owner/repo",
  "path": "path/to/SKILL.md",
  "files": ["SKILL.md", "references/foo.md"],
  "commit": "<pinned SHA>",
  "updated": "YYYY-MM-DD"
}
```
- `path` — upstream-repo path of the primary file. Its dirname is the upstream skill directory.
- `files` — skill-dir-relative list of what is vendored. A sync keeps it equal to upstream's skill directory; local-only artifacts (`.venv/`, gitignored) are never listed and never touched. A skill whose `SKILL.md` sits at the repo root keeps a hand-made list, since its directory is the whole repo.
- `ignore` — optional, skill-dir-relative globs for upstream files deliberately not vendored. Upstream's test files (`*.test.mjs`, `test_*.py`, …) are left out without being listed here. A file already in `files` is never dropped by `ignore`.
- `max_files`, `max_mb` — optional, raise the sync's size limit (500 files, 20 MB of changes) for a skill whose size was looked at and accepted.
- `manual` — optional, the reason this skill cannot be merged by the script (generated files, a build step). A sync reports it as behind and never writes it; the steps are in the skill's `LOCAL.md`.

**Adding a new external skill.** This is the only way a third-party skill is installed: never
upstream's plugin or installer, never a repo's `.claude/skills/`. The procedure, with its safety
read, is `/update-external-skills` → *Add a new skill*.
(`scripts/vendor-upstream-skill.py <owner/repo> <path/to/SKILL.md> --group <name>|--new-group <name> --description TEXT|--flat`
does all of this in one go; by hand:)
1. Copy the upstream skill's files into `claude/skills/<name>/`, or into `claude/skills/<group>/skills/<name>/` for a pack
2. Create `source.json` with `repo`, `path`, the current `commit` SHA, and (if multi-file) `files`
3. Establish the pristine base: `bash scripts/sync-external-skills.sh --establish-base <name>` — fetches the files at the pinned commit into `.upstream/` and captures any local edits as `override.patch`

**Updating external skills:** run `/update-external-skills`. `~/.claude/skills` links into this
checkout, so a sync that writes here is live in every session at once: the skill runs it in a
worktree through `scripts/sync-external-skills-reviewed.zsh` (`start`, `finish`, `drop`, `review`, `diff`,
`land`, `abort`); `land` refuses content that `review` has not shown. `--dry-run`, `--check-links` and
`--establish-base` on a single skill may run here. The underlying script:
```bash
bash scripts/sync-external-skills.sh --dry-run [<name>]  # preview only, writes nothing
bash scripts/sync-external-skills.sh            # all → upstream HEAD
bash scripts/sync-external-skills.sh <name>      # one skill or group
bash scripts/sync-external-skills.sh --finish [<name>]   # after resolving a conflict; no network
bash scripts/sync-external-skills.sh --list-new-skills   # all, with every new upstream skill's path
```
`--dry-run` trial-merges each behind skill on temp copies, reporting `merges clean`
or `CONFLICT`.
Files added to upstream's skill directory come in and files deleted there are dropped, except a deleted
file that was edited here, which stops that skill. So does a skill that is gone upstream, or a folder over
500 files or 20 MB that has no `max_files` or `max_mb` of its own.
A full run (no name) also counts, per upstream repo, the `SKILL.md` files that no `source.json`
vendors (new upstream skills such as a repo's new sibling skills); `--list-new-skills` prints every
path. Decide them in the **Upstream** view of the Skill Tree
app (the `dev-repos-skills` repo, `apps/skill-tree`; the third switch in its main window, or ⌘U). It is drawn
like the Graph: each repository is a node that opens to its skills, and the right-hand panel shows the picked
skill's description with a Copy / Undecided / Ignore choice. Where an installed skill came from (repo, pinned
commit, sync date, local-change count from override.patch, uncommitted flag) and a Keep / Remove choice
(folder deleted, skill ignored, nothing committed) are in the Graph tab's skill panel. Choices queue in the
app; the footer button opens the plan, which says what will change before Apply appends ignore lines to
`scripts/external-skills-ignore.txt` (`<owner/repo> <glob>`) and copies skills with
`scripts/vendor-upstream-skill.py`. Both drop out of the report. The list is cached at
`$XDG_CACHE_HOME/agents-shared/unvendored-skills.json` and rebuilt by the view's Refresh button
(`scripts/catalog-unvendored-skills.py --json`, paced GitHub fetches). `--out <absolute html path>` builds
a standalone page instead.
`bash scripts/sync-external-skills.sh --check-links [<name>]` needs no network: it reports relative
links in a skill's `SKILL.md` (and the vendored `.md` files it links to) whose target is not in the
repo. It also runs on every skill a sync updates, so a merge that introduces a link to a file we
never vendored is named at once.

The script reads each `source.json` and does one blobless shallow fetch per distinct
upstream repo (trees only, no file contents). It compares each listed file's upstream
blob SHA with its `.upstream/` copy locally, so only files that actually changed are
downloaded; a skill whose files are identical stays "up to date" and its pin is not
bumped, even when the repo's HEAD moved. Changed files are 3-way merged, `.upstream/`
advanced, `override.patch` refreshed, and `commit`/`updated` bumped. `scripts/merge-skill-file.py` does the
merge; it lifts a local `disable-model-invocation` line and its LOCAL comment out first and puts them back
after, so a reworded description is no conflict. A real conflict leaves markers in the working file and
upstream's files in `.sync-pending/`; resolve the markers, then `--finish <name>` advances the base.

After a sync, review the diff (the working files **and** `override.patch`) and commit.

To (re)build a base + patch from the current pin without pulling HEAD:
```bash
bash scripts/sync-external-skills.sh --establish-base [<name>]
```

**Adapting an external skill locally.** To carry a deliberate local change on top of
an upstream skill (e.g. `slack-gif-creator`'s `Environment` section), just edit the
working file — never `.upstream/`. Fence the change with `<!-- LOCAL: … -->` /
`<!-- LOCAL END -->` markers so it's obvious in the source, then run
`--establish-base <name>` (or any sync) to regenerate `override.patch` from it. The
patch is derived, not hand-maintained: it always reflects `diff(.upstream → working)`.
On the next upstream update the merge replays your edit; only an upstream change to
the same lines forces a conflict for you to resolve.

## Design Principles

- **Self-contained** — Commands should work without external dependencies
- **Consistent tone** — Favor the aristocratic bearing established in existing commands
- **Explicit instructions** — Tell Claude what to do, not what to think about
- **Format specifications** — Include output format when structure matters

## Integration Pattern

One clone per machine; `scripts/init-global.sh` symlinks every command, skill,
and rule into `~/.claude/`, where Claude Code's user-level config makes them
available in every project. There is no per-repo integration — repos carry only
their own project-specific `.claude/` content.

## Testing Commands

Test commands by invoking them in a Claude Code session:

```
/aristocrat
/handoff
/refocus
```

Verify the output matches expected behavior and tone.

## Orchestrated runs

**Before any step of a run, load the `orchestrate-a-run` skill with the Skill tool**, in a fresh or
resumed session. A heartbeat does not load it: its prompt says what to do. This section holds what is specific to this project and
wins over the skill's defaults. A session takes the role with `/orchestrate-a-run <plan>` and resumes
with `/orchestrate-a-run resume`.

Core, in force even before the skill is loaded:

- **Never block on the user.** No AskUserQuestion and no command that may raise a permission prompt
  while the run has work or an agent runs. A question goes on the run's pending form
  (`.private/decisions/pending.json`) with a `Stopped for the user:` line in the session log; the run
  goes on with the recommended answer or with other work. A hook refuses the question while the run
  is marked active and work is pending.
- **Heartbeat.** One recurring cron job (about every 25 minutes) continues a stalled run from
  `.private/session-log.md`. `CronList` before creating one. It dies with the session; resume
  recreates it. Status, "why idle" and the heartbeat all come from the skill's `orchestrated-run.py`.
- **The orchestrator does not do the tasks.** Agents do, by role (survey on haiku, build on sonnet,
  design on opus, review on a fresh fable); this session briefs, reads reports and records.
- **Push hold.** While `.private/push-hold` exists no agent pushes: it ends its turn saying it is
  held, and the orchestrator resumes it when the file is removed.
- A run starts only in a session the spawn guard will not stop: one launched with
  `CLAUDE_SUBAGENT_GUARD_BYPASS=1`, or one approved through setup (the user typed the command, or picked it).

**Tasks and the ledger:** `.private/ledger.md`, one row per skill with its status (`queued · evidence ·
design · build · test · review · ready · approved · landed`), taken most used first.

**Kinds of work.**

| Kind | Steps | The user approves | Brief part |
|---|---|---|---|
| skill change | evidence from transcripts (`scripts/extract-session-text.py`), design, build in the run's worktree, old version against new in fresh sessions, review, one fix round, proposal | the final proposal, before anything lands | `.private/briefs/parts/skill-change.md` |

**Approvals:** the proposal lists every change by skill; a skill that is removed, renamed or merged is a
question of its own. The owner test in the skill's `project-section.md` applies.

**The gate:** `project-lifecycle test` before each commit, on the tree it commits.

**Fresh-session tests** run headless on made-up projects only, never on a real repo or a real transcript,
with the version under test loaded for that session alone. The run's cap on sessions is in its log.

**Machine limits:** at most 4 agents and 4 test sessions at once. A command is stuck after `45` minutes, a
silent agent after `20`.

**Git:** `~/.claude` links into this checkout, so an edit here is live in every session. Changes are
committed on a local branch in a worktree; nothing is merged to `main` or pushed before the proposal is
approved. This repo is public: no transcript quote, client or private project name goes in a commit.

**Only the orchestrator edits:** `CLAUDE.md`, `.private/`.
