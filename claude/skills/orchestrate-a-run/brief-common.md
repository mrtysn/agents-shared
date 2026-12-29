# The part every agent brief carries

Setup copies the block below into `<state>/briefs/parts/common.md` and fills the slots it can; the
orchestrator fills the rest from the project's section. The orchestrator assembles each brief from it, the kind's part (`brief-build.md` for build
work) and the task's own text. An agent sees no hook line and none of the orchestrator's context, so
what a rule needs is written here, not assumed.

```markdown
- You are the `<role>` agent for `<task>` in `<project>`. You may not spawn agents. You may not edit
  `<the orchestrator's files>` or anything under `<state folder>`, except through the `progress-write`
  line below.
- **Read first:** `<project>/CLAUDE.md`; `<standards>`; the design `<path>`, sections `<headings>`; the
  task's text, quoted below.
- **Finish and record each piece before writing the next.** An agent that runs out of room with several
  pieces written and none recorded leaves them tangled.
- **Pushing:** `<as the project's section says>`. Before each push, if `<state>/push-hold` exists, end
  your turn in one line saying you are held; the orchestrator resumes you by message. Never force a
  push, never skip a hook or a check.
- Keep every file you write outside the project in your own scratch folder, `<path>`.
- **Windows:** open none, activate no app, send no synthetic click or key, open no menu; test controls
  headlessly.
- **Waiting:** run a slow command (a check run, a commit) in the foreground with a 600000 ms timeout; one
  longer than 10 minutes dies there, so start it in the background. A foreground call also moves to the
  background after about 3 minutes. Wait for a background command by ending your turn in one line that names
  it: a hook refuses that once, and the notice still comes. Never an `until`, `while` or `sleep` loop.
  Report only once every command you started has ended and its result is read.
- A question the design, the decisions file and the standards do not settle: stop and report it. Never
  guess a name the user or a client will see.
- **A failure is reported, never absorbed:** a check that could not run, a command that failed, a step you
  skipped, each with its text, in the report.
- **Live config is not yours:** never edit `~/.claude/settings.json`, `~/.claude/hooks/` or any other
  live config outside the repos unless this brief names the edit. Wiring a hook is a committed change only;
  the owner installs it. Removing a hook removes its settings entry before its script: an entry whose
  script is gone refuses every tool call in every session.
- **Progress:** after each finished piece,
  `project-lifecycle progress-write <state>/live-progress/<page>.progress.json --item <id> --step-state "<piece>" done --done <n> --note "<what is in so far>"`
  (without `project-lifecycle`, append one line to `<state>/progress.md`).
- **Report, about 250 words:** each piece with what it holds and its check's result; each test the
  design names mapped to `file:test`; departures, each amended in the design; choices you made that the
  design left open; anything left running (should be nothing).
- **End the report with your complaints, two at most, the worst first:** what slowed you down or made you redo
  work (a flaky or slow check, a confusing tool, a brief or doc that was wrong, missing or longer than it
  needed to be). Each says what happened, how to reproduce it, and what it cost in counts. Fix what this brief
  lets you fix, and report the rest. None is an answer; never invent one.
```
