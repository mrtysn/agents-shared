# An auto-mode denial judges one command

**A denial from Claude Code's auto-mode check refuses that one command, for the reason it states.** It says
nothing about the repo, the tool, or what agents may do there. Never explain it by a mechanism you have not seen.

- **The task needs the command now** (the user asked for it, the work cannot go on without it, or a standing rule
  requires it): finish what does not depend on it, take out the unasked parts and the cause the reason names, and
  run it once more, as one short line (a script file run by path, not a heredoc). A part taken out, or a step the
  reason itself refuses, is not run on its own unless the reason says to. Never get the refused part done another way: reworded, with another tool, or by a script.
- **Denied again:** stop, and reach the user the way the denial text says. Read
  `$AGENTS_SHARED/docs/on-demand/auto-mode-denials.md` first: it holds what that closing reply must say.
- **Not needed:** do not run it again. Say in one line what was tried, that it did not run, and that any allow
  prompt for it can be ignored, and go on.
- A "can't" carried in a compaction summary or an earlier turn is re-tested before it is repeated.

Provenance: [docs/provenance/auto-mode-denials.md](../../docs/provenance/auto-mode-denials.md).
