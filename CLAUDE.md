# CLAUDE.md

Shared Claude Code rules, skills, commands and hooks. `scripts/init-global.sh` links each entry into
`~/.claude/`, so this one clone serves every project on the machine.

- **An edit under `claude/` or `hooks/` is live in every session the moment it is saved.** The links point
  into this checkout.
- **This repo is public.** A personal host, gateway, domain or tool goes only in a `personal/` folder
  (`claude/rules/`, `claude/skills/`, `docs/on-demand/`, `hooks/`). A partly personal rule keeps its generic
  core outside and a `<name>-personal.md` companion inside. `scripts/check-personal-split.zsh` checks this;
  a new personal tool gets its token in `scripts/personal-only-tokens.txt`.

## Before a commit

1. **Added, renamed or removed a skill, command, rule, agent, mod or hook:** run `bash scripts/init-global.sh`
   first, or the pre-commit refuses with "not linked". An edit to an existing file needs no run.
2. Run `project-lifecycle test`. It takes minutes: once per batch of changes, never two runs at a time.

## Where things go

Which kind of fix to write (rule, trigger row, hook, skill, script, mod):
[docs/on-demand/choose-the-fix-for-a-pattern.md](docs/on-demand/choose-the-fix-for-a-pattern.md). How rules
are added, edited and deleted, profiles, and a new machine: [docs/MAINTAINING-RULES.md](docs/MAINTAINING-RULES.md).

| Path | Holds |
|---|---|
| `claude/rules/` | rules loaded at launch in **every** session, so keep each short. One that matters only at a tool call keeps a core here, its full text in `docs/on-demand/<id>.md`, and a row in `hooks/rule-triggers.tsv` that shows it at that call, with no settings edit |
| `claude/skills/<name>/` | one skill each, kebab-case; a group (`.claude-plugin/plugin.json` and `skills/`) needs its default in `claude/skill-groups.json` (README, *Skill Groups*) |
| `claude/commands/` | existing commands. A new `/name` is a skill, not a command |
| `claude/mods/` | mods; test one with `claude plugin test claude/mods/<name>` |
| `docs/` | documentation, never loaded as a rule. A `.md` put in `claude/rules/` is obeyed as one |

Directories not listed are self-describing: use `ls` and the header of each script.

**A new hook takes four pieces in the same work:** the executable script; its row in the README's hooks table,
with its events; its entry in `settings.json`, whose source is the `dev-env` repo; and `hooks/tests/run-<hook>.sh`,
listed in `project-lifecycle.json`. The suite catches a documented hook that is not wired and a test that is not
listed. It does not catch a missing README row or a missing test.

## Third-party skills

A folder with a `source.json` is vendored from upstream.

- **Add or update one only through `/update-external-skills`**: never upstream's plugin, installer or `npx`
  line, and never a sync written straight into this live checkout.
- **To change one locally, edit the working file, never `.upstream/` or `override.patch`.** Fence the change
  with `<!-- LOCAL: why -->` and `<!-- LOCAL END -->`, then run
  `bash scripts/sync-external-skills.sh --establish-base <name>`, which rewrites `override.patch`.
- File layout, `source.json` fields and how a merge works: [docs/external-skills.md](docs/external-skills.md).

## Orchestrated runs

**Before any step of a run, load the `orchestrate-a-run` skill with the Skill tool**, in a fresh or
resumed session. A heartbeat does not load it: its prompt says what to do. This section wins over the skill's
defaults. A session takes the role with `/orchestrate-a-run <plan>` and resumes with `/orchestrate-a-run resume`.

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
with the version under test loaded for that session alone. A cap on sessions holds only for the
run the user set it for; with none set there is no cap.

**Machine limits:** at most 4 agents and 4 test sessions at once. A command is stuck after `45` minutes, a
silent agent after `20`.

**Git:** changes are committed on a local branch in a worktree, since this checkout is live; nothing is merged
to `main` or pushed before the proposal is approved. No transcript quote, client or private project name goes
in a commit.

**Only the orchestrator edits:** `CLAUDE.md`, `.private/`.
