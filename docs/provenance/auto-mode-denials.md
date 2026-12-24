# Provenance: An auto-mode denial judges one command

Why [the rule](../../claude/rules/auto-mode-denials.md) exists.

2026-11-28: a session bundled a commit, a fetch and a push to agents-shared into one
command. Auto mode denied it as "Sensitive Information Leakage": the commits still carried
quotes of the user that the user had just asked to drop. The session rebuilt the commits
without them, which removed the cause, and never pushed again. A compaction summary recorded
"the user must push", and for about 20 hours every turn ended with the push under `Your
steps:`. Asked why, the session said the check "rejects pushes to a public repo from an
agent", a mechanism it had never seen. A plain push then passed on the first try. The user:
"claude i dont get it why are you not pushing this is a problem".

A blind review found no rule, doc or hook that mentioned auto-mode denials, and judged a
Stop-hook guard on `Your steps:` lists the wrong layer: it would fire after the false belief
had formed, and would not have stopped the invented explanation.

2026-12-18: a session bundled a tool install and a probe, neither asked for, into one command,
and auto mode denied it. A Stop-hook check added on 2026-12-07 told it to run the command again,
while the denial text said not to get the action done in smaller steps. A blind review read all
four refusals that check had made: three were for calls nobody had asked for, one had already
been retried under another tool name. The check was removed, since it cannot tell a needed
command from an unneeded one, and the rule now asks that first.

2026-12-22: a session ended its turn on a refused command, as the denial text says, and told
the user that Claude Code would ask about it. No question appeared: the turn ended on a line
pointing at `/permissions`, where the user found the call under Recently blocked. A blind
review found the end-of-turn prompt in the build but could not read what holds it back, and
noted that a multi-line command can be listed there as one that cannot be approved. The rule
now has the closing reply name the `/permissions` row in advance and keeps such a command
to one short line.

## The launch text until 2026-12-25

The rule was shortened so that every session starts smaller; what it dropped is shown at the matching action.

**A denial from Claude Code's auto-mode check refuses that one command, for the reason
it states. It says nothing about the repo, the tool, or what agents may do there.** Never
explain a denial by a mechanism you have not seen.

Read the reason, then ask whether the task needs what the command does now: the user asked
for it, the work they asked for cannot go on without it, or a standing rule requires it (a
push after a commit). Preparation for a later step is not needed yet.

- **Needed:** finish the work that does not depend on it, then run it once more with the
  unasked parts taken out and the cause the reason names removed (a step bundled in,
  content the user dropped). An unasked part that was taken out is not run on its own. A
  needed step the reason refuses is not run on its own either, unless the reason says to:
  it reaches the user the way the denial text says. Never get the refused part done
  another way: reworded, with another tool, or by a script. Denied again: stop, and reach
  the user the way the denial text says. Its prompt does not always appear, and the agent
  cannot see whether it did, so the closing reply also says, before the call: if Claude Code
  does not ask, open `/permissions` → Recently blocked and approve the row that starts with
  `<the command's first line, quoted>`. A command that may need this approval is one short
  line (a script file run by path, not a heredoc): a long one can show there as one that
  cannot be approved.
- **Not needed:** do not run it again. Say in one line what was tried, that it did not run,
  and that any allow prompt Claude Code shows for it can be ignored, and go on with
  the task.

A "can't" for a command the task still needs, carried in a compaction summary or an
earlier turn, is re-tested before it is repeated: run the command once more before it goes
under `Your steps:`.
