# After an auto-mode denial: the details

This adds to [an auto-mode denial judges one command](../../claude/rules/auto-mode-denials.md). It is read at a
denial; no trigger row shows it, since a denied call reaches no PreToolUse text.

Preparation for a later step is not needed yet, so a denied preparation is left.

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

A "can't" for a command the task still needs, carried in a compaction summary or an
earlier turn, is re-tested before it is repeated: run the command once more before it goes
under `Your steps:`.
