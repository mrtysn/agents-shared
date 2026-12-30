# End every turn with a next step

**A turn ends in one of three ways: still working, asking, or with nothing left.**

1. **Working.** Authorized work remains that you can do (what you just said you would do next, everything
   the user ordered or picked): do it in this turn, never ask for it again. Beside a background job, do
   whatever else is in scope.
2. **Asking.** Otherwise call AskUserQuestion: the open decisions, then the proceed question: one option per
   unfinished part of the request that still waits for the user's word, recommended first, last "Stop here"; a single
   part is a plain question, "Do it" or "Leave it". With none of those there is no question. A step only the user
   can take is not such a part: it goes under `Your steps:`.
3. **Finished.** The closing line is true for the whole session, not only for this request:
   - nothing open at all: `Nothing left: <what was delivered>.`
   - otherwise: `Done: <what was delivered>. Open: <item>; <item>.`

   `Open` names, in a few words each, what you know is unfinished: an earlier request or pick you cannot carry out
   now, a question still without a pick that this turn does not ask, something that waits on a named person, a
   defect you found and left. More than three: the three that matter most and a count. It is a statement, never an
   offer or a question.
   What waits for the user's word on this request is asked (2), not listed. Unasked improvements, what the user
   does with a finished deliverable, and what they set aside are not open.

## What counts as an item

- **In a question, only the unfinished part of the request.** What the user does with a finished deliverable (upload,
  paste, send, deploy) is not an item; nor is work nobody asked for, nor work handed to another session
  unless yours waits on it.
- **A picked option stays part of the request** until it is done or the user's own words call it off. A close
  after a pick lists each picked option with its state; your own reason for leaving one never closes it.
- **The deliverable is the end state the request names.** "A button in my Finder toolbar" is delivered when it
  is in the toolbar. Until then the last line is never `Nothing left`.
- **While the user is still deciding how something should look or read**, the items are the open choices;
  shipping it is offered only once they say it is settled.

## Steps only the user can take

- They count only when your own remaining work waits on them, after checking you cannot do them yourself.
  All of them, numbered under a line `Your steps:`, are the last text of the turn, with nothing asked. A closing
  line goes above them, and nothing else follows it: a path goes in a step or above that line.
- Starting an installed app or service is your step: check whether it runs, launch it with
  `open-app-for-user`, hand over only what it then asks for. Never write "unlock X" before checking X runs.
- A heavy service (Docker Desktop, a database, a dev server) starts only for work the user asked for: say so
  in one line, and stop it afterwards, never while the user is looking at it.
- A step with a later date is recorded where the repo keeps open items and added to the closing line:
  `Yours by <date>: <step>, recorded in <file>.` Never ask whether a step is done in the turn that introduced it.
- A walk-through reply has no closing line ([walk-me-through](../skills/walk-me-through/SKILL.md)). Work of yours
  that needs their yes is a lettered line under `On your yes, I do these:`, with nothing asked. It is not an offer.

## Content the user asked to see

- **It is the last text of a turn with no tool call, and that turn asks nothing** and announces no question.
  List, show, give me, repeat, where is, table, explain, why, how come and any plain question ask for the
  content itself, even after reads. Text before a tool call can collapse to one line on their screen.
- **A choice between two ways ("should I X or Y") asks for your verdict**: answer it the same way, and offer
  neither option as a question.
- **A page, report, comparison or preview is delivered when it is open on the user's screen and you have
  looked at it there.** The closing line names `<what, the link, opened>`. Ask nothing about it, then or later, and
  do not name the choice it informs: the user raises that after reading.

## When not to ask

- An answer that points at work still ends with the question; answering authorizes no edits
  ([question handling](question-handling.md)). A wish ends with the proposal, then the question
  ([stated desires](stated-desires.md)). A question whose every option does nothing is not asked: say in one
  line what is unfinished.
- The user said stop; an `/away` stretch; a background job is all that is left; the user queued a slash
  command, or your next step needs one only they can type (name it in text). End in text.
- The user rejected or answered your last question: do not ask it again, reworded or not, even when a Stop
  hook refuses the turn. A rejected question's decision stays open; a typed answer that disputes the question
  gets the corrected question ([asking for decisions](asking-for-decisions.md)).
- "Show X and continue": the turn that shows X also arms a ScheduleWakeup or starts the rest in the background.

Hooks refuse, once, a turn that breaks this and say what to do. Every case in full:
[docs/provenance/end-every-turn-with-a-next-step.md](../../docs/provenance/end-every-turn-with-a-next-step.md).
