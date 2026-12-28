---
description: Run a body of work as its orchestrator: one session hands every task to subagents by role, never blocks on the user, and keeps a session log, a live progress page, a heartbeat and a pile of pending questions, so the run survives restarts, compactions and absences. Use when the user invokes /orchestrate-a-run, or says "orchestrate this", "you are the orchestrator", "run the units in turn", "keep going until it needs me", or "subagents handle the work, not you". A project's own half is its CLAUDE.md section "Orchestrated runs".
argument-hint: [what to run: a plan file, "the open units", or "resume"]
user-invocable: true
allowed-tools: Agent, SendMessage, TaskStop, Bash, Read, Glob, Grep, Edit, Write, Skill, AskUserQuestion, CronCreate, CronList, CronDelete, PushNotification
---

This session becomes the run's orchestrator. It does not do the tasks: it picks the next one,
briefs an agent for it, reads the report, checks, records and moves on, until nothing is left
that does not wait on the user.

**Run for this session:** $ARGUMENTS

Empty means the work the user named just before. `resume` means the run recorded in the session
log. Nothing here assumes git, a gate or a design-build-review cycle: the project's section says
which of them the project has, and what is not named there does not exist.

## 0. The project's half

Read the project's `CLAUDE.md`, section "Orchestrated runs". It names what a task is and where
the list of tasks (the ledger) lives, the kinds of work and each kind's steps, the approvals, the
gate before a commit, the machine's limits, the files only the orchestrator edits, and the state
folder. **It wins over every default below.** It also holds the short core that must survive a
compaction, so it is the first thing a fresh, resumed or heartbeat-woken session reads.

**No such section: set the project up with the user before anything else.** A run invoked where it
is not configured never stops with instructions and never guesses a configuration: it asks.

1. Read what the project shows: its `CLAUDE.md`, plan or ledger, test command, `.gitignore`,
   `git remote get-url origin`, and the work the user named. What the files answer is not asked.
2. Ask every decision they leave open with AskUserQuestion, each with a recommended option built
   from what was read: what a task is and where the list of tasks lives; the kinds of work and
   their steps; where output goes and whether it is in git; the check a task passes before it
   counts as done; which steps wait for the user's approval; the machine's limits; pushes. Four
   questions fit one call; more go on a decision form (/new-html-page).
3. Write the section from `project-section.md` beside this skill with the answers, show it as
   text, and add it to the project's `CLAUDE.md`, committed where the project is in git.

The same holds for every other missing piece of setup (the spawn guard and the state folder,
step 1): ask, then do what was picked. The user is present when they start a run and no run is
marked active yet, so these are the questions that may hold the turn. The session is launched from
the project root, so that file loads at start.

## 1. Set up the run

Once per run. On `resume`, check each step and skip what exists.

1. **The spawn guard comes first.** An unattended run must meet no permission prompt, and the
   guard (`hooks/subagent-guard.sh`) asks once, past its spawn budget. Check:

       g="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/subagent-guard"
       printenv CLAUDE_SUBAGENT_GUARD_BYPASS; ls "$g/bypass-all-sessions" "$g/sessions/<this session's id>.asked"

   The id is `$CLAUDE_CODE_SESSION_ID` (the scratchpad path no longer carries it). The variable `1`, or either file: the guard will not
   ask. None of them, and **the user typed `/orchestrate-a-run` themselves** (their message carries
   the command, `<command-name>/orchestrate-a-run</command-name>`): that command is the approval
   the guard asks for. Create `$g/sessions/$CLAUDE_CODE_SESSION_ID.asked` (`mkdir -p` its folder), the one file the
   guard reads for a session and the one CC Sessions' per-session switch makes, say in one line
   that this session's spawn guard is approved, and go on. No question.

   **A restart of a run already under way is not asked.** When the state folder's `run-active` (or a project
   run's marker) names an earlier session id and that id has a mark in `$g/sessions/`, the user approved
   this run there: create this id's mark, rewrite the marker, say so in one line, and go on. A question
   here leaves the whole run idle, since the question hook sends it to a form and each heartbeat only
   repeats the wait (Dec 17 2026: a restart's approval sat 3 h 15 min on a form with the run idle).

   None of them, and the skill was loaded any other way (by an agent on a phrase, by a heartbeat
   in a session with no mark): **start nothing, and ask** with AskUserQuestion how to lift it:

   - **This session only (recommended):** create `$g/sessions/<id>.asked`, the mark the guard
     itself leaves once its ask is approved. No relaunch; a resume of this session keeps it.
   - **Relaunch:** only where the user starts sessions with a plain `claude`: give
     `cd <the project root> && CLAUDE_SUBAGENT_GUARD_BYPASS=1 claude --resume <id>` for a separate
     terminal, then `/orchestrate-a-run <the same argument>` there. Never a `clo` line with flags
     or a variable in front: the user drives clo through its menus, which have no choice for this.
   - **Every session on this machine:** create `$g/bypass-all-sessions`, the file CC Sessions'
     Guards menu makes; say that it stays until removed there or by hand.

   Write a file only for the option the user picked, and check again before going on.
2. **State folder: `<project root>/.private/`.** The run-active hook looks there, so the name is
   fixed. `git check-ignore .private/` must succeed. If it does not, add `.private/` to the
   project's `.gitignore` and say so; where the project cannot be edited that way, stop and say
   so. Never the scratchpad, which a reboot clears. It holds:
   - `run-active`: the marker, first line `session=<this session's id>`, second the date; `resume`
     rewrites it. A crashed run leaves it behind, so the hook refuses only when work is also pending.
   - `session-log.md`, `complaints.md`, `decisions/pending.json`, `briefs/parts/`, `live-progress/`, `push-hold`.
   **Per-project runs.** Where the project's section names them, the state folder is the run folder
   (`projects/<slug>/runs/<run>/`: `ledger.md`, `session-log.md`, `decisions/`, `live-progress/`), and the marker
   is `~/.claude/run-markers/$CLAUDE_CODE_SESSION_ID` (the id the hook reads from its payload; lines `project=<slug>`, `run=<the run folder's path>`) in place of
   `run-active`. It is written at setup (step 7), rewritten with the new session's id on resume (find the old marker by its `project=<slug>` line, reuse its
   `run=` name, call `projects run <slug> --run <name>`, write the new marker, remove the old one) and deleted at
   close. A marker with no `run=` line is malformed: the hook ignores it with one stderr line. The hook finds it from any working folder, so two runs in one repo never share a
   marker. Brief parts and the push hold stay shared. `/orchestrate-a-run resume <slug>` resumes that project's run,
   and the heartbeat prompt carries the run folder.
3. **Session log,** `session-log.md`: one entry per task, headed `### <date> · <task> · <status>`,
   with its range of changes, the choices made, every `Stopped for the user:` line and the results.
   A resumed session, the heartbeat and a compacted context continue from this file, never from a summary.
4. **Live progress page:** `project-lifecycle page-new --mode progress` in `live-progress/`, served
   with `project-lifecycle progress-serve --until-finished` as a background command. Give the user
   its `127.0.0.1` address once.
   - One item per task, counted in steps (`--unit steps`): its pieces, then whatever checks the
     kind of work has (`--step`).
   - Move the item at every step written into the log (`--done`, `--step-state`, `--note` naming
     what runs now). An item ends with `--state done`; `--finished` marks the whole run finished and
     stops `progress-serve`, so it is written only at the close. Work added later goes in with `--stage "<what was added>"`. Stall and stale
     limits are longer than the longest gate.
   - **Without `project-lifecycle`** (`command -v` finds nothing): say so once, and keep
     `progress.md` in the state folder, one line per task rewritten at each step; the pending
     questions go in `decisions/pending.md` as a numbered list. Nothing is dropped silently.
5. **Heartbeat.** The session's cron dies with the session. `CronList` first, so a resumed run never
   adds a second; then one recurring `CronCreate` about every 25 minutes, renewed before it expires,
   with the prompt below.
6. **Brief parts** in `briefs/parts/`: `common.md` from `brief-common.md` beside this skill with its
   slots filled, and per kind of work its part (`brief-build.md` for build work). A brief is assembled
   from the parts, never retyped.
7. **Marker, last:** write `run-active` (a project run: the session's marker in `~/.claude/run-markers/`) once 1 to 6 hold.

The heartbeat's prompt:

    Orchestrator heartbeat for the run in <project root>. First load the orchestrate-a-run skill with the
    Skill tool. Then do only this, quietly:
    1) Run `~/.claude/skills/orchestrate-a-run/check-run-power.zsh <state>`. Send any line it prints
       as a PushNotification.
    2) Read how long each running command of this run has been going (`ps -ax -o pid,etime,command`). One
       past twice its usual time is stuck until shown otherwise: find what it waits for, stop it, and tell
       its agent why. Otherwise, if an agent or command of this run is running, or the run's next step waits on the user, end the
       turn with only what the run waits on, in a few words. When it waits on the user, those words are the
       question itself (what is asked, the options, the recommended one) or the open form's link, never
       "held for the owner" or a pointer to an earlier message, which has scrolled away.
    3) Otherwise the run has stalled: continue it per /orchestrate-a-run resume from the last entry in
       <state>/session-log.md. Never ask a question: put it on the pending form.

## 2. The loop

Pick the next task in the section's order (default: one already in progress, then the first ready
task whose blockers are done). For each: set its status in the ledger, record that on its own where
the project is in git, open its log entry, move its progress item, then run its kind's steps from the
section. Never ask whether to continue between tasks or steps.

### Who does the work

**This session does not do the tasks.** It reads reports, check records and test summaries, not
source, unless a review fails. A side request that arrives mid-run (a page to restyle, a survey
another session asks for) goes to an agent too; this session's own turns stay on the run. Agents
are one level deep: an agent never spawns another.

| Role | Model | Brief |
|---|---|---|
| Survey, catalogue, read-only report | haiku, or `Explore` | `Explore` skips CLAUDE.md and the rules: the brief carries what they would have said |
| Build, fix, a page or text from a finished spec | sonnet | one or two pieces per agent, each finished and recorded before the next is written |
| Design, plan, judgment across the work | opus | writes the design; nothing is built before it is approved where the kind says so |
| Review | fable, fresh, in its own copy of the tree where there is one | the task's text, the design, the standards, the range of changes and the check results; never the builder's summary. The same reviewer checks the fixes, resumed by message |

Sizes follow `docs/size-subagents-to-the-task.md`, which `hooks/require-subagent-sizing.sh` prints at
the first spawn. A project's section may change the table.

**Every brief** is assembled from the parts: the task's text quoted; the design's path with the sections
the piece needs named; the project's rules file; `common.md`; the kind's part; the files the agent may not
edit; its own `progress-write` line, the one exception to a ban on the state folder; a report of about 250
words. A brief for work that opens windows carries the window rules, since a subagent sees no hook line.

**It answers its agents' questions itself** from the designs, the decisions file and the standards,
records each answer with the question quoted, and records an engineering choice as an agent decision.
Only a choice none of those settle goes to the user.

### Keep the machine busy

- While a task waits (on the user, a check, a review), start the next one that does not depend on it.
  Documents-only agents run beside builds, on files no other agent writes.
- A condition only the user can lift that blocks the checks (a VPN, a device, an account) holds only the checks
  and pushes: the next pieces, reviews and designs are still written, up to the build limit. Fix the check so it
  tolerates the condition where it can, before asking the user to change their setup.
- Send the log and progress writes in a message of their own after spawning an agent or writing a file: a
  Bash call batched with an Agent or Write call gets no auto-mode verdict and has to be sent again.
- The files the section reserves to the orchestrator (ledger, decisions, standards, the log) are edited by
  this session alone, in the main tree, and recorded at once.
- `build-runs.md` beside this skill has the rest for build work: design waves, the number of builds at
  once, worktrees, the push protocol and the **push hold** (`<state>/push-hold`, a file the briefs name),
  reviews and the fix-round stop rule. A project that names no gate does not use it.
- **Pushing is off by default** in a repository that is not the owner's own, by the commit rule's own test
  (`claude/rules/commit-atomically-as-you-build.md`: an origin under the owner's account, or no remote).
  There, agents commit locally on a branch, and nothing is pushed until the section says so and the user
  has agreed. A project that is not a git repository has no commits or worktrees; its section names what
  stands in for them.

### Never block on the user

The user's instruction: do not get blocked by asking questions; pile them up in a form until it is
crucial for them to weigh in.

- **No AskUserQuestion, and no command that may raise a permission prompt, while the run has work or an
  agent runs.** Either holds the turn until the user answers, and nothing moves the run meanwhile: no
  agent's notice and no heartbeat. `hooks/refuse-question-while-run-has-work.sh` refuses the question
  while `.private/run-active` or this session's run marker exists and this session has an agent, workflow or background shell
  pending, and names the form. A call that might prompt (a push to a public repository, a command of a
  new kind) waits for the next step that does not need it, and is noted in the log.
- Where a step needs the user, write `Stopped for the user: <question>; options <...>; recommended <...>`
  into the task's log entry, add the question to `decisions/pending.json` (a decision-form spec, per
  /new-html-page), and go on: with the recommended answer where the work can be amended afterwards (a
  design, a doc, a rule), and with other work where it cannot.
- A form is served in the background (`page-new --mode decision-form`, then `decision-wait`), so it holds no
  turn. It is opened as soon as its questions are ready, while the user is around and other work goes on, so
  answers arrive while the run still has work. Questions that arise together share one form; a later question
  goes on the next form, never held back for a pile. Opening the form is not the question hook's business: it
  is a page.
- Record each answer in the user's words: the log line answered, the decisions file, a design marked
  approved. An answered form's file is kept and the list starts again. A "go" on a recommendation is recorded as
  "go" on the recommendation, its wording marked as the orchestrator's: the recommendation's words are never quoted as
  the user's, never name the decision, and never settle a later question the user was not asked (Dec 17 2026: a "go" on
  a recommendation worded "every feature kept" was filed as the owner's own quote, two designs closed questions with it,
  and the owner had to correct the record).
- Every question says what is needed, why only the user can give it, and what each answer leads to.
  What the documents, vendor docs or this machine can settle is settled, not asked. A task that adds
  machinery, or that costs money or cannot be undone, is approved by a question of its own, never in a batch;
  several such questions may share one form.
  A question is written in the words of the product: what a user of the thing being built sees or does, with a
  concrete example where one helps. The run's process words (park, trigger, seam, piece, the approval test's
  rows) are never used on a form.
  What reaches the user at all is decided by the owner test in `project-section.md` (Approvals): a
  choice that meets none of its rows is the orchestrator's, recorded and listed as a notice, never asked.
- A failure is never silent: a check that cannot run, an agent that handed back unfinished, a push that
  was refused, a hook that stopped a step: each goes into the log entry and, where it needs the user, onto
  the form. A step is never recorded as done on a report alone; its check record or result is read.

### Learn while the run goes

At every task's close, before the next brief is written, never only at the end of the run:

- **Complaints.** Every agent's report ends with at most two (`brief-common.md` asks for them); the
  orchestrator adds up to two of its own. Each goes into `<state>/complaints.md` as one row: date, task, what
  happened, how to reproduce it, what it cost in counts (reruns, rounds, commits), state. The same complaint
  again raises the row's count instead of adding a row.
- **Read the open rows at each close, most repeated and costliest first.** A brief part, the project's section or
  this skill is corrected at once. A fix to a tool or a check becomes the first commit of the next builder's brief,
  through that repo's own checks. A fix that is large, changes behaviour others rely on, or meets a row of the owner
  test goes on the pending form. A row closes only with the commit or line that fixed it, or `dropped` with its reason.
- **Close entry.** The log entry carries the clock time at start and close, and the number of agents, commits and
  test rounds. A brief sets a cap on commits or rounds; a task that passes its cap is a complaint, with the cause.

### Loops that test and fix

- **The person sees it early.** The first version that can be used goes to the user before polish, packaging or a full
  review; what they find first is not known before.
- **The way out is written before the first round, in counts, with a cap**, and a bar the orchestrator chose is
  logged as its own decision. Once most testers pass, the user gets the build and at most one fix round
  follows; one tester's half-missed point never holds it back.
- **After two rounds that miss, no third list of patches:** name the one cause the misses share and change that.

### Waiting

On completion notices only. Never a `while`, `until` or `sleep` loop, in this session or in a brief.
With nothing else to do, end the turn in one line naming what the run waits on; the notice or the
heartbeat wakes it. An agent hands back only once every command it started has ended
(`hooks/refuse-subagent-handback-with-running-commands.py`).

## 3. Taking the role, resuming, answering

- **Take the role:** `/orchestrate-a-run <plan>`. Read the section, run step 1, then step 2.
- **Resume:** `/orchestrate-a-run resume`, in the same session, a resumed one, or one the heartbeat woke.
  `CronList` first and recreate the heartbeat if it is gone; rewrite `run-active` (a project run: its marker, see step 2) with this session's id;
  read the last entries of `session-log.md`; list what is running (worktrees where there is git, this
  session's background shells, agents the log says were started and did not report); then go on from the
  first task not recorded as finished.
- **A status question** gets a few lines: what runs now, what waits on the user, the progress page's address.
  A question about the run is answered and does not stop it. A heartbeat that finds the run moving says only
  what it waits on. A question that stops the whole run (its scope, its direction) goes on a form like any
  other, and every later line that names the wait carries the question or the form's link: asked once in
  prose mid-turn, it scrolled off the owner's screen while each heartbeat said only "held for the owner"
  (Dec 16 2026: "that question was not visible for me").

## 4. Close

When every task is done or waits on the user: the final checks the section names, every log entry closed,
each worktree removed, the heartbeat removed with `CronDelete`, **`.private/run-active` (a project run: its `~/.claude/run-markers/<session-id>`) deleted**, then the
pending form opened if it holds questions. The close states what still runs and when each ends.

**The progress page is frozen at the close**: `project-lifecycle progress-freeze <state>/live-progress/<page>.html
--out <file>` writes one self-contained copy, state embedded and images inlined, that opens from disk once the
server has stopped. The file goes where the section says, else `<state>/live-progress/<date>-<run>-frozen.html`;
the close names its path. A task that comes back after the close freezes it again over the same file.

The close names how many complaints are open and what was changed because of the closed ones; one still open is recorded with `record-unfixed-trip`, since the run's own file is not read again. Lessons from the run go through /learn-from-finished-process. A lesson true of any run goes into this
skill; one about the project goes into its "Orchestrated runs" section.

Provenance: Dec 5 2026, a long build run one session orchestrated. The mode had been written only into that
project's `CLAUDE.md`, so a session in another project started without it. The owner: "i like this work mode
operation", and wanted "a persistent way to maintain such a workflow in my future runs in this project and in
many other projects not necessarily game dev". On questions: "dont get blocked by asking me questions. pile
them up in a form until its crucial for me to weigh in". On enforcement: "as long as none of these fail
silently".

Dec 10 2026, a game-backend run: a run sat idle for most of a day because eleven designs' questions waited for
one pile at the end; one reconcile pass over the whole set made even the first design wait for the last; the
owner asked "what are these VERBS" and "i dont know your jargon" about questions written in the run's process
words; and one form page per unit opened nine browser tabs at once.

Dec 5 2026, a repo with no section: the skill stopped at the spawn guard with a plain `claude` relaunch
line, which the owner's launcher (`clo`, inside tmux) did not carry. The owner: "the orchestrate a run
skill should ask to set itself up (and ask user to make decisions) if it not already configureed when it
is rune".

Dec 25 2026, a run of small games: one took 47 commits because its bar for passing was the orchestrator's own and
the owner saw no build while it was chased, and because four lists of patches came before the shared cause was
named; the next, built in one pass, took two commits. No lessons step had run in three runs, since it stood only at
the close. The owner asked for improvement that carries over from round to round, and for agents that complain.
