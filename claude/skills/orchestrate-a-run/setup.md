# Setup: what the user has to settle

Read when `orchestrated-run.py setup` exits 3. It started nothing. Ask with AskUserQuestion, do what was picked, run
setup again.

## `NEEDS section`: the project has no "Orchestrated runs" section

Never stop with instructions, never guess a configuration.

1. Read what the project shows: `CLAUDE.md`, plan or ledger, test command, `git remote get-url origin`, the work the
   user named. What the files answer is not asked.
2. Ask what they leave open, each with a recommended option built from what was read: what a task is and where the
   list lives; the kinds of work and their steps; where output goes and whether it is in git; the check a task passes
   before it counts as done; which steps wait for approval; the machine's limits; pushes. Four fit one call; more go
   on a decision form.
3. Write the section from `project-section.md`, show it as text, add it to the project's `CLAUDE.md`, and commit it
   where the project is in git.

**Pushing is off by default** in a repository that is not the owner's own (an origin under the owner's account, or no
remote, is theirs): agents commit on a local branch, and nothing is pushed until the section says so. A project
without git names what stands in for commits and worktrees.

## `NEEDS guard`: the spawn guard would stop an unattended run

`hooks/subagent-guard.sh` asks once past its budget. Setup lifts it by itself when the latest message the user
typed is the `/orchestrate-a-run` command or opens with it, or they approved this same run in an earlier session.
A mention anywhere else asks. Otherwise ask how to lift it:

- **This session only (recommended):** run setup again with `--approve-spawns session`.
- **Every session on this machine:** `--approve-spawns all`; it stays until removed in CC Sessions' Guards menu.
- **Relaunch**, only where the user starts sessions with a plain `claude`:
  `cd <root> && CLAUDE_SUBAGENT_GUARD_BYPASS=1 claude --resume <id>`, for a separate terminal. Never a `clo` line.

The flag is passed only for the option the user picked.

## `NEEDS run`: a session that is gone left the run unfinished

A new title never joins it. Say which run it is and ask: go on with it (`setup --resume`), or end it and start the
new one (`setup --resume`, `close`, then setup with the new title).

## `NEEDS marker`: another running session holds the run

Its marker is never taken. Say which session it is and ask: continue the run there, or end that session and run setup
again here.

## Without `project-lifecycle`

Setup says so and makes `<state>/progress.md`, one line per task, rewritten at each step; pending questions go in
`decisions/pending.md` as a numbered list.

## Runs kept in a project record

Where the section names per-project runs, the state folder is the run folder (`projects/<slug>/runs/<run>/`):
`projects run <slug> --run <name>`, then setup with `--project <slug> --run-dir <folder>`. The marker is then
`~/.claude/run-markers/<session id>`, which the hook finds from any folder, so two runs in one repo never share one.
`/orchestrate-a-run resume <slug>` resumes it: `setup --root <root> --project <slug> --resume` finds the old marker by
its `project=` line. Brief parts and the push hold stay shared in `.private/`.
