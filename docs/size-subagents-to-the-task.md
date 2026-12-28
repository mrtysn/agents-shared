# Size sub-agents to the task

> **This file is in `docs/`, not `claude/rules/`, on purpose.** It is no longer loaded
> into every session. `hooks/require-subagent-sizing.sh` reads the table under
> "## Pick by the work" and prints it on a session's first `Agent` call, and again on
> any call that sets no `model`. Keep that table's shape: the hook parses it.

**Every `Agent` call sets `model`, and `effort` for every row below except the last.**
Omitting them runs the sub-agent at the parent's size, which spends tokens the task
does not need. Token efficiency is a hard constraint, not a preference. The hook
`hooks/require-subagent-sizing.sh` refuses a call with no `model` and fills in the
row's `effort` when it is missing, and refuses once an `opus` or `fable` spawn (a full
model id containing either counts) whose description opens with a build verb (Build, Fix,
Implement, Offload, ...) because that is the sonnet row: re-issuing the call unchanged
passes, and on a session's first call the one refusal carries both reasons. `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`
in settings catches a spawn that reaches the tool another way, but is only a default: an
explicit `model` on the call overrides it.

## Pick by the work

| The sub-agent does | `model` | `effort` |
|---|---|---|
| Read-only work: a search or survey of more than about five tool calls, cataloguing, a report from files already named; a search or survey goes as `subagent_type: Explore`, which starts at ~19k context instead of ~52–60k. A survey that must save what it fetches in order to look at it (icons, images, PDFs) is not Explore, which refuses to write: it goes as `general-purpose` on `sonnet`, medium | `haiku` | low |
| Any other read-only task on files, git or `gh`: a review, an audit, a report on named files. It goes as `subagent_type: read-only-reviewer`, which keeps every rule and CLAUDE.md and starts at ~32k instead of ~55k; one that needs a connector, the web, a skill or a file written stays `general-purpose` | by difficulty: `haiku`, `sonnet`, `opus` or `fable` | low, medium, omit, omit |
| Ordinary implementation, mechanical edits, formatting, a page from a finished spec (and, as a `read-only-reviewer`, a review of a diff under about 200 changed lines) | `sonnet` | medium; high for a bug fix or where edge cases matter |
| Design, review of a larger change, judgment across a codebase or between options | `opus` (`fable` only for the hardest cross-codebase judgment) | omit |

Explore skips CLAUDE.md and the global rules (it keeps the skill list), so a brief for it
carries anything those would have said. It reads excerpts rather than whole files, so a
review or a report on named files goes to `read-only-reviewer` (`claude/agents/`), whose tools are Bash and Read
only. The hook refuses, once, a `general-purpose` spawn whose brief says it is read-only and names no connector.

`low` is Anthropic's level for work a human checks step by step; a sub-agent's edits
are not checked mid-run, so edits never go in the haiku row. `medium` is the model
default on Sonnet; `high` is their level for fixing a bug in an existing codebase.

An omitted `effort` resolves for the sub-agent's own model, not the parent's: an
`opus` spawn with no effort from a Fable session at high ran at medium (verified
2026-10-12 from the sub-agent transcript, which records model and effort per request).
Every model is pinned to medium in settings, so "omit" means medium.

Where a task could sit in two rows and its difficulty is a genuine unknown, start in
the lower row: its report is the evidence that settles it, and you move up only if the
report falls short. A task you can already tell is hard goes straight to the higher
row. `fork` ignores `model` and `effort`: use it only when the task needs this
session's full context.

## Keep it small while it runs

- **Size, not time, is the cost.** A sub-agent pays its whole context on every request, and again in full at the cache-write price when it wakes after more than 5 minutes idle: sub-agents cache for 5 minutes.
- **Long-running is fine while small.** A watcher or poller under ~100k context may wait as long as the job takes.
- **Above ~100k, do not idle.** Poll a running job at most every 4 minutes, or hand back with the job id and let a fresh agent pick up the result.
- **Hand back past ~200k.** Finish the current step and return a report a fresh agent can continue from.
- **Past ~300k, only with a reason.** Continue only when close to the end of a diagnosis a report would lose, and say so in the report.

## Do not spawn at all

A lookup or edit of up to about five tool calls is done in this session. A sub-agent
costs a brief, a report and a context of its own.

## What goes in the brief

- **This sizing table, the size limits above and the report cap below**, copied in, so
  the sub-agent keeps itself small and its own spawns are sized too.
- **A word cap on the report** (about 250 words) and a request for conclusions, not
  file dumps. A report is read once and then discarded.
- **An instruction to stop what it started**: a `Monitor` it arms is stopped with `TaskStop`
  before it hands back. A monitor outlives the sub-agent and keeps the session from closing
  cleanly until its timeout (up to 30 minutes).
- **Where any file it produces goes**, per
  [decide file location and format by reader](on-demand/decide-file-location-and-format-by-reader.md).
  An Explore agent is read-only and refuses to write a file even through Bash, so its brief
  asks for findings in the report and the parent saves them (2026-11-10: two of three
  Explore surveys briefed to write a scratch file handed back unwritten).
- **An agent spawned with `isolation: worktree` can write only inside its worktree**: have it write its
  report there and name the path, or return it as text.
- **Shell commands that name their inputs**: every `grep` or `cat` gets a file operand or
  `< /dev/null`, and a variable that may be unset is not used as one. A `grep` with no file
  waits on stdin forever, the call passes the 2-minute limit and moves to the background, and
  the harness holds the agent's handback while that command lives (2026-11-17: a survey
  agent's report went undelivered for over an hour).

- **A sub-agent spawned to lead a decision is briefed with whose direction each part is.** When
  it is spawned to make a call (a design, wording, a review, an opinion), the brief holds:
  - the user's words about the work from the whole session, quoted, rejections included;
  - direction the user gave, or asked this session to pass on, quoted and marked as theirs;
  - the repo's rules by pointer (its `CLAUDE.md`, its design doc), never restated or selected;
  - each fact with its source, or marked unverified;
  - an artifact by its path and what it is (a banner, a card, a page), never by what this session
    takes it to mean to the user (settled, final, the identity, the starting point); such a word goes
    in only as the user's own, quoted;
  - the repo root and the artifacts at issue, not a reading list chosen by this session;
  - the operating limits: where files go, what it may not change, window and sizing rules.

  This session's own ideas, examples, option counts and style words stay out unless the user
  says to put them in; they go to the sub-agent after its first proposals, as a second round. A
  choice the user's words leave open is the sub-agent's to make or the user's to answer, never
  filled in here. `hooks/nudge-named-skills-and-stale-shells.sh` points at this bullet when a
  typed prompt asks for a sub-agent.

**A completion notice that says the agent is "waiting on its own background work", with no
report, means a stuck child.** The report is usually already in the agent's transcript: read it
with `scripts/extract-session-text.py <session>/subagents/agent-<id>.jsonl --subagents`
(the scratchpad's `tasks/<id>.output` links to that file), find the child with
`ps -eo pid,ppid,etime,stat,command`, and stop its task with `TaskStop`; the held report is then
delivered.

## Provenance

Week of 2026-10-12, measured with `scripts/report-token-use.py`: in asset-pipeline's heaviest
session, 1,772 sub-agent requests ran on `opus` at about 290k context for tasks described
"Build GNM hand-puppet body", "Fix brow motion and sheet framing", "Offload fit work to
Steam Deck": 127M of the session's 144M weighted tokens, 16% of the week's total. The
spawns named `opus` explicitly, so the settings default did not apply and the hook, which
allowed `opus`, did not object.

Same window, measured with `report-token-use.py`'s rewrite count (2026-10-17): idle cache
rewrites were $408 of the week's $1,856 at list price. Sub-agents wrote no 1-hour cache, and
the gap before their 176 rewrites had a median of 10.1 minutes. One Opus agent ran 16.8 hours,
reached 877k context and rewrote it 78 times. Of 447 sub-agents, the 17% that passed 200k made
73% of sub-agent cache reads and the 6% past 300k made 47%; small agents that ran 40 minutes
under ~110k were cheap, so the limits are on size, not duration.

2026-10-17, `report-subagent-token-use.py`: Explore sub-agents started at 18.6–19.4k context
in asset-pipeline and notebook sessions, against 52–69k for general-purpose ones; a probe
Explore agent reported seeing the skill list but no rules and no CLAUDE.md.

2026-12-25, a headless probe in one repo: the same one-line task started at 54.7k as `general-purpose`, 25.4k as
`Explore` and 31.7k as `read-only-reviewer`, which still held the rules and the repo's CLAUDE.md. Over 14 days,
441 of 573 `general-purpose` spawns carried a read-only brief, and `Explore` was named 4 times, so the table
alone was not enough.

2026-12-17, the personal site's repo: asked to spawn a designer sub-agent armed with the user's
design skills, the parent wrote a brief carrying its own directions ("be bold", example visuals, an
option count) and a reading list that pointed at the page's particle code; the sub-agent built those,
and the user rejected all five cards. A blind review found the brief already quoted the user, so a
rule against "direction" alone would not have caught it; what steered was unattributed direction. 48
typed prompts in 30 days named a spawn or a sub-agent, so the nudge fires about 1.6 times a day.

Same day, same repo: a later brief called the owner's X banner "the owner's settled visual identity"
and "your starting point", words the owner had never used; the designer copied the banner into the
card. The status words passed as facts, so the bullet now keeps an artifact's meaning to the user out
unless quoted.

The same constraint typed by hand onto prompts, Sep–Oct 2026:

- "spawn models that use lower tokens for smaller tasks if you are to spend many tokens"
- "for smaller work, spawn sub-agents of smaller quality. use tokens efficiently. this is a hard constraint"
- "always be efficient token-wise and instruct your subagents to do the same. try to use lower complexity models when you can for subagents and effort level as well"
- "choose subagent model complexity adequately, while optimizing token use and task complexity mapping"
