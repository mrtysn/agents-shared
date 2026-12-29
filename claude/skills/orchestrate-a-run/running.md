# Running: who does what, briefs, learning

Read once, before the first brief.

## Roles

| Role | Model | Brief |
|---|---|---|
| Survey, catalogue, read-only report | haiku, or `Explore` | `Explore` skips CLAUDE.md and the rules: the brief carries what they would have said |
| Build, fix, a page or text from a finished spec | sonnet | one or two pieces per agent, each finished and recorded before the next |
| Design, plan, judgment across the work | opus | writes the design; nothing is built before it is approved where the kind says so |
| Review | fable, fresh, in its own copy of the tree where there is one | the task's text, the design, the standards, the range of changes, the check results; never the builder's summary. The same reviewer checks the fixes, resumed by message |

Sizes follow `docs/size-subagents-to-the-task.md`, printed at the first spawn. The project's section may change the
table.

**A brief is assembled, never retyped:** the task's text quoted; the design's path with the sections the piece needs;
the project's rules file; `<state>/briefs/parts/common.md`; the kind's part; the files the agent may not edit; its own
`progress-write` line; a report of about 250 words. Setup fills the slots of `common.md` it can and lists the rest:
those filled once before the first brief, the per-brief ones in each brief's text. A brief for work that opens
windows carries the window rules.

## Progress and the log

- One item per task, counted in steps (one you add takes `--stall-after 7200 --stale-after 7200`). Move it at every step written into the log (`--step-state`, `--note` naming what
  runs now); an item ends with `--state done`. Added work goes in with `--stage "<what was added>"`. `--finished` is
  written by `close` alone, since it stops the server.
- Send log and progress writes in a message of their own after an Agent or Write call: a Bash call batched with one
  gets no auto-mode verdict and has to be sent again.
- A condition only the user can lift (a VPN, a device, an account) holds only the checks and pushes; pieces, reviews and
  designs go on, up to the build limit. Make the check tolerate it where that is possible, before asking.
- An answered form's file is kept and `pending.json` starts again. A call that may prompt waits for the next step that
  does not need it, and is noted in the log.

## Learning, at every task's close

- **Complaints.** Each report ends with at most two; add up to two of your own. One row each in `<state>/complaints.md`:
  date, task, what happened, how to reproduce it, cost in counts, state. The same one again raises its count.
- **Read the open rows before the next brief, costliest first.** A brief part, the section or this skill is corrected at
  once. A fix to a tool becomes the first commit of the next builder's brief. A large one, or one the owner test names,
  goes on the form. A row closes with the commit or line that fixed it, or `dropped` with its reason.
- **The log entry closes** with the clock time at start and close, and the number of agents, commits and test rounds. A
  task that passes the cap its brief set is a complaint, with the cause.
- **At the run's close**, one complaint still open is recorded with `record-unfixed-trip`; lessons go through
  /learn-from-finished-process: true of any run, into this skill; about the project, into its section.

## Loops that test and fix

- **The person sees it early:** the first usable version goes to the user before polish, packaging or a full review.
- **The way out is written before the first round, in counts, with a cap**; a bar you chose is logged as your decision.
  Once most testers pass, the user gets the build and at most one fix round follows.
- **After two rounds that miss, no third list of patches:** name the one cause the misses share and change that.
