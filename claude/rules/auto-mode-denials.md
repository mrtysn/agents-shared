# An auto-mode denial judges one command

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

Provenance: [docs/provenance/auto-mode-denials.md](../../docs/provenance/auto-mode-denials.md).
