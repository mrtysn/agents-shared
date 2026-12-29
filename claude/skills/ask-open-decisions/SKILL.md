---
description: Ask the user every decision still open in this session with the AskUserQuestion tool, one short self-contained question each, recommendation first, then which unfinished items to go on with, and start on the picks. Use when the user invokes /ask-open-decisions, says "ask me the questions", "ask me the open questions", "ask them via the ask user question tool", or when a long reply listed decisions the user would have to answer by hand.
argument-hint: [optional scope hint, e.g. "just the deploy ones"]
user-invocable: true
allowed-tools: AskUserQuestion, Bash, Read, Glob, Grep
---

Put the open decisions to the user as questions they can answer by picking.

**Scope for this run:** $ARGUMENTS

Empty: every open decision. Otherwise only those it names.

## Collect

1. Run `"$AGENTS_SHARED/scripts/collect-session-facts.py"` (`--changed` when it already ran in this session). Its
   "questions with no pick" and "last list" are where to start; then add what only the conversation holds: a choice,
   approval, value or credential only the user can give, from your replies and proposals.
2. Drop what a later message or the current state has answered; check the file or the log, not your memory. Drop:
   - what they already ordered, picked or agreed to: do it, and say so in one line;
   - your own housekeeping (a note, a log line, the wording of your own record): decide it;
   - work of another session, and a decision that a page or report you handed over informs, until they raise it.
3. Add one question for the unfinished parts of the request that still wait for their word. One part: a plain question,
   "Do it" or "Leave it". Several: `multiSelect`, at most three and `Stop here`, the rest folded into one option that
   says what it covers. A step only the user can take is never an option: it goes under `Your steps:`.

## Write each question

Assume the user read nothing else, and has several other sessions open.

- `question`: what it is and why it matters, in their words; at most three facts, only those that would change the
  pick; what happens if it is left alone; a blank line; the question. About 80 words. No code, path or number the
  choice does not turn on, and no name coined in this session.
- `header`: at most 12 characters, the subject. You will use it again in the record.
- `options`: two to four, the recommended one first with `(Recommended)`. Each starts with the result of picking it.
  Never "Other", never `preview`: some clients reject the call.
- A design or rule choice the facts do not settle: say so, and add the option "Get a second opinion first", which runs
  `/vet-fable` on it.
- Needs more explaining than that: explain it as text, in a turn of its own, and ask it in a later turn.

Ask at most four at a time, those that block work first. **While an agent or background command of this session runs**,
use a decision form instead (`/new-html-page`, decision-form mode, `decision-wait` in the background), give its address
and keep working: a question box holds every report until it is answered.

## After the answers

- A typed answer is read in the order the asking-for-decisions rule gives. When it asks something, first start the picks
  that are settled, then answer it in plain text as the last text of the turn; ask that decision again later, rewritten.
- Carry out the picks now, in order. A pick is an instruction; picking an outward-facing or irreversible action is its
  confirmation. A pick not started is named with its reason in every closing line until it is done or called off.
- End with one line per question, `<header>: <what was picked>, <done | started | waits on ...>`, then the closing
  line. A question with no pick says it is still open.

**Closing line**, from the facts: `Nothing left: <what>.` or `Done: <what>. Open: <item>; <item>.` Add `Safe to close.`
when the close check is clear (changes you judged not yours aside), nothing started with `nohup`, `open`, `docker run`,
`tmux` or `launchctl` is alive, and every open item is written down in a file. Only a `Your steps:` block may follow
it. Nothing to ask: that line, with any steps, is the whole reply.
