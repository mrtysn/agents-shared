# Message for Future Claude

## The Matter at Hand

Build one hook, `hooks/note-time-since-last-message.sh`, that tells the model how much time passed since the user's previous message. The user picked this design (6 h threshold). Trigger case: after an idle compaction, a session answered a prompt sent 44 h after the previous one as if no time had passed. The mod `claude/mods/show-message-times` draws times on screen only; its `register.ts` header says the model is told nothing. The user has told agents about elapsed time by hand on at least three occasions in the last 60 days. Recount: `python3 scripts/find-repeated-user-prompts.py --days 60 --pattern "(sense of time|what time is it|(hours|days) (ago|later|passed)|it.?s been (a day|hours|\d)|timestamp|i (was|am) (back|here)|whenever you.?re back)" --skip-prefix 'Reply with exactly'`.

## Decided

- On the first user message after a gap of 6 h or more, add ONE facts-only line, e.g. "The user's previous message was Fri 12/19 02:49; this one is Sun 12/20 22:58 (44 h later)."
- Never repeated within one gap: no nudges on later turns (the user worried about context poison).
- Not settled: exact wording, with or without weekday. The user rejected that question; pick plainly and state it.
- Wire in `~/.claude/settings.json` on `UserPromptSubmit` and on `PostToolUse` matcher `AskUserQuestion` (an answer to a question fires no `UserPromptSubmit`). Add a test under `hooks/tests/` like the others and a README row. settings.json is shared across machines: see TODO.md on the path probe form.

## Design constraints found

- Measure from the user's own last event, not the last prompt of any origin. Heartbeats (cron prompts every 25 min in orchestrated runs) must neither reset the clock nor carry the line.
- `UserPromptSubmit` stdin has `session_id, transcript_path, cwd, prompt_id, permission_mode, hook_event_name, prompt`; nothing marks a cron prompt as scheduled.
- In the transcript a cron prompt row has `"isMeta":true`, `"promptSource":"system"`, preceded by a system row with subtype `scheduled_task_fire`. Relayed agent reports and notifications are recognised by the text markers (`SKIP_MARKERS`) in `hooks/nudge-named-skills-and-stale-shells.sh`; reuse them. Typed slash commands count as the user's own messages.
- Two ways to get the previous time: reread the transcript with `scripts/extract-session-text.py` (never a hand-rolled parser; a 54 MB transcript takes under 0.1 s, hook limit is 3 s), or keep a per-session state file of the last user-event time (simpler; a reviewer suggested it). Decide, and make the first prompt of a session and read failures silent.
- Claude Code already injects "The date has changed. Today's date is now ..." at a date change (date only, no time of day), so the hook's line is complementary.

## Data (checked 2026-12-20, 1,588 prompts, 141 sessions over 30 days)

Gaps: over 30 min 204 prompts, over 2 h 94, over 4 h 82, over 6 h 73 (at most 6 in one session), over 12 h 59. Expected firing is rare.

## Path Forward

1. Read the README hook table and an existing hook plus its `hooks/tests/run-*.sh` for the pattern.
2. Write the hook, with cases for: first prompt, gap under and over 6 h, repeat within one gap, cron prompt, slash command, relayed report, AskUserQuestion answer.
3. Wire settings.json (check the personal split with `scripts/check-personal-split.zsh`), add the README row, run `project-lifecycle test`, commit and push.

Godspeed.
