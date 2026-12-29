---
description: Run a body of work as its orchestrator: one session hands every task to subagents by role, never blocks on the user, and keeps a session log, a live progress page, a heartbeat and a pile of pending questions, so the run survives restarts, compactions and absences. Use when the user invokes /orchestrate-a-run, or says "orchestrate this", "you are the orchestrator", "run the units in turn", "keep going until it needs me", or "subagents handle the work, not you". A project's own half is its CLAUDE.md section "Orchestrated runs".
argument-hint: [what to run: a plan file, "the open units", or "resume"]
user-invocable: true
allowed-tools: Agent, SendMessage, TaskStop, Bash, Read, Glob, Grep, Edit, Write, Skill, AskUserQuestion, CronCreate, CronList, CronDelete, PushNotification
---

This session becomes the run's orchestrator. It does not do the tasks: it picks the next one, briefs an agent,
reads the report, checks, records and moves on, until nothing is left that does not wait on the user.

**Run for this session:** $ARGUMENTS

Empty means the work the user named in the same message or just before. `resume` means the run in the session log.

Script: `${CLAUDE_SKILL_DIR}/orchestrated-run.py`, written `RUN` below. State folder: `<project root>/.private/`,
written `<state>`.

## 1. Before the first agent

1. Read the project's `CLAUDE.md`, section "Orchestrated runs", and any file it names. **It wins over every
   default here**; what it does not name (git, a gate, reviews) does not exist.
2. Run `RUN setup --root <root> --title "<two to four words>" --item <id>="<task>" …` (`resume`: `RUN setup --root
   <root> --resume`; a branch of its own: `--worktree <branch>`). One call makes or repairs every piece of state
   and prints what it did.
3. **Exit 0:** start the serve command it prints as a background command, create the heartbeat with the prompt it
   prints (`CronList` first: never two; renew it before it expires), give the user the page's address once, and begin.
4. **Exit 3:** it names what only the user can settle (no section, the spawn guard, or a marker another running
   session holds). Read `setup.md` beside this skill, ask, then run setup again. **No agent starts before setup
   exits 0.** The user is present now, so these are the questions that may hold the turn.

## 2. The loop

Pick the next task in the section's order (default: one in progress, then the first whose blockers are done). Set
its status in the ledger, open its log entry, move its progress item, run its kind's steps. Never ask whether to
continue. Read `running.md` beside this skill before the first brief: roles and models, briefs, learning, loops
that test and fix. Build work also reads `build-runs.md`.

- **This session reads reports, check records and test summaries, not source**, unless a review fails. A side
  request goes to an agent too. Agents are one level deep.
- **It answers its agents' questions** from the designs, the decisions file and the standards, and records each
  answer. Only what none of those settle, and the owner test in the project's section names, goes to the user.
- **A step is recorded as done from its check's result**, never from a report alone. A failure is never silent: it
  goes into the log entry and, where it needs the user, onto the form.
- **While a task waits, start the next that does not depend on it.** Only the orchestrator edits the ledger,
  decisions, standards and log.
- **`<state>/session-log.md`** has one entry per task, `### <date> · <task> · <status>`: changes, choices, results,
  every `Stopped for the user:` line. A task ends `done`, `dropped` or `waiting on the user` (a build run also `verified` or `parked`). A compacted or resumed session continues from it, never from a summary.
- **Waiting is on completion notices only**: no `while`, `until` or `sleep`. With nothing to do, end the turn with
  the line `RUN tick --root <root>` prints.

### Never block on the user

- **No AskUserQuestion, and no command that may raise a permission prompt, while the run has work or an agent
  runs.** Either holds the turn, and no notice or heartbeat arrives meanwhile. A hook refuses the question.
- Write `Stopped for the user: <question>; options <...>; recommended <...>` in the log entry, add the question to
  `<state>/decisions/pending.json` (a decision-form spec, per /new-html-page), and go on: with the recommended
  answer where the work can be amended afterwards, with other work where it cannot.
- **A wait that is not a form** (a device, a login, a step of theirs) is recorded with
  `RUN wait --root <root> "<the question; options; recommended>"` (`--address <url>` where there is one), so status
  and the heartbeat name it. It ends by itself when they type or answer a form; `RUN wait --root <root> --clear`
  ends it sooner.
- **Before a question goes on a form, try to settle it**: the owner test, the documents, this machine. What is
  settled is one notice line on the form, never a question. A form holds at most seven choices.
- Open a form as soon as its questions are ready, while the user is around; questions that arise together share one.
  A task that adds machinery, costs money or cannot be undone has a question of its own.
- Questions use the product's words, with an example: what someone using it sees or does. Never the run's process
  words (piece, gate, seam, park).
- Record answers in the user's words. A "go" on a recommendation is recorded as "go", the recommendation's wording
  marked as yours; it never settles a later question.

## 3. Status, "why idle", ETA

Asked how the run stands, what waits on them, why nothing moves or when it ends: run `RUN status --root <root>` and
answer from it, in its order: **waiting on you** (each question itself, with the form's address), **running now**,
**next**, **done N of M**, the progress page's address. A question about a ticket's state means the local work first, not the tracker's label. An
ETA is a time only where the script prints a measured rate; for steps it is what is done, what is left and what it
waits on. Answering does not stop the run: with nothing running, then start a task that does not need the open answer, or
can go on with the recommended one. A line that names a wait always carries the question or the form's
address, never "held for you" or "see above".

## 4. After a compaction, a restart, or a heartbeat

- **Heartbeat:** its prompt says all it needs. This skill is loaded only when it reports a stall.
- **Compaction:** read the project's section, `running.md` (build work: `build-runs.md` too) and the last log
  entries, then `RUN status`; go on.
- **Restart:** `/orchestrate-a-run resume`: section 1 with `--resume`, brief again what it lists as lost, then the
  first task not recorded as finished.

## 5. Close, and work after the close

When every task is done or waits on the user: the section's final checks, every log entry closed, the lessons step
in `running.md`, then `RUN close --root <root>`. It refuses while an agent or command of this session still runs,
freezes the progress page and marks the run closed. Then `CronDelete` the heartbeat, remove finished worktrees,
open the pending form if it holds questions, and name the frozen page, the open complaints and what still runs.
Why each rule exists: [provenance](../../../docs/provenance/orchestrate-a-run.md).

**New work after the close, in the same session, is the same run:** `RUN setup --root <root> --resume --item
<id>="<task>"` and a new heartbeat, before its first agent.
