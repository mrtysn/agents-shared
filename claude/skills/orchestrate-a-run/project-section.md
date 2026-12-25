# Template: a project's "Orchestrated runs" section

Copy the block below into the project's `CLAUDE.md` and fill every `<...>`. Delete a line the
project has no use for (no git, no gate, no approvals): the skill assumes nothing the section does
not name. The first two lines and the short core are the part a compaction cannot drop, because
`CLAUDE.md` loads at launch and an invoked skill's text may not survive a long run.

```markdown
## Orchestrated runs

**Before any step of a run, load the `orchestrate-a-run` skill with the Skill tool**, in a fresh,
resumed or heartbeat-woken session alike. This section holds what is specific to this project and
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
  recreates it.
- **The orchestrator does not do the tasks.** Agents do, by role (survey on haiku, build on sonnet,
  design on opus, review on a fresh fable); this session briefs, reads reports and records.
- **Push hold.** While `.private/push-hold` exists no agent pushes: it ends its turn saying it is
  held, and the orchestrator resumes it when the file is removed.
- A run starts only in a session the spawn guard will not stop: one launched with
  `CLAUDE_SUBAGENT_GUARD_BYPASS=1`, or one the user approved through the skill's setup question.

**Tasks and the ledger:** `<file>`, one row per task with its status (`<status> · <status> · ...`).
A task is picked in this order: `<rule>`.

**Kinds of work.** Each task has one kind; a kind has its steps, its approvals and its brief part.

| Kind | Steps | The user approves | Brief part |
|---|---|---|---|
| `<build>` | `<design, approval, build in pieces, review, fix round, close>` | `<the design>` | `brief-build.md` of the skill, plus `<project additions>` |
| `<research / writing / survey / ...>` | `<its steps>` | `<what>` | `<its part in .private/briefs/parts/>` |

**Approvals:** `<which steps wait on the user, and how an approval is recorded>`. An approval that
adds machinery, costs money or cannot be undone is asked by a question of its own, never in a batch; several such
questions may share one form.

**The owner test.** A choice is the user's when it (1) adds machinery (a store, service, cluster, background process or mechanism); (2) picks between behaviours a player, an operator or a client's developer would notice (a default, who may do what, what an edit or delete reaches, what is kept), where the task's text, a decision or an approved design has not picked; (3) touches law or privacy; (4) costs money, or binds a vendor, licence, price or delivery; (5) adds a feature, or drops or defers a task; (6) cannot be undone (a tag, a release, a delivery, an account); (7) changes a decision the user made, or departs from the project's written standards, in a way a user of the built thing would see. A choice about the code's insides that nobody outside it sees meets no row, even where it departs from a standard's chosen form or a design's: which clock times an internal wait, how large test code may grow, a conflict between two of the user's rules about the code's shape, how far an answer about the code's shape reaches where taking it literally would break something users rely on. The orchestrator decides it on the recommended answer and lists it as a notice. In doubt on rows 1, 3, 4, 6 or 7, the row is met; in doubt on 2 or 5, the work goes on with the recommended answer and that one choice goes on the form. Each design ends with an "Owner test" table, one line per row, met or not with its reason: no row met, the orchestrator approves it and the build starts; a row met, only that row is asked, and nothing is built before the answer. The task's reviewer checks the table against the diff; a missed row is a must-fix that goes on the form. Everything else is the orchestrator's: recorded as an agent decision and listed on the next form as a notice line, never a question. A task that adds machinery is still approved by a question of its own.

Provenance: Dec 6 2026, a long build run: of 50 decision forms (238 questions), every design was approved as written and 2 of 75 yes/no gate questions changed an outcome, while 26% of open points inside designs got a different answer (behaviour, licensing, delivery, cost, privacy). The user: "do you really need me for these approvals? isnt orchestrator session supposed to take care of such simple decisions". Dec 18 2026, a game-backend run: three forms asked about the code's insides (an internal wait's clock, test-code size, how far a "same failure, same answer" rule reaches) because row 7 was read as any departure from a standard; the user refused to answer them and said they should never have been asked.

**The gate:** `<command> <paths>` before each commit, on the tree it commits; it runs `<what>`.
Exit `<n>` means a check cannot run on this machine: the work waits and the user is asked. The
close run: `<command>`. (Delete when the project has none, and say what checks work instead.)

**Machine limits:** at most `<n>` builds at once; `<heavy commands>` run alone; `<test parallelism
flag>`. No agent searches outside the repository and its scratch folder.

**Git:** `<in git or not>`. Pushes are `<on, to origin on main / off>`: off in any repository whose
origin is not the owner's own account (the commit rule's test), on only where this line says so.

**Only the orchestrator edits:** `<ledger>`, `<decisions file>`, `<standards>`, `<files rendered from
them>`, `.private/`.

**State folder:** `.private/`, gitignored (the run-active hook looks for `.private/run-active`; a project that keeps runs per project names that in its section, see the skill's step 2):
`run-active` (marker: `session=<id>`), `session-log.md`, `complaints.md`, `decisions/pending.json`, `briefs/parts/`,
`live-progress/`, `push-hold`.

**Decisions** are recorded in `<file>`, each marked user or agent, with its source.

**Models:** `<only where they differ from the skill's table>`.

**Every brief also carries:** `<commit message format, generated files, docs a change must update>`.
```

## Filling it

- Read the project's own files first (its `CLAUDE.md`, plan, test command, `.gitignore`,
  `git remote get-url origin`). What they answer is not asked; every `<...>` they leave open is
  asked of the user with a recommended value, never filled by guess (the skill, step 0).
- Keep the core as written. It is short on purpose: it is what a session must know before it has
  loaded anything else.
- The state folder is `.private/` and not configurable for a repo run: the hook looks for `.private/run-active`, or for the session's own marker `~/.claude/run-markers/<session-id>` when the section names per-project runs.
  `git check-ignore .private/` must succeed; if it does not, add it to `.gitignore`.
