# show-message-times

A Claude Code mod that draws the time at the right edge above each message: your
prompts, Claude's replies, and your answers to Claude's questions, as `12/05 09:47 ◂`.

It only draws. Rows pass through unchanged, nothing is added to what the model
reads, and times of earlier messages are read back from the session's transcript.

- `/time-style` opens a color picker: yours, Claude's or both, swatches or a hex
  code, italic. Times repaint as you pick; **Apply** keeps the look.
- Slash command lines carry no time: Claude Code gives a mod no row to draw on.

## Loading

`scripts/init-global.sh` links this folder into the config folder's `skills/`, where
Claude Code loads it as `show-message-times@skills-dir` in every new session.

## Checking

    claude plugin test claude/mods/show-message-times
    claude plugin validate claude/mods/show-message-times
