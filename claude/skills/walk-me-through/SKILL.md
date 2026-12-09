---
name: walk-me-through
description: Lay out the steps the user will carry out. Use when the user types "walk me through" or "walk me thru", alone or with a screenshot.
argument-hint: "[what]"
---

# walk-me-through

1. Subject: what is on their screen or was just discussed. Ask only if nothing names it. Never invent a
   scenario.
2. Change nothing. Act only if the prompt also says to ("or do it yourself").
3. Check each step before writing it.
4. Open with two lines: where they are, where this ends.
5. Number the steps under `Your steps:`, from here to the end: exact label or full command with `cd`, and
   what they should see. Write a fallback as an instruction ("if an error shows, send its text"). A step on
   a screen you have not seen says so, and asks for a screenshot if the screen differs.
6. Explain this session's names, files and state, not what a programmer already knows.
7. End on the steps. In every later reply that gives steps (a new screenshot, new information),
   say what changed or what it shows, then give every step still ahead, numbered from 1, each with
   what they should see. A changed step is rewritten into the list, never "as before" or
   "replace step N".

A plan, scenarios or what you changed, rather than actions of theirs: explain it in order, say which
parts are theirs, and end in text.
