---
name: walk-me-through
description: Say what the user has to do now, as one short list of the steps only they can take. Use when the user types "walk me through" or "walk me thru", alone or with a screenshot, or asks "what do I do now".
argument-hint: "[what]"
---

# walk-me-through

The answer to "what do I do now": one short list, true at this minute.

## Before writing

1. Subject: what is on their screen or was just discussed. Ask only if nothing names it. Never invent a scenario.
2. Read the state each step turns on, in one go: the PR and its checks, the file, the draft, the answer they wait for.
   Never from memory or from the last list. A step whose state you could not read says so.
3. Sort everything left by who can do it:
   - **You, already allowed** (a check, a test, a commit the rules let you make, something they ordered): do it now,
     before the list. It is not a step. Change no file they did not ask you to change: a note or status file that is
     out of date is named in one clause of the first two lines.
   - **You, once they say yes** (a merge, a push others see): a lettered line, never a step like 'reply "merge it"'.
   - **Another session or person:** left out, unless a step of theirs waits on it.
   - **Only them** (a login, a click you cannot make, a message they send, a choice): a step.

## The reply

Two lines: where they are, with what changed since the last list; where this ends. Then:

    Your steps, in this order:        (or: in any order)

    1. **<Action>.** <Link, exact label, or full command with `cd`.> <What they should see.>

    Later:
    - After <event>: <action>.

    On your yes, I do these:
    - a. <action>: <what it changes>

- `Your steps` holds only what can be done now, five at most. `Later` holds only steps of theirs that wait on
  something, one line each, never "tell me here". A part with nothing in it is left out.
- Text to paste goes in a fenced block under its step. One of several drafts or tabs is named, never "the draft".
- A choice is one step: the question, your recommendation, the word to type.
- A fallback is an instruction ("if an error shows, send its text"). A step on a screen you have not seen says so and
  asks for a screenshot if it differs.
- A PR, ticket or file is a link with a few plain words saying what it is.
- About 250 words outside the fenced blocks.
- The list is the whole reply and its end: no report of other work, no account of picks, no closing line (`Nothing left`, `Done:`).
- No step for them: the last line is `Nothing for you now: <who or what it waits on>.`

In every later reply that gives steps, read the state again, say what changed, and give every step still ahead, numbered
from 1, never "as before" or "replace step N".

Asked to be walked through a plan or a change, not actions of theirs: explain it in order, say which parts are theirs,
and end in text.
