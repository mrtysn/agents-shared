---
description: Decide whether this session is safe to close, and make it so: stop what it left running, commit its finished work, write down what remains so a fresh session can go on, then give one verdict line. Use when the user asks "is it safe to close", "can I close this session", "closing time", "did you leave handoffs", "can a fresh session pick this up", "why do you have N shells running", or says they are about to leave or go.
argument-hint: [optional scope, e.g. "just the shells"]
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, Glob, Grep, Agent, ListAgents, TaskStop, ScheduleWakeup
---

The user is about to close this session. When you are done, nothing it started is running, nothing it did is lost, and
the reply says so.

**Scope for this run:** $ARGUMENTS

Empty: everything.

## 1. Facts

Run `"$AGENTS_SHARED/scripts/collect-session-facts.py"` (`--changed` when it already ran in this session). Add what it
cannot see: a process this conversation started with `nohup`, `open`, `docker run`, `tmux` or `launchctl`. What it
reports as `not checked:` is yours to check by hand.

**Close check clear (so no `git:` lines), nothing like that alive, nothing open or all of it written down in a file you
can name:** go straight to the verdict.

## 2. Running

For each process, agent, loop or wakeup of this session, and nothing else (never another session's, nor the user's own
apps):

- Does stopping it lose something a rerun cannot bring back (typed input, a half-written result)? Look at its saved copy.
  If so, or if its result is still needed, it is a blocker.
- Otherwise stop it as the script's hint says, with literal pids, and run the script again: it must be gone.
- One the user asked in so many words to keep is left and named. A background shell cannot be kept: the session's end
  kills it, so that is a blocker.

## 3. What remains

Take the list of the last recap when there is one, and correct it. Otherwise list what is unfinished: agreed work, a
defect you found and left, decisions that wait on the user, steps of theirs your work waits on, a stopped process they
will want back. An offer they did not pick and what they set aside are not items. A trip not fixed at its source goes
to `record-unfixed-trip`.

Each item must be in a file a fresh session reads: the repo's plan, TODO or `CLAUDE.md`, else a handoff file (Markdown,
in the repo the work belongs to). Write what is missing: what it is, where it stands, its next step, any value or
restart command that exists nowhere else, a trap the code does not show, an approach that failed. For a multi-step
process also this session's id and where its record is. Commit and push it where the repo is tracked; a notebook file
stays local. Not how the session got there, and no claim nobody checked. A handoff of this session whose items are all
closed is deleted, if nobody changed it since. Nothing remains: write nothing.

**Task Board**, only when `~/.config/task-board/config.json` exists and its `session_folder` is the working directory or
a repo this session edited: read `$AGENTS_SHARED/claude/skills/closing-time/task-board.md` and follow it.

**Only when you wrote or changed such a file in this run**, have it read cold: one `read-only-reviewer` agent
(`general-purpose` if that type is not listed), `model: haiku`, `effort: low`, given only the file paths and "From these
files alone, what is the next step, what is already done, and what would you need that is not written down?", at most
150 words. Fix what is really missing, once.

## 4. Changes

Commit and push your own finished work, per the commit rule, unless the repo's `CLAUDE.md` says to ask. What the
script marks maybe another session's is yours only if this conversation shows you made it; else leave it alone: not
listed, not committed, not pushed, and it does not stop the verdict. Work left uncommitted on purpose gets one line in
the reply, and a line in that repo's `CLAUDE.md` or TODO only when a later session would otherwise revert or commit
it. Then run the script again (`--changed`): the verdict reads that run.

## Verdict

`Safe to close.` when the script's close check is clear, nothing started another way is alive except what the user
keeps, nothing running is still needed, and every open item is in a file. Work you left uncommitted or unpushed on
purpose, and a row you judged another session's, as step 4 says, do not count against the close check. Otherwise
`Not yet:`. The conditions decide, not judgment.

- **Safe, nothing open:** `Nothing left: <what the session delivered>. Safe to close.`, with nothing above it but what you
  stopped, committed or wrote, when you did any.
- **Safe, something open:** first line `Safe to close.` and the file's absolute path; one line per open item with its next
  step; then the closing line `Done: <what>. Open: <items>. Safe to close.`
- **Not yet:** each blocker with its next step. A blocker that needs a decision is asked with AskUserQuestion.

Say what you stopped (and how to start it again), committed or wrote only when you did. Never list what was not there.
A dated step of the user's: `Yours by <date>: <step>, recorded in <file>.` Never close the session yourself.
