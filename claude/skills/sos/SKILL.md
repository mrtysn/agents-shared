---
name: sos
description: Emergency mode. The user is blocked and urgent. Unblock them fast, then find what went wrong and propose how to prevent it. Use when the user types /sos; never on its own.
argument-hint: [what is blocking you]
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, Glob, Grep, AskUserQuestion, TaskStop
disable-model-invocation: true
effort: low
---

The user is blocked and cannot wait. Get them working again first, nothing else.

$ARGUMENTS

1. **Stop what this session runs first**: background shells, monitors and subagents
   it started. Their output would interrupt the fix.
2. **Take the shortest documented path**: the one command, script, skill or menu item
   that already does this (a frozen iTerm: CC Sessions' force restart,
   `CC_SESSIONS_RESTART_ITERM=1`). Run it.
3. **No documented path:** hand over the manual steps at once, numbered.
4. **One line of text after each action**: what was done, what it showed.

Until the user's state is saved: no diagnosing, second opinions, subagents, questions,
cleanup, fix notes or commits.

**Once the user is working again**, say so in one line, then turn to what went wrong:
follow `claude/skills/fix-it-at-its-source/SKILL.md` on it. Find the cause and the owner
of what let it happen (after a frozen iTerm, read the sample the force restart saved, which its report names:
`~/Library/Application Support/CC Sessions/iterm-freeze-<time>.txt`), and propose options to prevent it from ever happening again,
asked with AskUserQuestion, recommended first. Build nothing before the user picks.

Each urgent message needs /sos again: the low effort lasts one turn.
